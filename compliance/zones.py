"""v20.0 — protected-zone (whitelist) registry: zones + allowlist CRUD.

Zone semantics (user-confirmed design, round 43-45 discussion):
- A zone is a FOLDER on one site (server-relative path) under governance:
  every object inside it (including the root itself) is checked against the
  zone allowlist.
- Allowlist is GROUP-first + a few exception users; each entry carries an
  optional per-entry role ceiling (falls back to the zone's max_role).
- link_policy governs sharing links inside the zone:
    'none'   : no links allowed at all
    'people' : person-specific links allowed (recipients must be allowlisted);
               organization/anonymous links flagged
    'any'    : broad links tolerated but always surfaced as blind spots
- System principals (Limited Access*, SharingLinks.*) are never allowlisted
  nor flagged — they are SharePoint plumbing, consistent with query/offboarding.

All functions are pure SQLite work (no API calls).
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any
from urllib.parse import unquote, urlsplit

from store.schema import get_latest_full_runs, spgroup_key

VALID_LINK_POLICIES = ("none", "people", "any")
VALID_MAX_ROLES = ("read", "write", "owner")
VALID_STATUSES = ("open", "acknowledged", "dismissed", "resolved")
_UNSET = object()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _is_system_name(name: str | None) -> bool:
    name = str(name or "")
    return name.startswith("Limited Access") or name.startswith("SharingLinks.")


def _normalize_path(path: str) -> str:
    """Accepts pasted FULL URLs (https://tenant.sharepoint.com/sites/X/...
    with %20 encoding and query strings) and returns the server-relative
    path the baseline stores (decoded, trailing slash stripped)."""
    p = str(path or "").strip()
    if "://" in p:
        p = urlsplit(p).path or ""
    try:
        p = unquote(p)
    except Exception:
        pass
    p = "/" + p.strip().strip("/")
    return p.rstrip("/") or "/"


def zone_in_baseline(conn: sqlite3.Connection, zone: dict) -> bool:
    """True when the zone's folder path exists in the latest scan baseline."""
    folder_path = _normalize_path(zone["folder_path"])
    runs = get_latest_full_runs(conn, zone["site_id"])
    if runs:
        ph = ",".join("?" for _ in runs)
        row = conn.execute(
            "SELECT 1 FROM objects WHERE site_id = ? AND path = ? "
            f"AND last_seen_run_id IN ({ph}) LIMIT 1",
            [zone["site_id"], folder_path, *runs],
        ).fetchone()
        return row is not None
    row = conn.execute(
        "SELECT 1 FROM objects WHERE site_id = ? AND path = ? LIMIT 1",
        (zone["site_id"], folder_path),
    ).fetchone()
    return row is not None


# ---------------------------------------------------------------------------
# Zone CRUD
# ---------------------------------------------------------------------------

def list_zones(conn: sqlite3.Connection, *, site_id: str | None = None,
               include_disabled: bool = True) -> list[dict]:
    """Zones with per-zone open-findings counts and last check time."""
    where = "WHERE z.site_id = ?" if site_id else ""
    params: list = [site_id] if site_id else []
    if not include_disabled:
        where += (" AND " if where else "WHERE ") + "z.enabled = 1"
    rows = [dict(r) for r in conn.execute(
        "SELECT z.zone_id, z.site_id, z.name, z.folder_path, z.description, "
        "z.link_policy, z.max_role, z.enabled, z.created_at, z.updated_at "
        f"FROM protected_zones z {where} ORDER BY z.zone_id", params)]
    for zone in rows:
        stats = conn.execute(
            "SELECT COUNT(*) AS total, "
            "SUM(CASE WHEN severity IN ('critical','high') THEN 1 ELSE 0 END) AS severe "
            "FROM compliance_findings WHERE zone_id = ? AND status = 'open'",
            (zone["zone_id"],)).fetchone()
        last = conn.execute(
            "SELECT checked_at, check_mode, check_run_id FROM compliance_findings "
            "WHERE zone_id = ? ORDER BY checked_at DESC, finding_id DESC LIMIT 1",
            (zone["zone_id"],)).fetchone()
        zone["open_findings"] = stats["total"] or 0
        zone["open_severe"] = stats["severe"] or 0
        zone["last_checked_at"] = last["checked_at"] if last else None
        zone["last_check_mode"] = last["check_mode"] if last else None
        zone["allowlist_count"] = conn.execute(
            "SELECT COUNT(*) FROM zone_allowlist WHERE zone_id = ?",
            (zone["zone_id"],)).fetchone()[0]
    return rows


def get_zone(conn: sqlite3.Connection, zone_id: int) -> dict:
    row = conn.execute(
        "SELECT zone_id, site_id, name, folder_path, description, link_policy, "
        "max_role, enabled, created_at, updated_at FROM protected_zones "
        "WHERE zone_id = ?", (zone_id,)).fetchone()
    if row is None:
        raise ValueError(f"白名单区域不存在: {zone_id}")
    return dict(row)


def create_zone(conn: sqlite3.Connection, site_id: str, name: str, folder_path: str,
                *, link_policy: str = "people", max_role: str = "write",
                description: str | None = None) -> dict:
    """Create one protected zone. folder_path is the server-relative path."""
    if link_policy not in VALID_LINK_POLICIES:
        raise ValueError(f"link_policy 必须是 {'/'.join(VALID_LINK_POLICIES)}")
    if max_role not in VALID_MAX_ROLES:
        raise ValueError(f"max_role 必须是 {'/'.join(VALID_MAX_ROLES)}")
    name = str(name or "").strip()
    folder_path = _normalize_path(folder_path)
    if not name:
        raise ValueError("区域名称不能为空")
    if not folder_path or folder_path == "/":
        raise ValueError("folder_path 不能为空（应为服务端相对路径，如 /sites/TS/Docs/Confidential）")
    duplicate = conn.execute(
        "SELECT zone_id FROM protected_zones WHERE site_id = ? AND folder_path = ?",
        (site_id, folder_path)).fetchone()
    if duplicate:
        raise ValueError(f"该路径已有白名单区域（zone {duplicate['zone_id']}）")
    now = _now()
    cursor = conn.execute(
        "INSERT INTO protected_zones(site_id, name, folder_path, description, "
        "link_policy, max_role, enabled, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)",
        (site_id, name, folder_path, description, link_policy, max_role, now, now))
    conn.commit()
    return get_zone(conn, cursor.lastrowid)


def update_zone(conn: sqlite3.Connection, zone_id: int, *, name: str | None = None,
                description: str | None = None, link_policy: str | None = None,
                max_role: str | None = None, enabled: bool | None = None) -> dict:
    get_zone(conn, zone_id)
    fields, params = [], []
    if name is not None:
        if not str(name).strip():
            raise ValueError("区域名称不能为空")
        fields.append("name = ?"); params.append(str(name).strip())
    if description is not None:
        fields.append("description = ?"); params.append(description)
    if link_policy is not None:
        if link_policy not in VALID_LINK_POLICIES:
            raise ValueError(f"link_policy 必须是 {'/'.join(VALID_LINK_POLICIES)}")
        fields.append("link_policy = ?"); params.append(link_policy)
    if max_role is not None:
        if max_role not in VALID_MAX_ROLES:
            raise ValueError(f"max_role 必须是 {'/'.join(VALID_MAX_ROLES)}")
        fields.append("max_role = ?"); params.append(max_role)
    if enabled is not None:
        fields.append("enabled = ?"); params.append(1 if enabled else 0)
    if fields:
        fields.append("updated_at = ?"); params.append(_now())
        params.append(zone_id)
        conn.execute(f"UPDATE protected_zones SET {', '.join(fields)} WHERE zone_id = ?",
                     params)
        conn.commit()
    return get_zone(conn, zone_id)


def delete_zone(conn: sqlite3.Connection, zone_id: int) -> int:
    get_zone(conn, zone_id)
    conn.execute("DELETE FROM compliance_findings WHERE zone_id = ?", (zone_id,))
    conn.execute("DELETE FROM compliance_seen WHERE zone_id = ?", (zone_id,))
    conn.execute("DELETE FROM compliance_check_runs WHERE zone_id = ?", (zone_id,))
    conn.execute("DELETE FROM zone_allowlist WHERE zone_id = ?", (zone_id,))
    conn.execute("DELETE FROM protected_zones WHERE zone_id = ?", (zone_id,))
    conn.commit()
    return zone_id


# ---------------------------------------------------------------------------
# Allowlist CRUD
# ---------------------------------------------------------------------------

def list_allowlist(conn: sqlite3.Connection, zone_id: int) -> list[dict]:
    get_zone(conn, zone_id)
    return [dict(r) for r in conn.execute(
        "SELECT entry_id, zone_id, principal_key, principal_type, display_name, "
        "email, max_role, note, created_at FROM zone_allowlist "
        "WHERE zone_id = ? ORDER BY principal_type, principal_key", (zone_id,))]


def add_allow_entry(conn: sqlite3.Connection, zone_id: int, principal_key: str,
                    principal_type: str, *, display_name: str | None = None,
                    email: str | None = None, max_role: str | None = None,
                    note: str | None = None) -> dict:
    get_zone(conn, zone_id)
    principal_key = str(principal_key or "").strip()
    if not principal_key:
        raise ValueError("principal_key 不能为空")
    if principal_type not in ("user", "spgroup", "m365group"):
        raise ValueError("principal_type 必须是 user/spgroup/m365group")
    if principal_type == "user":
        raw_user = principal_key[5:] if principal_key.lower().startswith("user:") else principal_key
        principal_key = f"user:{raw_user.strip().lower()}"
    if principal_type == "spgroup" and principal_key.count(":") == 1:
        # short form from the UI/API ('spgroup:3') -> site-qualified key
        principal_key = spgroup_key(get_zone(conn, zone_id)["site_id"],
                                    principal_key.split(":")[1])
    if max_role is not None and max_role not in VALID_MAX_ROLES:
        raise ValueError(f"max_role 必须是 {'/'.join(VALID_MAX_ROLES)}")
    existing = conn.execute(
        "SELECT entry_id FROM zone_allowlist WHERE zone_id = ? AND principal_key = ?",
        (zone_id, principal_key)).fetchone()
    if existing:
        raise ValueError(f"该主体已在白名单中（entry {existing['entry_id']}）")
    now = _now()
    cursor = conn.execute(
        "INSERT INTO zone_allowlist(zone_id, principal_key, principal_type, "
        "display_name, email, max_role, note, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (zone_id, principal_key, principal_type, display_name, email,
         max_role, note, now))
    conn.commit()
    row = conn.execute("SELECT * FROM zone_allowlist WHERE entry_id = ?",
                       (cursor.lastrowid,)).fetchone()
    return dict(row)


def remove_allow_entry(conn: sqlite3.Connection, zone_id: int, entry_id: int) -> int:
    get_zone(conn, zone_id)
    row = conn.execute("SELECT entry_id FROM zone_allowlist WHERE entry_id = ? "
                       "AND zone_id = ?", (entry_id, zone_id)).fetchone()
    if row is None:
        raise ValueError(f"白名单条目不存在: {entry_id}")
    conn.execute("DELETE FROM zone_allowlist WHERE entry_id = ?", (entry_id,))
    conn.commit()
    return entry_id


def update_allow_entry(conn: sqlite3.Connection, zone_id: int, entry_id: int,
                       *, max_role: Any = _UNSET, note: Any = _UNSET,
                       display_name: Any = _UNSET) -> dict:
    """Edit one allowlist entry (role ceiling / note / display name).

    Passing max_role=None explicitly clears the per-entry ceiling back to
    the zone default; omitting max_role leaves it unchanged.
    """
    get_zone(conn, zone_id)
    row = conn.execute("SELECT * FROM zone_allowlist WHERE entry_id = ? "
                       "AND zone_id = ?", (entry_id, zone_id)).fetchone()
    if row is None:
        raise ValueError(f"白名单条目不存在: {entry_id}")
    fields, params = [], []
    if max_role is not _UNSET:
        if max_role is not None and max_role not in VALID_MAX_ROLES:
            raise ValueError(f"max_role 必须是 {'/'.join(VALID_MAX_ROLES)}")
        fields.append("max_role = ?"); params.append(max_role)
    if note is not _UNSET:
        fields.append("note = ?"); params.append(note)
    if display_name is not _UNSET:
        fields.append("display_name = ?"); params.append(display_name)
    if fields:
        params.append(entry_id)
        conn.execute(f"UPDATE zone_allowlist SET {', '.join(fields)} "
                     "WHERE entry_id = ?", params)
        conn.commit()
    return dict(conn.execute("SELECT * FROM zone_allowlist WHERE entry_id = ?",
                             (entry_id,)).fetchone())


# ---------------------------------------------------------------------------
# Import current state (freeze baseline as the initial allowlist)
# ---------------------------------------------------------------------------

def import_current_state(conn: sqlite3.Connection, zone_id: int) -> dict:
    """Freeze the zone's CURRENT effective principals as the initial allowlist.

    Every principal (user/group) currently holding access on the zone's
    effective scopes becomes an allowlist entry with its observed role as the
    per-entry ceiling — so a freshly-imported zone starts clean and only
    future DEVIATIONS get flagged ("先冻结，后盯增量").
    """
    from compliance.engine import collect_zone_state

    zone = get_zone(conn, zone_id)
    runs = get_latest_full_runs(conn, zone["site_id"])
    if not runs:
        raise ValueError(f"站点 {zone['site_id']} 尚无成功扫描，无法导入当前权限")
    scopes, _, _ = collect_zone_state(conn, zone, runs)
    if not scopes:
        raise ValueError(f"区域路径在底账中不存在: {zone['folder_path']}")

    added, skipped = 0, 0
    for scope in scopes:
        for grant in scope["grants"]:
            key = grant.get("principal_key")
            if not key:
                continue
            if key.startswith("other:") or _is_system_name(grant.get("principal_name")):
                skipped += 1
                continue
            roles = grant.get("roles") or ""
            observed = "read"
            for token in roles.split(";"):
                if token == "owner":
                    observed = "owner"
                    break
                if token == "write":
                    observed = "write"
            try:
                add_allow_entry(conn, zone_id, key, grant.get("principal_type"),
                                display_name=grant.get("principal_name"),
                                email=grant.get("principal_email"),
                                max_role=observed,
                                note="导入自当前权限状态")
                added += 1
            except ValueError:
                skipped += 1
    return {"zone_id": zone_id, "added": added, "skipped": skipped,
            "scopes": len(scopes)}


def allowlist_candidates(conn: sqlite3.Connection, zone_id: int,
                         keyword: str | None = None,
                         *, limit: int = 50) -> dict:
    """Browse-and-pick allowlist source list, straight from the baseline.

    Returns candidate GROUPS (site groups, 组优先) and USERS (member
    directory) not yet on the zone allowlist — so the UI can offer a
    searchable picker instead of free-typed emails.
    """
    zone = get_zone(conn, zone_id)
    existing = {r["principal_key"] for r in conn.execute(
        "SELECT principal_key FROM zone_allowlist WHERE zone_id = ?",
        (zone_id,))}
    kw = str(keyword or "").strip().lower()

    # groups: site groups of this zone's site (exclude SharePoint plumbing)
    groups = []
    runs = get_latest_full_runs(conn, zone["site_id"])
    if runs:
        ph = ",".join("?" for _ in runs)
        for g in conn.execute(
            f"SELECT group_id, group_name FROM site_groups "
            f"WHERE site_id = ? AND last_seen_run_id IN ({ph}) "
            f"ORDER BY group_id",
            [zone["site_id"], *runs]):
            name = str(g["group_name"] or "")
            if name.startswith(("Limited Access", "SharingLinks.")):
                continue
            key = spgroup_key(zone["site_id"], g["group_id"])
            if key in existing or (kw and kw not in name.lower()):
                continue
            groups.append({"principal_key": key, "principal_type": "spgroup",
                           "display_name": name, "email": None,
                           "summary": "站点组"})

    # users: the member directory of this site (shared interface)
    from query.offboarding import list_site_members
    directory = list_site_members(conn, site_id=zone["site_id"])
    users = []
    for m in directory.get("members", []):
        email = str((m.get("email") or "")).strip()
        if not email:
            continue
        key = f"user:{email.lower()}"
        if key in existing:
            continue
        name = str(m.get("name") or "")
        if kw and kw not in email.lower() and kw not in name.lower():
            continue
        users.append({"principal_key": key, "principal_type": "user",
                      "display_name": name or None, "email": email,
                      "summary": f"{len(m.get('groups') or [])} 组 / "
                                 f"{len(m.get('direct_grants') or [])} 直接授权 / "
                                 f"{m.get('links_owned', 0)} 链接"})
    return {"groups": groups[:limit], "users": users[:limit]}
