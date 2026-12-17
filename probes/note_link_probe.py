"""note_link_probe — OneNote share link -> actual SharePoint storage location.

Read-only, net-zero: every probe is a GET; nothing is written to the tenant.
Answers the three open questions from CHAT/round_55:

  N1  Does GET /shares/u!<b64url>/driveItem work with the current token
      (Sites.Read.All), or does it demand Files.Read (403)?
  N2  Is the sourcedoc={GUID} in the link a DriveItem id or a list-item id?
  N3  Does the OneNote notebook surface as a package item (package.type
      == "oneNote") or a plain folder/file?

Usage (company machine, repo root, s3scope env):

  python probes\\note_link_probe.py --link "<paste the share link>" ^
      --site https://danfoss.sharepoint.com/sites/BPHERDEEngineering ^
      --db data\\governance.sqlite3

Writes results\\note_link_probe.json. Tokens are never written.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.auth import TokenSession  # noqa: E402
from core.http import ScHttpClient  # noqa: E402
from core.parse import entries, entity  # noqa: E402

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
GUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9aF-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def share_id_for(url: str) -> str:
    """Graph sharing-link encoding: 'u!' + base64url(full url), no padding."""
    encoded = base64.urlsafe_b64encode(url.encode()).decode().rstrip("=")
    return "u!" + encoded


def extract_ids(link: str) -> dict:
    """Pull sourcedoc / resid GUIDs and flags out of a OneNote share link."""
    parsed = urllib.parse.urlsplit(link)
    query = urllib.parse.parse_qs(parsed.query)
    sourcedoc = (query.get("sourcedoc") or query.get("id") or [None])[0]
    resid = (query.get("resid") or [None])[0]
    if sourcedoc:
        sourcedoc = sourcedoc.strip("{}")
    # v21.5+: SharePoint 原生分享形态 /:o:/r/sites/<site>/<library>/<name>?d=<guid>
    # ——路径与 item GUID 都写在链接里，可零 API 直接推导
    sp_native = None
    if "/:o:/" in link or "/:b:/" in link:
        path_part = link.split("/_layouts/", 1)[0]
        marker = "/r/" if "/r/" in path_part else "/:o:/"
        tail = path_part.split(marker, 1)[-1]          # sites/<site>/<lib>/<name>
        d_param = (query.get("d") or [None])[0]
        sp_native = {
            "site_url": f"https://{parsed.netloc}/{tail.split('/')[0]}" if tail else None,
            "library": tail.split("/")[1] if len(tail.split("/")) > 1 else None,
            "object_name": urllib.parse.unquote(tail.split("/", 2)[2]) if len(tail.split("/")) > 2 else None,
            "item_guid": d_param,
            "server_relative_guess": f"/{urllib.parse.unquote(tail)}" if tail else None,
        }
    ids = {
        "form": "sp_native" if sp_native else ("sourcedoc" if sourcedoc else ("resid" if resid else "unknown")),
        "sourcedoc": sourcedoc,
        "resid": resid,
        "sp_native": sp_native,
        "guids": [g.lower() for g in GUID_RE.findall(link)],
    }
    return ids


def probe_shares(client: ScHttpClient, link: str) -> dict:
    """N1: shares endpoint with the current token."""
    share_id = share_id_for(link)
    url = f"{GRAPH_BASE}/shares/{share_id}/driveItem" \
          "?$select=id,name,webUrl,parentReference,sharepointIds,package,folder,file"
    try:
        body = entity(client.get_json(url))
        return {"step": "N1_shares_driveItem", "ok": True, "status": 200, "url": url,
                "item": body,
                "notes": "shares 端点用现有令牌即可用（无需新同意）"}
    except Exception as error:
        status = getattr(error, "status", None)
        return {"step": "N1_shares_driveItem", "ok": False, "status": status,
                "url": url, "error": str(error),
                "notes": ("403 = 需要 Files.Read（用户级同意，需实测租户是否放行）；"
                          "404 = 链接形态不被 shares 端点识别，走 A1' 退路")}


def probe_site_drives(client: ScHttpClient, site_url: str) -> dict:
    """Enumerate the site's drives (for the A1' per-drive fallback)."""
    parts = urllib.parse.urlsplit(site_url)
    host = (parts.hostname or "").lower()
    site_path = parts.path.rstrip("/")
    graph_site = entity(client.get_json(
        f"{GRAPH_BASE}/sites/{host}:{urllib.parse.quote(site_path, safe='/')}"))
    site_id = graph_site.get("id")
    drives = [d for d in entries(client.get_json(
        f"{GRAPH_BASE}/sites/{site_id}/drives?$top=50&$select=id,name,driveType,webUrl"))
        if isinstance(d, dict)]
    return {"site_id": site_id, "drives": drives}


def probe_drive_item(client: ScHttpClient, drive_id: str, item_id: str) -> dict:
    """A1' fallback: direct item lookup by sourcedoc id, per drive."""
    url = (f"{GRAPH_BASE}/drives/{drive_id}/items/{item_id}"
           "?$select=id,name,webUrl,parentReference,sharepointIds,package,folder,file")
    try:
        body = entity(client.get_json(url))
        return {"ok": True, "status": 200, "url": url, "item": body}
    except Exception as error:
        return {"ok": False, "status": getattr(error, "status", None),
                "url": url, "error": str(error)}


def derive_location(item: dict, site_url: str | None) -> dict:
    """A3/A4: item -> site / library / server-relative path (string work only)."""
    parent = item.get("parentReference") or {}
    sp_ids = item.get("sharepointIds") or {}
    drive_path = parent.get("path") or ""
    rel = drive_path.split("root:", 1)[1] if "root:" in drive_path else ""
    lib_hint = sp_ids.get("siteUrl") or (f"https://{urllib.parse.urlsplit(item.get('webUrl') or '').netloc}{sp_ids.get('sitePath', '')}" if sp_ids.get("sitePath") else None)
    return {
        "item_id": item.get("id"),
        "name": item.get("name"),
        "web_url": item.get("webUrl"),
        "site_id": sp_ids.get("siteId") or parent.get("driveId"),
        "list_id": sp_ids.get("listId"),
        "list_item_id": sp_ids.get("listItemId"),
        "library_relative": rel or None,
        "site_url_hint": lib_hint,
        "package_type": ((item.get("package") or {}).get("type")
                         if isinstance(item.get("package"), dict) else None),
        "is_notebook": bool(item.get("package")) and
                       (item.get("package") or {}).get("type") == "oneNote",
    }


def check_baseline(db_path: str | None, path: str) -> dict | None:
    """Optional: is the resolved path already in the scan baseline?"""
    if not db_path or not path:
        return None
    try:
        from store.schema import connect
        conn = connect(db_path)
        try:
            row = conn.execute(
                "SELECT object_key, object_type, unique_flag FROM objects "
                "WHERE site_id IS NOT NULL AND path = ?", (path,)).fetchone()
            if row is None:
                return {"in_baseline": False, "path": path}
            return {"in_baseline": True, "path": path,
                    "object_key": row["object_key"],
                    "object_type": row["object_type"],
                    "unique_flag": bool(row["unique_flag"]),
                    "hint": "已在底账中——可直接用现有 file_access/白名单/操作台治理"}
        finally:
            conn.close()
    except Exception as error:
        return {"error": str(error)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="OneNote share-link probe (read-only)")
    parser.add_argument("--link", required=True, help="粘贴的 OneNote 分享链接")
    parser.add_argument("--site", default=None, help="站点 URL（A1' 退路需要）")
    parser.add_argument("--db", default=None, help="可选：底账 SQLite 路径，用于核对是否已入账")
    parser.add_argument("--json-out",
                        default=str(BASE_DIR / "results" / "note_link_probe.json"))
    args = parser.parse_args(argv)

    client = ScHttpClient(TokenSession())
    probes: list[dict] = []
    ids = extract_ids(args.link)
    probes.append({"step": "parse_link", "ok": True, "ids": ids,
                   "notes": "链接形态与可提取的 GUID"})

    # N1: shares endpoint
    n1 = probe_shares(client, args.link)
    probes.append(n1)
    item = n1.get("item") if n1.get("ok") else None

    # A1' fallback: per-drive lookup of the sourcedoc id
    if item is None and ids["sourcedoc"] and args.site:
        drives_probe = probe_site_drives(client, args.site)
        probes.append({"step": "A1p_list_drives", "ok": True,
                       "drives": [d.get("name") for d in drives_probe["drives"]]})
        for drive in drives_probe["drives"]:
            result = probe_drive_item(client, drive["id"], ids["sourcedoc"])
            probes.append({"step": f"A1p_drive:{drive.get('name')}", **result})
            if result.get("ok"):
                item = result["item"]
                break

    location = derive_location(item, args.site) if item else None
    if location:
        probes.append({"step": "A3_A4_derive_location", "ok": True, "location": location,
                       "notes": "服务器相对路径 = 库根路径 + library_relative（现有 "
                                "server_relative_path 逻辑已在扫描器中验证）"})
        baseline = check_baseline(args.db, location.get("library_relative")
                                  and (location["site_url_hint"] or "") +
                                  (location["library_relative"] or "") or None)
        if baseline:
            probes.append({"step": "baseline_check", **baseline})

    verdict = "✅ 路线打通：链接 → item → 站点/路径 已确认" if item else \
        "⚠️ A1 失败——看 N1 的 status：403 需 Files.Read 同意；404 走 A1'（需 --site）"
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "link_form": ids["form"],
        "verdict": verdict,
        "open_questions": {
            "N1_consent": next((p for p in probes if p["step"] == "N1_shares_driveItem"), {}),
            "N2_id_type": ("driveItem id（A1 直接命中）" if item and not ids["sourcedoc"]
                           else "list-item id 或 drive id（走 A1' 命中）" if item
                           else "未判定"),
            "N3_package": (location or {}).get("package_type"),
        },
        "location": location,
        "probes": probes,
    }
    out = Path(args.json_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 70)
    print("OneNote 分享链接探针（只读，未写入租户任何数据）")
    print("=" * 70)
    for p in probes:
        mark = "PASS" if p.get("ok") else "INFO"
        print(f"  [{mark:<4}] {p['step']}")
    print("-" * 70)
    print(f"判读: {verdict}")
    if location:
        print(f"  item_id      : {location['item_id']}")
        print(f"  site_id      : {location['site_id']}")
        print(f"  list_id      : {location['list_id']}")
        print(f"  is_notebook  : {location['is_notebook']} (package={location['package_type']})")
        print(f"  库内相对路径 : {location['library_relative']}")
    print(f"结果已写入 {out}")
    print("下一步: git add results && git commit -m 'note link probe' && git push")
    return 0 if item else 2


if __name__ == "__main__":
    sys.exit(main())
