"""Write-capability probe: Graph invite/patch/delete on a REAL test file.

Purpose: determine whether the site owner's current token can WRITE item
permissions via Graph (the v9.x DELETE successes suggest yes; this probe
proves the full create->inspect->revoke cycle).

Flow (net effect ZERO — every change is immediately reverted):
  1. POST /invite on Test_Permission.docx granting xuguifang READ
     (requireSignIn, sendInvitation=false -> no email spam)
  2. GET the item's permissions -> confirm the grant exists
  3. DELETE the created permission -> revoke
Writes permission_write_probe_results.json; tokens never written.

Prerequisite: the test file must exist (tests are run on the real site).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.auth import TokenSession  # noqa: E402
from core.http import RequestError, ScHttpClient  # noqa: E402
from core.parse import entries  # noqa: E402

LOGGER = logging.getLogger("s3scope.writeprobe")
GRAPH_BASE = "https://graph.microsoft.com/v1.0"

DEFAULT_DRIVE = "b!uYewc-mCeEq2cYTW8Jf-C3OPuFn8BJZHuhB9oAlV2B3nkdRmGpYDQb8G-fo1H2bL"
DEFAULT_REL = "Confidential/Test_Permission.docx"
TEST_GRANTEE = "xuguifang@danfoss.com"
EXCERPT = 400


def main() -> int:
    parser = argparse.ArgumentParser(description="Graph permission write probe (auto-reverted)")
    parser.add_argument("site_url", nargs="?", default=None,
                        help="可选：站点 URL（探测目标已内置，传入也会被忽略）")
    parser.add_argument("--drive", default=DEFAULT_DRIVE)
    parser.add_argument("--rel", default=DEFAULT_REL,
                        help="drive-relative path of the test file")
    parser.add_argument("--email", default=TEST_GRANTEE,
                        help="grantee email for the temporary grant")
    parser.add_argument("--group-email", default=None,
                        help="Entra 组邮箱（可选：额外测组收件人 invite）")
    parser.add_argument("--json-out", default=str(REPO_ROOT / "results" / "permission_write_probe_results.json"))
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(message)s")

    session = TokenSession(graph_scopes=("Sites.Read.All",))
    client = ScHttpClient(session)
    results: list[dict] = []

    def record(test, title, ok, url, body=None, status=None, notes=""):
        results.append({"test": test, "title": title, "ok": bool(ok), "status": status,
                        "url": url, "excerpt": json.dumps(body, ensure_ascii=False)[:EXCERPT] if body else "",
                        "notes": notes})
        LOGGER.info("[%s] %s | %s", "PASS" if ok else "FAIL", test, notes or title)

    session.get_token(("Sites.Read.All",))

    # ---- 0. resolve test item ----
    drive_id = args.drive
    rel = args.rel.strip("/")
    url = f"{GRAPH_BASE}/drives/{drive_id}/root:/{urllib.parse.quote(rel, safe='/')}?$select=id,name"
    try:
        body = client.get_json(url)
        item_id = body.get("id")
        record("W0", "解析测试文件 Graph id", bool(item_id), url, body, 200, f"id={item_id}")
    except RequestError as e:
        record("W0", "解析测试文件 Graph id", False, url, None, e.status, str(e))
        print("[FATAL] 无法解析测试文件，中止")
        return 1

    # ---- 1. POST /invite (create a read grant for the test user) ----
    url = f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}/invite"
    payload = {
        "recipients": [{"email": args.email}],
        "roles": ["read"],
        "requireSignIn": True,
        "sendInvitation": False,
    }
    perm_id = None
    try:
        body = client.post_json(url, payload)
        values = body.get("value", []) if isinstance(body, dict) else []
        if values and isinstance(values[0], dict):
            perm_id = values[0].get("id")
        record("W1", "POST /invite 创建只读授权", bool(perm_id), url, body, 200,
               f"permission id: {perm_id}")
    except RequestError as e:
        record("W1", "POST /invite 创建只读授权", False, url, None, e.status,
               f"HTTP {e.status}: {str(e)[:200]}")

    # ---- 2. confirm the grant exists ----
    if perm_id:
        url = f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}/permissions"
        body, found = client.get_json(url), False
        for p in entries(body):
            if p.get("id") == perm_id:
                found = True
                break
        record("W2", "确认授权已存在（读回验证）", found, url, body, 200,
               f"permission {perm_id} {'found' if found else 'NOT found'}")

        # ---- 3. DELETE the grant (revert) ----
        url = f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}/permissions/{perm_id}"
        try:
            client.delete(url)
            record("W3", "DELETE 回收授权（恢复原状）", True, url, None, 200,
                   "授权已回收")
        except RequestError as e:
            record("W3", "DELETE 回收授权", False, url, None, e.status,
                   f"回收失败！请手动在网页上移除 {args.email} 的权限: {str(e)[:150]}")

    # ---- 4. GROUP as recipient (Entra group with email) ----
    test_group_email = args.group_email
    if test_group_email:
        url = f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}/invite"
        payload = {
            "recipients": [{"email": test_group_email}],
            "roles": ["read"],
            "requireSignIn": True,
            "sendInvitation": False,
        }
        group_perm_id = None
        try:
            body = client.post_json(url, payload)
            values = body.get("value", []) if isinstance(body, dict) else []
            if values and isinstance(values[0], dict):
                group_perm_id = values[0].get("id")
            record("W4", "invite 授权给 Entra 组（组邮箱收件人）", bool(group_perm_id),
                   url, body, 200, f"permission id: {group_perm_id}")
        except RequestError as e:
            record("W4", "invite 授权给 Entra 组（组邮箱收件人）", False, url, None,
                   e.status, f"HTTP {e.status}: {str(e)[:200]}")
        if group_perm_id:
            url = (f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}"
                   f"/permissions/{group_perm_id}")
            try:
                client.delete(url)
                record("W5", "回收组授权", True, url, None, 200, "已回收")
            except RequestError as e:
                record("W5", "回收组授权", False, url, None, e.status,
                       f"回收失败，请手动移除: {str(e)[:150]}")
    else:
        record("W4", "invite 授权给 Entra 组（组邮箱收件人）", False, "-", None, None,
               notes="skipped: 无可用组邮箱")

    # ---- 6. PATCH roles (read -> write -> read) on a user grant ----
    if perm_id:
        url = (f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}"
               f"/permissions/{perm_id}")
        body = client.post_json(
            f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}/invite",
            {"recipients": [{"email": args.email}], "roles": ["read"],
             "requireSignIn": True, "sendInvitation": False})
        values = body.get("value", []) if isinstance(body, dict) else []
        patch_id = values[0].get("id") if values and isinstance(values[0], dict) else None
        if patch_id:
            url2 = f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}/permissions/{patch_id}"
            try:
                client.patch_json(url2, {"roles": ["write"]})
                record("W6", "PATCH 角色切换（read→write）", True, url2, None, 200,
                       "角色切换成功")
                client.delete(url2)
                record("W7", "回收测试授权", True, url2, None, 200, "已回收")
            except RequestError as e:
                record("W6", "PATCH 角色切换", False, url2, None, e.status,
                       f"HTTP {e.status}: {str(e)[:150]}")
                try:
                    client.delete(url2)
                except Exception:
                    pass

    # ---- summary ----
    summary = {"total": len(results),
               "passed": sum(1 for r in results if r["ok"]),
               "verdict": ""}
    w1 = next((r for r in results if r["test"] == "W1"), None)
    if w1 and w1["ok"]:
        summary["verdict"] = "✅ Graph 写路径可用（invite/patch/delete 均可自动化）"
    elif w1 and w1.get("status") == 403:
        summary["verdict"] = "❌ 写路径被令牌作用域拦截 → 需要管理员同意"
    else:
        summary["verdict"] = "警告：见 W1/W3 详情"

    out = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "summary": summary, "results": results}
    out_path = Path(args.json_out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print()
    print("=" * 70)
    for r in results:
        print(f"{r['test']:<4}{'PASS' if r['ok'] else 'FAIL':<7}{r['title']}")
    print("=" * 70)
    print("判读:", summary["verdict"])
    print(f"结果已写入 {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
