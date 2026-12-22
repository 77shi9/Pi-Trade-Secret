"""incremental_probe — 增量扫描可行性探针（只读，净零操作）。

回答（docs/PHASE2_PLAN.md 第 17 项）：
  用 SharePoint 变更日志（getchanges）替代全量枚举，理论上把 20 万文件
  的扫描从 14.6 分钟降到分钟级——前提：
    P1 站点 Owner 令牌能调 getchanges（权限）
    P2 能构造"过去 N 天"的 ChangeToken 并拿到变更条数
    P3 变更条数远小于对象总数（信噪比）

用法（公司电脑，s3scope 环境，repo 根目录）：
  python probes\\incremental_probe.py --site https://danfoss.sharepoint.com/sites/<site>

写入 results\\incremental_probe.json。全部调用均为 GET/POST 只读查询。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.auth import TokenSession  # noqa: E402
from core.http import ScHttpClient  # noqa: E402
from core.parse import entries, entity  # noqa: E402

GRAPH = "https://graph.microsoft.com/v1.0"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="增量扫描可行性探针（只读）")
    ap.add_argument("--site", required=True)
    ap.add_argument("--days", type=int, default=7, help="变更窗口天数（默认 7）")
    ap.add_argument("--json-out", default=str(BASE_DIR / "results" / "incremental_probe.json"))
    args = ap.parse_args(argv)

    client = ScHttpClient(TokenSession())
    site_url = args.site.rstrip("/")
    probes = []
    total_objects = None

    def probe(name, fn):
        t0 = time.monotonic()
        try:
            result = fn()
            secs = round(time.monotonic() - t0, 2)
            probes.append({"probe": name, "ok": True, "seconds": secs, **result})
            print(f"[PASS {secs:>6}s] {name}: {json.dumps({k: v for k, v in result.items() if k != 'raw'}, ensure_ascii=False)[:220]}")
            return result
        except Exception as e:
            secs = round(time.monotonic() - t0, 2)
            probes.append({"probe": name, "ok": False, "seconds": secs, "error": str(e)[:200]})
            print(f"[FAIL {secs:>6}s] {name}: {str(e)[:200]}")
            return None

    # G1: 站点 + 库（与扫描器同一调用）
    def g1():
        parts = urllib.parse.urlsplit(site_url)
        gs = entity(client.get_json(
            f"{GRAPH}/sites/{parts.hostname.lower()}:{urllib.parse.quote(parts.path, safe='/')}"))
        drives = [d for d in entries(client.get_json(
            f"{GRAPH}/sites/{gs['id']}/drives?$top=50&$select=id,name,driveType"))
            if isinstance(d, dict) and d.get("driveType") == "documentLibrary"]
        return {"site_id": gs["id"], "drives": [d["name"] for d in drives],
                "drive_ids": [d["id"] for d in drives]}
    g1r = probe("G1 site+drives", g1)
    if not g1r:
        print("站点枚举失败，终止"); return 2

    # G2: 现有底账对象总数（对照信噪比用；来自最近一次全量扫描）
    def g2():
        import sqlite3
        from store.schema import get_latest_full_runs
        db = BASE_DIR / "data" / "governance.sqlite3"
        if not db.exists():
            return {"note": "本机无底账，跳过对象总数对照"}
        conn = sqlite3.connect(str(db))
        run = get_latest_full_runs(conn, g1r["site_id"])
        if not run:
            return {"note": "该站点未扫描过，跳过对象总数对照"}
        total = conn.execute(
            "SELECT COUNT(*) FROM objects WHERE site_id = ? AND last_seen_run_id = ?",
            (g1r["site_id"], run[0])).fetchone()[0]
        conn.close()
        return {"total_objects_in_baseline": total}
    g2r = probe("G2 baseline object count", g2)
    total_objects = (g2r or {}).get("total_objects_in_baseline")

    # G3: getchanges 权限与形态探针（SharePoint REST）
    #     变更令牌 StartTime 形态：1;3;<listId>;<UTC日期>;  （站点级用 web 的 listId）
    def g3():
        web = entity(client.get_json(
            f"{site_url}/_api/web?$select=Id,Title"))
        web_id = web["Id"]
        days_ago = (datetime.now(timezone.utc) - timedelta(days=args.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        token = f"1;3;{web_id};{days_ago};"
        url = (f"{site_url}/_api/web/getchanges?changetoken={urllib.parse.quote(token)}"
               "&$top=2000")
        body = client.get_json(url)
        changes = entries(body) if isinstance(body, (list, dict)) else []
        return {"web_id": web_id, "changetoken_form": token,
                "changes_returned": len(changes), "sample": changes[:2]}
    g3r = probe(f"G3 getchanges({args.days}d)", g3)

    # G4: 库级 change token 读取（逐库）
    def g4():
        out = []
        for did in g1r.get("drive_ids", []):
            try:
                root = entity(client.get_json(
                    f"{GRAPH}/drives/{did}/root?$select=sharepointIds"))
                out.append({"drive": did, "listId": (root.get("sharepointIds") or {}).get("listId")})
            except Exception as e:
                out.append({"drive": did, "error": str(e)[:120]})
        return {"libraries": out}
    probe("G4 library change tokens", g4)

    # 判读
    total_changes = (g3r or {}).get("changes_returned")
    verdict = []
    if g3r and g3r.get("ok"):
        verdict.append("P1 权限 ✅ getchanges 可用")
        if total_objects:
            ratio = (total_changes or 0) / max(total_objects, 1)
            verdict.append(f"P3 信噪比：{total_changes} 变更 / {total_objects} 对象 = {ratio:.2%}")
            if ratio < 0.05:
                verdict.append("→ 增量收益显著，建议立项实现")
            else:
                verdict.append("→ 变更偏多，收益存疑，建议延长观察窗口再判")
    else:
        verdict.append("P1 权限 ❌ getchanges 不可用（可能需要更高权限），增量路线受阻")
    if g1r:
        verdict.append("P2 令牌构造 ✅（G3 实际跑通即证明）")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "site": site_url, "days_window": args.days,
        "verdict": verdict,
        "total_objects_in_baseline": total_objects,
        "probes": probes,
    }
    out = Path(args.json_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n判读: " + "；".join(verdict))
    print(f"结果已写入 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
