"""v21.6 / v22.7 — SharePoint / OneNote share-link resolver, saved link library,
and item-level permission viewing & management.

Supported link forms:
  1. Native SharePoint share link  (the common "share" dialog output):
       https://<host>/:o:/r/sites/<site>/<library>/<name...>?d=<guid>&...
     (also /:b:/ view-only, /:u:/, with or without the /r/ hop)
  2. Direct storage URL (already an address):
       https://<host>/sites/<site>/<library>/<name...>
  3. OneNote client links (sourcedoc={GUID} / onenote.com resid=) are rejected
     with clear instructions to copy the /:o:/ link from the browser.

v22.7 additions:
  - Persists resolved links into ``resolved_links`` (deduplicated by
    ``server_relative_path``; re-parsing an already-saved address never
    overwrites the original record).
  - Inspects permissions of the resolved SharePoint / OneNote item from either
    the local scan baseline or live Microsoft Graph (resolving drive/item IDs
    via Graph ``/shares/`` or site-drives + path lookup and caching them).
  - Builds standard remediation plans for granting or revoking permissions /
    sharing links on the resolved item so every write goes through
    ``remediate.apply.execute_plan`` with dry-run preview and ``audit_log``.
"""

from __future__ import annotations

import base64
import json
import logging
import re
import sqlite3
import urllib.parse
import uuid
from datetime import datetime, timezone
from typing import Any

from core.parse import entries, entity, server_relative_path as parse_srp
from scan.expansion import GRAPH_BASE, _path_lookup, expand_item

LOGGER = logging.getLogger("s3scope.onenote")
_SHAREPOINT_HOST = ".sharepoint.com"


def _quote_path(path: str) -> str:
    """Re-encode a decoded server-relative path for use in a URL."""
    return urllib.parse.quote(path, safe="/")


def _encode_sharing_url(url: str) -> str:
    """Encode a sharing URL for Microsoft Graph ``/shares/{encodedUrl}``."""
    b64 = base64.b64encode(url.encode("utf-8")).decode("ascii")
    return "u!" + b64.rstrip("=").replace("/", "_").replace("+", "-")


def resolve_share_link(link: str) -> dict:
    """Parse a share link -> storage address. Raises ValueError when the
    form is unsupported (message is user-facing)."""
    link = str(link or "").strip()
    if not link:
        raise ValueError("请输入分享链接")
    if "://" not in link:
        link = "https://" + link
    parsed = urllib.parse.urlsplit(link)
    host = (parsed.hostname or "").lower()
    if not host.endswith(_SHAREPOINT_HOST):
        raise ValueError(f"不是 SharePoint 链接（域名 {host or '空'} 不在 *.sharepoint.com）")

    query = urllib.parse.parse_qs(parsed.query)
    d_guid = (query.get("d") or [None])[0]

    # ---- form 1: native share link /:x:/r/ (also /g/, /s/, /t/, /p/, /u/) ---
    marker = re.search(r"/:([a-z]):/(?:[a-z]/)?", parsed.path)
    if marker:
        tail = parsed.path[marker.end():].lstrip("/")          # sites/<site>/<lib>/<name>
        tail_decoded = urllib.parse.unquote(tail)
        segments = [s for s in tail_decoded.split("/") if s]
        if len(segments) < 3:
            raise ValueError("链接里没有足够的位置信息（至少需要 站点/文档库/对象名）——"
                             "请从 SharePoint 网页地址栏复制完整链接")
        scope, site_name = segments[0], segments[1]
        library = segments[2]
        object_name = "/".join(segments[3:]) or None
        server_relative = "/" + "/".join(segments)
        site_url = f"https://{host}/{scope}/{site_name}"
        parent_segments = segments[:3] if object_name is None else segments[:-1]
        library_url = f"https://{host}/{_quote_path('/'.join(segments[:3]))}"
        storage_url = f"https://{host}/{_quote_path('/'.join(parent_segments))}"
        return {
            "form": "native_share",
            "host": host,
            "site_url": site_url,
            "site_name": site_name,
            "library": library,
            "library_url": library_url,
            "object_name": object_name,
            "server_relative_path": server_relative,
            "parent_path": "/" + "/".join(parent_segments),
            "storage_url": storage_url,
            "item_guid": d_guid,
            "notes": "存储链接指向包含该对象的父文件夹（SharePoint 文件夹视图）；"
                     "Notebook 本身的链接会被 SharePoint 打开成 OneNote 网页版。"
                     "正常权限校验仍然生效",
        }

    # ---- form 3: already a direct storage URL ----------------------------
    direct = re.match(r"^/(?:sites|teams|personal)/[^/]+/", parsed.path)
    if direct and "/_layouts/" not in parsed.path:
        tail_decoded = urllib.parse.unquote(parsed.path)
        segments = [s for s in tail_decoded.split("/") if s]
        server_relative = "/" + "/".join(segments)
        object_name = "/".join(segments[3:]) or None
        parent_segments = segments[:3] if object_name is None else segments[:-1]
        return {
            "form": "direct_url",
            "host": host,
            "site_url": f"https://{host}/{segments[0]}/{segments[1]}",
            "site_name": segments[1],
            "library": segments[2] if len(segments) > 2 else None,
            "library_url": f"https://{host}/{_quote_path('/'.join(segments[:3]))}" if len(segments) > 2 else None,
            "object_name": object_name,
            "server_relative_path": server_relative,
            "parent_path": "/" + "/".join(parent_segments),
            "storage_url": f"https://{host}/{_quote_path('/'.join(parent_segments))}",
            "item_guid": d_guid,
            "notes": "输入的已经是存储地址，已做规范化处理；存储链接指向其父文件夹",
        }

    # ---- form 2: OneNote client link — not resolvable without API --------
    if "sourcedoc=" in parsed.query or "resid=" in parsed.query:
        raise ValueError(
            "这是 OneNote 客户端链接（sourcedoc/resid 形态），路径不在 URL 里，"
            "无法直接提取。请改用以下任一方式获取 /:o:/ 形态链接：\n"
            "1. 在 SharePoint 网页里打开该笔记本，从浏览器地址栏复制；\n"
            "2. 右键笔记本 →『复制链接』时选择『具有编辑权限的链接』后复制网页链接。")
    if "_layouts/15/Doc.aspx" in parsed.path:
        raise ValueError("这是 Office 文档打开链接——请改从 SharePoint 文档库"
                         "地址栏或『复制链接』获取分享链接。")

    raise ValueError("无法识别的链接形态。支持：/:o:/ 等原生分享链接、"
                     "或直接粘贴 SharePoint 存储地址。")


# ---------------------------------------------------------------------------
# Saved resolved links persistence (v22.7)
# ---------------------------------------------------------------------------

def _row_to_link(row: sqlite3.Row) -> dict:
    return {
        "link_id": row["link_id"],
        "server_relative_path": row["server_relative_path"],
        "raw_link": row["raw_link"],
        "form": row["form"],
        "host": row["host"],
        "site_url": row["site_url"],
        "site_name": row["site_name"],
        "library": row["library"],
        "library_url": row["library_url"],
        "object_name": row["object_name"],
        "parent_path": row["parent_path"],
        "storage_url": row["storage_url"],
        "item_guid": row["item_guid"],
        "notes": row["notes"],
        "graph_drive_id": row["graph_drive_id"],
        "graph_item_id": row["graph_item_id"],
        "created_at": row["created_at"],
    }


def save_resolved_link(conn: sqlite3.Connection, raw_link: str) -> dict:
    """Resolve ``raw_link`` and save to ``resolved_links``.

    If an entry with the same ``server_relative_path`` (case-insensitive)
    already exists, the existing record is preserved untouched and returned
    with ``already_exists=True``.
    """
    parsed = resolve_share_link(raw_link)
    srp = parsed["server_relative_path"]
    existing = conn.execute(
        "SELECT * FROM resolved_links WHERE LOWER(server_relative_path) = LOWER(?)",
        (srp,),
    ).fetchone()
    if existing is not None:
        return {**_row_to_link(existing), "already_exists": True}

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cur = conn.execute(
        "INSERT INTO resolved_links("
        "server_relative_path, raw_link, form, host, site_url, site_name, "
        "library, library_url, object_name, parent_path, storage_url, "
        "item_guid, notes, created_at"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            srp, str(raw_link).strip(), parsed["form"], parsed["host"],
            parsed["site_url"], parsed["site_name"], parsed.get("library"),
            parsed.get("library_url"), parsed.get("object_name"),
            parsed.get("parent_path"), parsed["storage_url"],
            parsed.get("item_guid"), parsed.get("notes"), now,
        ),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM resolved_links WHERE link_id = ?", (cur.lastrowid,)
    ).fetchone()
    return {**_row_to_link(row), "already_exists": False}


def list_resolved_links(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM resolved_links ORDER BY created_at DESC, link_id DESC"
    ).fetchall()
    return [_row_to_link(r) for r in rows]


def get_resolved_link(conn: sqlite3.Connection, link_id: int) -> dict | None:
    row = conn.execute(
        "SELECT * FROM resolved_links WHERE link_id = ?", (link_id,)
    ).fetchone()
    return _row_to_link(row) if row is not None else None


def delete_resolved_link(conn: sqlite3.Connection, link_id: int) -> bool:
    cur = conn.execute("DELETE FROM resolved_links WHERE link_id = ?", (link_id,))
    conn.commit()
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Item-level permission viewing & management (baseline + live Graph)
# ---------------------------------------------------------------------------

def _baseline_link_permissions(conn: sqlite3.Connection, link: dict) -> dict | None:
    """Look up permissions for a resolved link from the latest local scan."""
    srp = link["server_relative_path"]
    obj = conn.execute(
        "SELECT o.object_key, o.site_id, o.list_id, o.object_type, o.path, "
        "       o.unique_flag, o.scope_id, o.graph_drive_id "
        "FROM objects o "
        "JOIN v_latest_runs lr ON lr.site_id = o.site_id AND lr.run_id = o.last_seen_run_id "
        "WHERE LOWER(o.path) = LOWER(?) LIMIT 1",
        (srp,),
    ).fetchone()
    if obj is None:
        return None

    site_id = obj["site_id"]
    effective_scope_id = obj["scope_id"] if obj["unique_flag"] else None
    effective_scope_path = obj["path"] if obj["unique_flag"] else None
    inherited_scope = False

    if not effective_scope_id:
        # Walk up to deepest ancestor unique scope in the same site
        ancestors = conn.execute(
            "SELECT ps.scope_id, ps.root_path, ps.graph_drive_id, ps.graph_item_id "
            "FROM permission_scopes ps "
            "JOIN v_latest_runs lr ON lr.site_id = ps.site_id AND lr.run_id = ps.last_seen_run_id "
            "WHERE ps.site_id = ? AND ps.root_path IS NOT NULL "
            "ORDER BY LENGTH(ps.root_path) DESC",
            (site_id,),
        ).fetchall()
        srp_low = srp.lower().rstrip("/")
        for anc in ancestors:
            rp = (anc["root_path"] or "").lower().rstrip("/")
            if srp_low == rp or srp_low.startswith(rp + "/"):
                effective_scope_id = anc["scope_id"]
                effective_scope_path = anc["root_path"]
                inherited_scope = True
                break

    if not effective_scope_id:
        return None

    ps_row = conn.execute(
        "SELECT graph_drive_id, graph_item_id, root_path FROM permission_scopes "
        "WHERE scope_id = ?",
        (effective_scope_id,),
    ).fetchone()
    graph_drive_id = (ps_row["graph_drive_id"] if ps_row else None) or link.get("graph_drive_id")
    graph_item_id = (ps_row["graph_item_id"] if ps_row else None) or link.get("graph_item_id")

    if not graph_drive_id and obj["list_id"]:
        lib = conn.execute(
            "SELECT graph_drive_id FROM objects WHERE object_key = ?",
            (f"list:{obj['list_id']}",),
        ).fetchone()
        if lib:
            graph_drive_id = lib["graph_drive_id"]

    ra_rows = conn.execute(
        "SELECT ra.principal_key, ra.roles, ra.permission_id, "
        "       p.principal_type, p.email, p.display_name "
        "FROM role_assignments ra "
        "JOIN v_latest_runs lr ON lr.site_id = ? AND lr.run_id = ra.last_seen_run_id "
        "LEFT JOIN principals p ON p.principal_key = ra.principal_key "
        "WHERE ra.scope_id = ? "
        "ORDER BY p.principal_type, COALESCE(p.display_name, p.email, ra.principal_key)",
        (site_id, effective_scope_id),
    ).fetchall()

    grants = []
    for r in ra_rows:
        can_remove = (not inherited_scope) and bool(
            graph_drive_id and graph_item_id and r["permission_id"]
        )
        grants.append({
            "permission_id": r["permission_id"],
            "principal_key": r["principal_key"],
            "principal_type": r["principal_type"] or "other",
            "principal_name": r["display_name"] or r["email"] or r["principal_key"],
            "principal_email": r["email"],
            "roles": r["roles"] or "",
            "inherited": inherited_scope,
            "removable": can_remove,
        })

    sl_rows = conn.execute(
        "SELECT link_id, drive_id, graph_item_id, link_type, link_scope, "
        "       web_url, owner_email, owner_name, recipients_json, expiration "
        "FROM sharing_links sl "
        "JOIN v_latest_runs lr ON lr.site_id = ? AND lr.run_id = sl.last_seen_run_id "
        "WHERE sl.scope_id = ?",
        (site_id, effective_scope_id),
    ).fetchall()

    links = []
    for r in sl_rows:
        try:
            recipients = json.loads(r["recipients_json"] or "[]")
        except Exception:
            recipients = []
        d_id = r["drive_id"] or graph_drive_id
        i_id = r["graph_item_id"] or graph_item_id
        links.append({
            "link_id": r["link_id"],
            "link_type": r["link_type"],
            "link_scope": r["link_scope"],
            "web_url": r["web_url"],
            "owner_email": r["owner_email"],
            "owner_name": r["owner_name"],
            "recipients": recipients,
            "expiration": r["expiration"],
            "inherited": inherited_scope,
            "removable": (not inherited_scope) and bool(d_id and i_id and r["link_id"]),
        })

    note = (
        f"来自本地扫描基线（继承自上级作用域 {effective_scope_path}；如需单独管理该文件权限，请点「实时读取」）"
        if inherited_scope
        else "来自本地扫描基线（独立权限作用域）；如需最新状态或执行变更，建议先点「实时读取」"
    )
    return {
        "link": link,
        "source": "baseline",
        "graph_drive_id": graph_drive_id,
        "graph_item_id": graph_item_id,
        "effective_scope_path": effective_scope_path,
        "grants": grants,
        "links": links,
        "note": note,
    }


def _resolve_graph_ids_live(conn: sqlite3.Connection, link: dict, client: Any) -> tuple[str, str]:
    """Resolve and cache ``(graph_drive_id, graph_item_id)`` via Graph API."""
    drive_id = link.get("graph_drive_id")
    item_id = link.get("graph_item_id")
    if drive_id and item_id:
        return str(drive_id), str(item_id)

    # Strategy 1: Graph /shares/u!{base64url}/driveItem (works for /:o:/ and direct URLs)
    for candidate_url in (link.get("raw_link"), link.get("site_url")):
        if not candidate_url or candidate_url == link.get("site_url"):
            continue
        try:
            encoded = _encode_sharing_url(candidate_url)
            url = (f"{GRAPH_BASE}/shares/{encoded}/driveItem"
                   "?$select=id,name,webUrl,parentReference")
            body = entity(client.get_json(url))
            found_item = body.get("id")
            found_drive = (body.get("parentReference") or {}).get("driveId")
            if found_drive and found_item:
                drive_id, item_id = str(found_drive), str(found_item)
                break
        except Exception as err:
            LOGGER.info("[ONENOTE] /shares lookup fallback: %s", err)

    # Strategy 2: resolve site -> drives -> match library -> _path_lookup
    if not (drive_id and item_id):
        parsed_site = urllib.parse.urlsplit(link["site_url"])
        host = parsed_site.hostname or link["host"]
        site_path = parsed_site.path.rstrip("/")
        drives_url = f"{GRAPH_BASE}/sites/{host}:{site_path}:/drives?$select=id,name,webUrl"
        drives_resp = client.get_json(drives_url)
        srp = link["server_relative_path"].rstrip("/")
        srp_low = srp.lower()
        lib_root = ""
        for drv in entries(drives_resp):
            if not isinstance(drv, dict):
                continue
            wurl = drv.get("webUrl") or ""
            if not wurl:
                continue
            drv_path = parse_srp(wurl).rstrip("/")
            drv_low = drv_path.lower()
            if srp_low == drv_low or srp_low.startswith(drv_low + "/"):
                drive_id = str(drv.get("id") or "")
                lib_root = drv_path
                break
        if not drive_id:
            raise ValueError(f"未能在站点 {link['site_url']} 找到匹配路径 {srp} 的文档库")
        if srp_low == lib_root.lower():
            root_meta = entity(client.get_json(f"{GRAPH_BASE}/drives/{drive_id}/root?$select=id"))
            item_id = root_meta.get("id")
        else:
            item_id = _path_lookup(client, drive_id, lib_root, srp)
        if not item_id:
            raise ValueError(f"未能在 SharePoint 中定位对象 {srp}（可能已删除、移动或无访问权限）")

    conn.execute(
        "UPDATE resolved_links SET graph_drive_id = ?, graph_item_id = ? WHERE link_id = ?",
        (str(drive_id), str(item_id), link["link_id"]),
    )
    conn.commit()
    return str(drive_id), str(item_id)


def get_link_permissions(conn: sqlite3.Connection, link_id: int, *,
                         mode: str = "auto", client: Any | None = None) -> dict:
    """Fetch permissions for a saved resolved link (baseline or live Graph)."""
    link = get_resolved_link(conn, link_id)
    if link is None:
        raise KeyError(f"未找到链接记录 #{link_id}")

    if mode in ("baseline", "auto"):
        base = _baseline_link_permissions(conn, link)
        if base is not None:
            return base
        if mode == "baseline" or client is None:
            return {
                "link": link,
                "source": "not_in_baseline",
                "graph_drive_id": link.get("graph_drive_id"),
                "graph_item_id": link.get("graph_item_id"),
                "effective_scope_path": None,
                "grants": [],
                "links": [],
                "note": "本地扫描底账中未找到该路径（可能尚未扫描该站点或为新建文件），请点击「实时读取（SharePoint）」直接从租户获取权限。",
            }

    if client is None:
        raise ValueError("实时读取需要可用的 Graph/SharePoint 客户端")

    drive_id, item_id = _resolve_graph_ids_live(conn, link, client)
    parsed_list = expand_item(client, drive_id, item_id)

    grants: list[dict] = []
    links: list[dict] = []
    for p in parsed_list:
        inherited = bool(p.get("inherited"))
        if p.get("link"):
            lk = p["link"]
            owner = p.get("owner") or {}
            links.append({
                "link_id": p.get("permission_id"),
                "link_type": lk.get("type"),
                "link_scope": lk.get("scope"),
                "web_url": lk.get("web_url"),
                "owner_email": owner.get("email"),
                "owner_name": owner.get("name"),
                "recipients": p.get("recipients") or [],
                "expiration": p.get("expiration"),
                "inherited": inherited,
                "removable": (not inherited) and bool(p.get("permission_id")),
            })
        elif p.get("principal") and p["principal"].get("key"):
            pr = p["principal"]
            grants.append({
                "permission_id": p.get("permission_id"),
                "principal_key": pr["key"],
                "principal_type": pr.get("type") or "other",
                "principal_name": pr.get("name") or pr.get("email") or pr["key"],
                "principal_email": pr.get("email"),
                "roles": p.get("roles") or "",
                "inherited": inherited,
                "removable": (not inherited) and bool(p.get("permission_id")),
            })

    updated_link = get_resolved_link(conn, link_id) or link
    return {
        "link": updated_link,
        "source": "live",
        "graph_drive_id": drive_id,
        "graph_item_id": item_id,
        "effective_scope_path": updated_link["server_relative_path"],
        "grants": grants,
        "links": links,
        "note": "实时读取自 SharePoint / Microsoft Graph（直接权限可直接撤销，继承权限需在其上级目录管理）。",
    }


def build_link_grant_plan(conn: sqlite3.Connection, link_id: int, email: str,
                          roles: str = "read", *, client: Any | None = None) -> dict:
    """Build a standard remediation plan to grant read/write access on a saved link."""
    link = get_resolved_link(conn, link_id)
    if link is None:
        raise KeyError(f"未找到链接记录 #{link_id}")
    email = str(email or "").strip()
    if not email or "@" not in email:
        raise ValueError("请输入有效的用户邮箱地址")
    roles = str(roles or "read").strip().lower()
    if roles not in ("read", "write"):
        raise ValueError("授权角色仅支持 read（只读）或 write（可编辑）")

    drive_id = link.get("graph_drive_id")
    item_id = link.get("graph_item_id")
    if not (drive_id and item_id):
        if client is None:
            raise ValueError("尚未定位该对象的 Graph ID，请先执行一次「实时读取（SharePoint）」")
        drive_id, item_id = _resolve_graph_ids_live(conn, link, client)

    op_id = f"link_grant_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:6]}"
    return {
        "operation_id": op_id,
        "target_email": email,
        "site_url": link["site_url"],
        "summary": {"selected": 1, "auto_operations": 1, "manual_operations": 0},
        "operations": [{
            "op": "grant_permission",
            "method": "graph",
            "path": link["server_relative_path"],
            "graph_drive_id": drive_id,
            "graph_item_id": item_id,
            "principal_email": email,
            "principal_key": f"user:{email.lower()}",
            "roles": roles,
            "note": f"为 {email} 授予 {roles} 权限",
        }],
        "skipped": [],
    }


def build_link_revoke_plan(conn: sqlite3.Connection, link_id: int, items: list[dict],
                           *, client: Any | None = None) -> dict:
    """Build a standard remediation plan to revoke selected grants/links on a saved link."""
    link = get_resolved_link(conn, link_id)
    if link is None:
        raise KeyError(f"未找到链接记录 #{link_id}")
    if not items:
        raise ValueError("请先勾选至少一项需要撤销的权限或共享链接")

    drive_id = link.get("graph_drive_id")
    item_id = link.get("graph_item_id")
    if not (drive_id and item_id):
        if client is None:
            raise ValueError("尚未定位该对象的 Graph ID，请先执行一次「实时读取（SharePoint）」")
        drive_id, item_id = _resolve_graph_ids_live(conn, link, client)

    operations: list[dict] = []
    skipped: list[dict] = []
    for it in items:
        kind = it.get("kind")
        pid = it.get("permission_id") or it.get("link_id")
        if not pid:
            skipped.append({"reason": "缺少 permission_id", **it})
            continue
        if kind == "link":
            operations.append({
                "op": "revoke_sharing_link",
                "method": "graph",
                "path": link["server_relative_path"],
                "graph_drive_id": drive_id,
                "graph_item_id": item_id,
                "link_id": str(pid),
                "link_scope": it.get("link_scope"),
                "link_type": it.get("link_type"),
                "note": f"撤销共享链接 ({it.get('link_type') or ''}/{it.get('link_scope') or ''})",
            })
        else:
            operations.append({
                "op": "delete_role_assignment",
                "method": "graph",
                "path": link["server_relative_path"],
                "graph_drive_id": drive_id,
                "graph_item_id": item_id,
                "graph_permission_id": str(pid),
                "principal_key": it.get("principal_key"),
                "principal_email": it.get("principal_email"),
                "roles": it.get("roles"),
                "note": f"撤销 {it.get('principal_email') or it.get('principal_key') or pid} 的直接权限",
            })

    target_label = (
        items[0].get("principal_email")
        or items[0].get("principal_key")
        or link.get("object_name")
        or link["server_relative_path"]
    )
    op_id = f"link_revoke_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:6]}"
    return {
        "operation_id": op_id,
        "target_email": str(target_label),
        "site_url": link["site_url"],
        "summary": {
            "selected": len(items),
            "auto_operations": len(operations),
            "manual_operations": len(skipped),
        },
        "operations": operations,
        "skipped": skipped,
    }


def save_resolved_links_batch(conn: sqlite3.Connection, raw_links: list[str]) -> dict:
    """Resolve and persist multiple links in batch without overwriting duplicates.

    Blank lines are ignored. Duplicate ``server_relative_path`` entries
    (case-insensitive, whether already in DB or earlier in the same batch)
    are preserved untouched and reported with ``status='skipped'``.
    """
    results: list[dict] = []
    added = 0
    skipped = 0
    failed = 0
    for raw in raw_links or []:
        text = str(raw or "").strip()
        if not text:
            continue
        try:
            saved = save_resolved_link(conn, text)
            if saved.get("already_exists"):
                skipped += 1
                results.append({
                    "raw_link": text,
                    "status": "skipped",
                    "link": saved,
                    "error": None,
                })
            else:
                added += 1
                results.append({
                    "raw_link": text,
                    "status": "added",
                    "link": saved,
                    "error": None,
                })
        except Exception as exc:
            failed += 1
            results.append({
                "raw_link": text,
                "status": "failed",
                "link": None,
                "error": str(exc),
            })
    return {
        "total": len(results),
        "added": added,
        "skipped": skipped,
        "failed": failed,
        "results": results,
    }


def build_link_remove_recipient_plan(
    conn: sqlite3.Connection,
    link_id: int,
    sharing_link_id: str,
    remove_email: str,
    current_recipients: list[dict],
    *,
    link_type: str | None = None,
    link_scope: str | None = None,
    client: Any | None = None,
) -> dict:
    """Build a remediation plan to remove one recipient from a multi-person sharing link."""
    link = get_resolved_link(conn, link_id)
    if link is None:
        raise KeyError(f"未找到链接记录 #{link_id}")
    sid = str(sharing_link_id or "").strip()
    if not sid:
        raise ValueError("缺少共享链接 ID（sharing_link_id）")
    target_email = str(remove_email or "").strip()
    if not target_email or "@" not in target_email:
        raise ValueError("请提供要移出的有效邮箱地址")

    cleaned: list[dict] = []
    found = False
    for rec in current_recipients or []:
        email = str((rec or {}).get("email") or "").strip()
        if not email:
            continue
        if email.lower() == target_email.lower():
            found = True
            continue
        entry: dict[str, Any] = {"email": email}
        name = (rec or {}).get("name")
        if name:
            entry["name"] = str(name)
        cleaned.append(entry)

    if not found:
        raise ValueError(f"该共享链接的接收人列表中未找到 {target_email}")
    if not cleaned:
        raise ValueError("该共享链接仅剩此 1 名接收人，请直接撤销整条共享链接")

    drive_id = link.get("graph_drive_id")
    item_id = link.get("graph_item_id")
    if not (drive_id and item_id):
        if client is None:
            raise ValueError("尚未定位该对象的 Graph ID，请先执行一次「实时读取（SharePoint）」")
        drive_id, item_id = _resolve_graph_ids_live(conn, link, client)

    lt = str(link_type or "").lower()
    roles = ["write"] if ("edit" in lt or "write" in lt) else ["read"]
    op_id = f"link_rm_rec_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:6]}"
    return {
        "operation_id": op_id,
        "target_email": target_email,
        "site_url": link["site_url"],
        "summary": {"selected": 1, "auto_operations": 1, "manual_operations": 0},
        "operations": [{
            "op": "update_sharing_link_recipients",
            "method": "graph",
            "path": link["server_relative_path"],
            "graph_drive_id": drive_id,
            "graph_item_id": item_id,
            "link_id": sid,
            "link_type": link_type,
            "link_scope": link_scope,
            "removed_email": target_email,
            "remaining_recipients": cleaned,
            "roles": roles,
            "note": f"从共享链接移出 {target_email}（保留 {len(cleaned)} 人）",
        }],
        "skipped": [],
    }
