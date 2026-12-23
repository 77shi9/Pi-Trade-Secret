"""v20.0 — whitelist compliance engine (zone checks + finding persistence).

Two check modes:
- 'baseline' (offline, instant): evaluates the zone against the latest full
  scan stored in SQLite. No API calls.
- 'live' (targeted micro-scan, seconds): re-fetches CURRENT permissions for
  the zone's effective scopes via Graph (library root / item permissions),
  then evaluates the fresh data. Web-scope grants cannot be re-fetched live
  (REST roleassignments is 403-proven) and fall back to baseline with a note.
  Live checks NEVER write to the baseline tables — they only produce a
  scan_runs row (scan_mode='zone') plus compliance_findings.

Finding types (agreed design):
  extra_principal   名单外的人员/组拿到了区域内的权限
  excess_role       名单内主体权限超过允许上限（excess vs zone/entry max_role）
  disallowed_link   违反区域链接政策的共享链接 / 链接收件人不在名单内
  unverifiable      不可核验盲区：任何人链接、全组织链接、无法解析身份的授权

Severity: critical > high > medium > info.

Policy detail:
- anonymous ("anyone") links are ALWAYS surfaced (type unverifiable,
  severity critical) — they cannot be enumerated regardless of policy.
- organization links: policy none/people -> disallowed_link(high);
  policy any -> unverifiable(high). Blind spots are never silenced.
- person links (scope 'users') under policy none -> disallowed_link;
  under people/any -> recipients must be allowlisted (user itself or member
  of an allowlisted group); offending recipients -> disallowed_link(high).
- system plumbing principals (Limited Access*, SharingLinks.*) and
  unresolvable 'other:' identities are never flagged as extra_principal
  ('other' becomes unverifiable instead).
- Web-scope grants are evaluated only when the zone root IS the site (or
  inherits up to the site root): folder-level zones govern folder-level exceptions;
  site-wide baseline grants are a site-admin concern, not a zone concern.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from compliance.zones import (_is_system_name, get_zone, VALID_STATUSES)
from store.schema import get_latest_full_runs, is_site_scope, site_scope_id

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
_ROLE_LEVEL = {"read": 1, "write": 2, "owner": 3}
_ROLE_TOKENS = {"read", "write", "owner", "full control", "contribute", "edit"}
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "info": 3}


# ---------------------------------------------------------------------------
# Role helpers
# ---------------------------------------------------------------------------

def _role_level(token: str) -> int:
    token = str(token or "").strip().lower()
    if token in ("owner", "full control"):
        return 3
    if token in ("write", "contribute", "edit"):
        return 2
    if token in ("read",):
        return 1
    return 3  # unknown roles are treated conservatively as highest


def _top_severity(roles: str) -> str:
    level = max((_role_level(t) for t in str(roles or "").split(";")), default=1)
    if level >= 3:
        return "critical"
    if level == 2:
        return "high"
    return "medium"


# ---------------------------------------------------------------------------
# Zone scope resolution (shared by baseline & live)
# ---------------------------------------------------------------------------

def effective_scopes(conn: sqlite3.Connection, site_id: str,
                     folder_path: str) -> tuple[list[str], dict | None]:
    """Scope keys governing the zone root + every unique object in the subtree.

    Returns (scope_keys, zone_root_row). zone_root_row is None when the path
    is unknown to the baseline (typo / not yet scanned).
    """
    folder_path = "/" + str(folder_path or "").strip().strip("/")
    escaped_prefix = (folder_path.replace("\\", "\\\\")
                      .replace("%", "\\%").replace("_", "\\_"))
    rows = [dict(r) for r in conn.execute(
        "SELECT object_key, object_type, path, name, parent_path, unique_flag, list_id "
        "FROM objects WHERE site_id = ? AND (path = ? OR path LIKE ? ESCAPE '\\')",
        (site_id, folder_path, escaped_prefix + "/%"))]
    root = next((r for r in rows if r["path"] == folder_path), None)
    scope_keys: list[str] = []

    if root is None:
        return [], None

    if root["unique_flag"]:
        root_effective = root["object_key"]
    else:
        # walk up until the nearest unique ancestor (or the site root)
        current = root["parent_path"]
        root_effective = site_scope_id(site_id)
        for _ in range(60):
            if not current:
                break
            parent = conn.execute(
                "SELECT object_key, unique_flag, parent_path FROM objects "
                "WHERE site_id = ? AND path = ?", (site_id, current)).fetchone()
            if parent is None:
                break
            if parent["unique_flag"]:
                root_effective = parent["object_key"]
                break
            current = parent["parent_path"]
    if root_effective not in scope_keys:
        scope_keys.append(root_effective)
    for row in rows:
        if row["unique_flag"] and row["object_key"] != root["object_key"]:
            if row["object_key"] not in scope_keys:
                scope_keys.append(row["object_key"])
    return scope_keys, root


def _scope_details(conn: sqlite3.Connection, site_id: str,
                   scope_key: str) -> dict:
    row = conn.execute(
        "SELECT scope_id, scope_type, root_path, graph_drive_id, graph_item_id "
        "FROM permission_scopes WHERE scope_id = ?", (scope_key,)).fetchone()
    if row is not None:
        details = dict(row)
        details["live_capable"] = not is_site_scope(scope_key)
        return details
    if is_site_scope(scope_key):
        site_row = conn.execute(
            "SELECT site_url FROM scan_runs WHERE site_id = ? "
            "ORDER BY started_at DESC, rowid DESC LIMIT 1", (site_id,)).fetchone()
        return {"scope_id": scope_key, "scope_type": "site",
                "root_path": site_row["site_url"] if site_row else None,
                "graph_drive_id": None, "graph_item_id": None,
                "live_capable": False}
    return {"scope_id": scope_key, "scope_type": None, "root_path": None,
            "graph_drive_id": None, "graph_item_id": None, "live_capable": False}


# ---------------------------------------------------------------------------
# Grant/link collection: baseline (SQLite) and live (Graph)
# ---------------------------------------------------------------------------

def _baseline_scope(conn: sqlite3.Connection, runs: list[str], scope_key: str) -> dict:
    run_ph = ",".join("?" for _ in runs)
    grants = [dict(r) for r in conn.execute(
        "SELECT ra.principal_key, ra.roles, ra.permission_id, ra.principal_id, "
        "p.principal_type, p.email AS principal_email, "
        "p.display_name AS principal_name "
        "FROM role_assignments ra LEFT JOIN principals p ON p.principal_key = ra.principal_key "
        f"WHERE ra.scope_id = ? AND ra.last_seen_run_id IN ({run_ph})",
        [scope_key, *runs])]
    links = []
    for r in conn.execute(
        "SELECT sl.link_id, sl.link_type, sl.link_scope, sl.web_url, "
        "sl.recipients_json, sl.recipient_count, sl.owner_email, "
        "sl.drive_id, sl.graph_item_id "
        f"FROM sharing_links sl WHERE sl.scope_id = ? AND sl.last_seen_run_id IN ({run_ph})",
        [scope_key, *runs]):
        row = dict(r)
        try:
            raw = json.loads(row.pop("recipients_json") or "[]")
        except json.JSONDecodeError:
            raw = []
        row["recipients"] = [
            {"email": (i.get("user") or {}).get("email"),
             "name": (i.get("user") or {}).get("displayName")}
            for i in raw if isinstance(i, dict) and isinstance(i.get("user"), dict)]
        links.append(row)
    return {"grants": grants, "links": links, "source": "baseline"}


def _normalize_parsed(parsed: dict) -> tuple[dict | None, dict | None]:
    """parse_permission output -> (grant | None, link | None)."""
    link = None
    grant = None
    if parsed.get("link"):
        link_obj = parsed["link"]
        recipients = []
        for r in link_obj.get("recipients") or []:
            identity = r.get("user") if isinstance(r, dict) else None
            if isinstance(identity, dict):
                recipients.append({"email": identity.get("email"),
                                   "name": identity.get("displayName")})
        owner = link_obj.get("owner") or {}
        link = {"link_id": link_obj.get("link_id"), "link_type": link_obj.get("link_type"),
                "link_scope": link_obj.get("link_scope"), "web_url": link_obj.get("web_url"),
                "recipients": recipients,
                "recipient_count": link_obj.get("recipient_count") or len(recipients),
                "owner_email": owner.get("email"),
                "drive_id": None, "graph_item_id": None}
    principal = parsed.get("principal")
    if principal and principal.get("key"):
        grant = {"principal_key": principal["key"], "principal_type": principal.get("type"),
                 "principal_email": principal.get("email"),
                 "principal_name": principal.get("name"),
                 "roles": parsed.get("roles") or "",
                 "permission_id": parsed.get("permission_id"),
                 "principal_id": principal.get("id")}
    return grant, link


def _live_scope(conn: sqlite3.Connection, client: Any, site_id: str,
                scope_key: str, details: dict, zone_lib: dict | None) -> dict:
    """Fresh permissions for one library/item scope via Graph (read-only)."""
    from scan.expansion import expand_item, expand_library_root, _path_lookup

    grants: list[dict] = []
    links: list[dict] = []
    drive_id = details.get("graph_drive_id") or (zone_lib or {}).get("graph_drive_id")
    if details.get("scope_type") == "library":
        parsed_list = expand_library_root(client, drive_id)
        for parsed in parsed_list:
            if parsed.get("inherited"):
                continue
            grant, link = _normalize_parsed(parsed)
            if link:
                links.append(link)
            if grant:
                grants.append(grant)
        return {"grants": grants, "links": links, "source": "live"}

    graph_item_id = details.get("graph_item_id")
    if not graph_item_id:
        root_path = details.get("root_path") or ""
        lib_root = (zone_lib or {}).get("root_path") or root_path
        graph_item_id = _path_lookup(client, drive_id, lib_root, details.get("root_path") or "")
        if not graph_item_id:
            return {"grants": grants, "links": links, "source": "live_error",
                    "error": f"无法解析 Graph id: {details.get('root_path')}"}
    parsed_list = expand_item(client, drive_id, str(graph_item_id))
    for parsed in parsed_list:
        if parsed.get("inherited"):
            continue
        grant, link = _normalize_parsed(parsed)
        if link:
            link["drive_id"] = drive_id
            link["graph_item_id"] = str(graph_item_id)
            links.append(link)
        if grant:
            grants.append(grant)
    return {"grants": grants, "links": links, "source": "live"}


def collect_zone_state(conn: sqlite3.Connection, zone: dict,
                       runs: list[str], *, client: Any = None,
                       mode: str = "baseline") -> tuple[list[dict], int, dict | None]:
    """Effective scopes of the zone with their grants/links.

    Returns (scopes, objects_in_zone, zone_lib). Each scope dict:
      {scope_id, scope_type, root_path, grants, links, source, live_note?}
    """
    scope_keys, root = effective_scopes(conn, zone["site_id"], zone["folder_path"])
    if root is None:
        return [], 0, None
    escaped_prefix = (zone["folder_path"].replace("\\", "\\\\")
                      .replace("%", "\\%").replace("_", "\\_"))
    objects_in_zone = conn.execute(
        "SELECT COUNT(*) FROM objects WHERE site_id = ? AND "
        "(path = ? OR path LIKE ? ESCAPE '\\')",
        (zone["site_id"], zone["folder_path"], escaped_prefix + "/%")).fetchone()[0]

    zone_lib = None
    if root and root.get("list_id"):
        lib_row = conn.execute(
            "SELECT object_key, path, graph_drive_id FROM objects "
            "WHERE object_key = ?", (f"list:{root['list_id']}",)).fetchone()
        if lib_row:
            zone_lib = {"root_path": lib_row["path"],
                        "graph_drive_id": lib_row["graph_drive_id"]}

    scopes = []
    for key in scope_keys:
        details = _scope_details(conn, zone["site_id"], key)
        data = _baseline_scope(conn, runs, key)
        live_note = None
        if mode == "live":
            if details.get("live_capable") and (details.get("graph_drive_id")
                                                or (zone_lib or {}).get("graph_drive_id")):
                try:
                    fresh = _live_scope(conn, client, zone["site_id"], key,
                                        details, zone_lib)
                    if fresh["source"] == "live":
                        data = fresh
                    else:
                        live_note = fresh.get("error", "live 获取失败，回退基线数据")
                except Exception as error:  # network/permission hiccup -> baseline
                    live_note = f"live 获取失败（{error}），回退基线数据"
            else:
                live_note = "站点级作用域无法实时读取（REST 403），使用基线数据"
        scopes.append({"scope_id": key, "scope_type": details.get("scope_type"),
                       "root_path": details.get("root_path"), **data,
                       **({"live_note": live_note} if live_note else {})})
    return scopes, objects_in_zone, zone_lib


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

class _AllowIndex:
    """Allowlist lookup index for one zone."""

    def __init__(self, conn: sqlite3.Connection, zone: dict, runs: list[str]):
        self.zone = zone
        self.entries: dict[str, dict] = {}
        self.users: set[str] = set()
        self.allowed_emails: set[str] = set()
        self.spgroup_keys: set[str] = set()
        self.m365_keys: set[str] = set()
        rows = conn.execute(
            "SELECT principal_key, principal_type, email, max_role FROM zone_allowlist "
            "WHERE zone_id = ?", (zone["zone_id"],)).fetchall()
        for r in rows:
            self.entries[r["principal_key"]] = dict(r)
            ptype, key = r["principal_type"], r["principal_key"]
            if ptype == "user":
                self.users.add(key)
                if r["email"]:
                    self.allowed_emails.add(r["email"].strip().lower())
            elif ptype == "spgroup":
                self.spgroup_keys.add(key)
            elif ptype == "m365group":
                self.m365_keys.add(key)
        # expand allowlisted groups -> member emails/keys
        self._expand_group_members(conn, zone["site_id"], runs)

    def _expand_group_members(self, conn: sqlite3.Connection, site_id: str,
                              runs: list[str]) -> None:
        run_ph = ",".join("?" for _ in runs)
        sp_ids = [k.split(":")[-1] for k in self.spgroup_keys]
        if sp_ids:
            ph = ",".join("?" for _ in sp_ids)
            for m in conn.execute(
                f"SELECT member_key, member_email FROM site_group_members "
                f"WHERE site_id = ? AND group_id IN ({ph}) "
                f"AND last_seen_run_id IN ({run_ph})",
                [site_id, *sp_ids, *runs]):
                if m["member_key"]:
                    self.users.add(m["member_key"])
                if m["member_email"]:
                    self.allowed_emails.add(m["member_email"].strip().lower())
        if self.m365_keys:
            ph = ",".join("?" for _ in self.m365_keys)
            for m in conn.execute(
                f"SELECT member_key, member_email FROM m365_group_members "
                f"WHERE group_key IN ({ph}) AND last_seen_run_id IN ({run_ph})",
                [*self.m365_keys, *runs]):
                if m["member_key"]:
                    self.users.add(m["member_key"])
                if m["member_email"]:
                    self.allowed_emails.add(m["member_email"].strip().lower())

    def ceiling_for(self, principal_key: str) -> str:
        entry = self.entries.get(principal_key)
        return (entry.get("max_role") if entry and entry.get("max_role")
                else self.zone["max_role"])

    def user_allowed(self, principal_key: str, email: str | None) -> bool:
        if principal_key in self.users:
            return True
        mail = str(email or "").strip().lower()
        return bool(mail) and mail in self.allowed_emails

    def principal_allowed(self, info: dict) -> bool:
        ptype = info.get("principal_type")
        key = info.get("principal_key")
        if ptype == "spgroup":
            return key in self.spgroup_keys
        if ptype == "m365group":
            return key in self.m365_keys
        if ptype == "user":
            return self.user_allowed(key, info.get("principal_email"))
        return False


def _link_recipient_emails(link: dict) -> list[dict]:
    out = []
    for r in link.get("recipients") or []:
        mail = str((r or {}).get("email") or "").strip().lower()
        if mail:
            out.append({"email": mail, "name": (r or {}).get("name")})
    return out


def evaluate(conn: sqlite3.Connection, zone: dict, scopes: list[dict],
             check_run_id: str, check_mode: str, checked_at: str) -> list[dict]:
    """Core rule engine: scopes (baseline or live) -> normalized findings."""
    runs = get_latest_full_runs(conn, zone["site_id"])
    allow = _AllowIndex(conn, zone, runs)
    findings: list[dict] = []

    def add(*, finding_type, severity, scope, principal=None, roles=None,
            link=None, detail=None):
        findings.append({
            "zone_id": zone["zone_id"], "site_id": zone["site_id"],
            "check_run_id": check_run_id, "check_mode": check_mode,
            "checked_at": checked_at,
            "finding_type": finding_type, "severity": severity,
            "scope_id": scope.get("scope_id"),
            "object_path": scope.get("root_path"),
            "principal_key": (principal or {}).get("principal_key"),
            "principal_name": (principal or {}).get("principal_name"),
            "principal_email": (principal or {}).get("principal_email"),
            "roles": roles,
            "link_id": (link or {}).get("link_id"),
            "link_type": (link or {}).get("link_type"),
            "link_scope": (link or {}).get("link_scope"),
            "detail_json": json.dumps(detail or {}, ensure_ascii=False),
        })

    for scope in scopes:
        # -- direct role assignments -------------------------------------
        for grant in scope.get("grants") or []:
            info = {k: grant.get(k) for k in
                    ("principal_key", "principal_type", "principal_email",
                     "principal_name")}
            if not info["principal_key"]:
                continue
            if info["principal_type"] == "other" or info["principal_key"].startswith("other:"):
                add(finding_type="unverifiable", severity="high", scope=scope,
                    principal=info, roles=grant.get("roles"),
                    detail={"reason": "无法解析授权身份（应用/未知主体）",
                            "permission_id": grant.get("permission_id")})
                continue
            if _is_system_name(info.get("principal_name")):
                continue  # SharePoint plumbing, never flagged
            if allow.principal_allowed(info):
                allowed = allow.ceiling_for(info["principal_key"])
                allowed_level = _role_level(allowed)
                excess = [t for t in str(grant.get("roles") or "").split(";")
                          if t and _role_level(t) > allowed_level]
                if excess:
                    add(finding_type="excess_role", severity="medium", scope=scope,
                        principal=info, roles=grant.get("roles"),
                        detail={"allowed_ceiling": allowed,
                                "excess_roles": excess,
                                "note": "名单内主体权限超过允许上限"})
                continue
            add(finding_type="extra_principal", severity=_top_severity(grant.get("roles")),
                scope=scope, principal=info, roles=grant.get("roles"),
                detail={"via": "direct_grant",
                        "permission_id": grant.get("permission_id"),
                        "principal_type": info["principal_type"],
                        "note": "名单外主体持有区域内权限"})

        # -- sharing links -----------------------------------------------
        for link in scope.get("links") or []:
            recipients = _link_recipient_emails(link)
            if link.get("link_scope") == "anonymous":
                add(finding_type="unverifiable", severity="critical", scope=scope,
                    link=link, roles=link.get("link_type"),
                    detail={"reason": "任何人链接：持有链接者均可访问，无法枚举访问者",
                            "owner": link.get("owner_email"),
                            "web_url": link.get("web_url")})
                continue
            if link.get("link_scope") == "organization":
                if zone["link_policy"] == "any":
                    add(finding_type="unverifiable", severity="high", scope=scope,
                        link=link, roles=link.get("link_type"),
                        detail={"reason": "全组织链接：组织内任意成员可访问（盲区）",
                                "owner": link.get("owner_email")})
                else:
                    add(finding_type="disallowed_link", severity="high", scope=scope,
                        link=link, roles=link.get("link_type"),
                        detail={"reason": f"链接政策为 '{zone['link_policy']}'，"
                                          f"不允许全组织链接",
                                "owner": link.get("owner_email")})
                continue
            # person-specific link (scope 'users')
            if zone["link_policy"] == "none":
                add(finding_type="disallowed_link", severity="high", scope=scope,
                    link=link, roles=link.get("link_type"),
                    detail={"reason": "链接政策为 'none'，区域内不允许任何共享链接",
                            "recipients": recipients,
                            "owner": link.get("owner_email")})
                continue
            offending = [r for r in recipients
                         if r["email"] not in allow.allowed_emails]
            if offending:
                add(finding_type="disallowed_link", severity="high", scope=scope,
                    link=link, roles=link.get("link_type"),
                    detail={"reason": "链接收件人不在区域白名单内",
                            "offending_recipients": offending,
                            "allowed_recipients": [r for r in recipients
                                                   if r not in offending],
                            "owner": link.get("owner_email")})
    return findings


# ---------------------------------------------------------------------------
# Persistence (full replace per zone, with status carry-over)
# ---------------------------------------------------------------------------

def _sig(f: dict) -> str:
    """Stable identity of a finding across checks (drives the history)."""
    raw = "|".join(str(x or "") for x in (
        f["zone_id"], f["finding_type"], f["scope_id"],
        f["principal_key"], f["link_id"]))
    import hashlib
    return hashlib.sha1(raw.encode()).hexdigest()


def _update_seen_history(conn: sqlite3.Connection, zone_id: int,
                         findings: list[dict], checked_at: str) -> dict:
    """Track first_seen / last_seen / times_seen across checks (v22.2).

    compliance_seen is the durable memory; compliance_findings stays a
    full-replace view of the latest check. Returns (new, resolved) counts.
    """
    import hashlib
    now_sigs = set()
    for f in findings:
        raw = "|".join(str(x or "") for x in (
            zone_id, f["finding_type"], f["scope_id"], f["principal_key"], f["link_id"]))
        sig = hashlib.sha1(raw.encode()).hexdigest()
        now_sigs.add(sig)
        existing = conn.execute(
            "SELECT 1 FROM compliance_seen WHERE sig = ?", (sig,)).fetchone()
        if existing:
            conn.execute(
                "UPDATE compliance_seen SET last_seen_at = ?, times_seen = times_seen + 1, "
                "severity = ? WHERE sig = ?",
                (checked_at, f["severity"], sig))
        else:
            conn.execute(
                "INSERT INTO compliance_seen(sig, zone_id, finding_type, severity, "
                "scope_id, principal_key, link_id, first_seen_at, last_seen_at, times_seen) "
                "VALUES (?,?,?,?,?,?,?,?,?,1)",
                (sig, zone_id, f["finding_type"], f["severity"], f["scope_id"],
                 f["principal_key"], f["link_id"], checked_at, checked_at))
            f["is_new"] = True
    resolved = 0
    for row in conn.execute(
        "SELECT sig FROM compliance_seen WHERE zone_id = ?", (zone_id,)).fetchall():
        if row["sig"] not in now_sigs:
            resolved += 1
            conn.execute("DELETE FROM compliance_seen WHERE sig = ?", (row["sig"],))
    return {"new": sum(1 for f in findings if f.get("is_new")), "resolved": resolved}


def _persist_findings(conn: sqlite3.Connection, findings: list[dict]) -> dict:
    if not findings:
        return {"inserted": 0, "carried_over": 0}
    zone_id = findings[0]["zone_id"]
    carried: dict[tuple, str] = {}
    for row in conn.execute(
        "SELECT finding_type, scope_id, principal_key, link_id, status "
        "FROM compliance_findings WHERE zone_id = ? AND status IN "
        "('acknowledged','dismissed')", (zone_id,)):
        sig = (row["finding_type"], row["scope_id"], row["principal_key"] or "",
               row["link_id"] or "")
        carried[sig] = row["status"]
    conn.execute("DELETE FROM compliance_findings WHERE zone_id = ?", (zone_id,))
    inserted = carried_count = 0
    for f in findings:
        sig = (f["finding_type"], f["scope_id"], f["principal_key"] or "",
               f["link_id"] or "")
        status = carried.get(sig, "open")
        if status != "open":
            carried_count += 1
        # first/last seen + times seen come from the durable history
        seen = conn.execute(
            "SELECT first_seen_at, last_seen_at, times_seen FROM compliance_seen "
            "WHERE zone_id = ? AND finding_type = ? AND IFNULL(scope_id,'') = ? "
            "AND IFNULL(principal_key,'') = ? AND IFNULL(link_id,'') = ?",
            (zone_id, f["finding_type"], f["scope_id"] or "",
             f["principal_key"] or "", f["link_id"] or "")).fetchone()
        first_seen = seen["first_seen_at"] if seen else f["checked_at"]
        last_seen = seen["last_seen_at"] if seen else f["checked_at"]
        times_seen = seen["times_seen"] if seen else 1
        conn.execute(
            "INSERT INTO compliance_findings(zone_id, site_id, check_run_id, "
            "check_mode, checked_at, finding_type, severity, scope_id, object_path, "
            "principal_key, principal_name, principal_email, roles, link_id, "
            "link_type, link_scope, detail_json, status, resolved_at, "
            "first_seen_at, last_seen_at, times_seen) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (f["zone_id"], f["site_id"], f["check_run_id"], f["check_mode"],
             f["checked_at"], f["finding_type"], f["severity"], f["scope_id"],
             f["object_path"], f["principal_key"], f["principal_name"],
             f["principal_email"], f["roles"], f["link_id"], f["link_type"],
             f["link_scope"], f["detail_json"], status, None,
             first_seen, last_seen, times_seen))
        inserted += 1
    return {"inserted": inserted, "carried_over": carried_count}


# ---------------------------------------------------------------------------
# Public check entry points
# ---------------------------------------------------------------------------

def check_zone(conn: sqlite3.Connection, zone_id: int, *,
               mode: str = "baseline", client: Any = None) -> dict:
    """Run one compliance check on a zone and persist the findings."""
    zone = get_zone(conn, zone_id)
    runs = get_latest_full_runs(conn, zone["site_id"])
    if not runs:
        raise ValueError(f"站点 {zone['site_id']} 尚无成功扫描，无法核查")
    checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    check_run_id = (f"baseline:{runs[0]}:{stamp}_{uuid.uuid4().hex[:6]}"
                    if mode == "baseline"
                    else "chk:" + stamp + "_" + uuid.uuid4().hex[:6])

    scopes, objects_in_zone, _ = collect_zone_state(
        conn, zone, runs, client=client, mode=mode)
    if not scopes:
        raise ValueError(f"区域路径在底账中不存在: {zone['folder_path']} "
                         f"（请确认路径，或重新扫描站点）")

    findings = evaluate(conn, zone, scopes, check_run_id, mode, checked_at)

    history = _update_seen_history(conn, zone_id, findings, checked_at)

    if mode == "live":
        # live checks leave their own run trace (scan_mode='zone') without
        # touching any baseline tables — provenance for the findings batch
        check_run_id = (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
                        + "_" + uuid.uuid4().hex[:6])
        for f in findings:
            f["check_run_id"] = check_run_id
            f["zone_id"] = zone_id
        site_row = conn.execute(
            "SELECT site_url, graph_site_id FROM scan_runs WHERE site_id = ? "
            "AND scan_mode = 'scope_full' ORDER BY started_at DESC, rowid DESC "
            "LIMIT 1", (zone["site_id"],)).fetchone()
        stats = {"zone": {"zone_id": zone_id, "name": zone["name"],
                          "folder_path": zone["folder_path"]},
                 "scopes_checked": len(scopes),
                 "objects_in_zone": objects_in_zone,
                 "findings": len(findings)}
        conn.execute(
            "INSERT INTO scan_runs(run_id, scan_mode, site_id, site_url, "
            "graph_site_id, status, started_at, completed_at, stats_json, "
            "errors_json) VALUES (?, 'zone', ?, ?, ?, 'success', ?, ?, ?, '[]')",
            (check_run_id, zone["site_id"],
             site_row["site_url"] if site_row else "",
             site_row["graph_site_id"] if site_row else None,
             checked_at, checked_at,
             json.dumps(stats, ensure_ascii=False)))

    persist = _persist_findings(conn, findings)
    counts = {}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    conn.execute(
        "INSERT INTO compliance_check_runs(check_run_id, zone_id, site_id, "
        "check_mode, checked_at, findings_count, critical, high, medium, "
        "new_findings, resolved_findings) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (check_run_id, zone_id, zone["site_id"], mode, checked_at,
         len(findings), counts.get("critical", 0), counts.get("high", 0),
         counts.get("medium", 0), history["new"], history["resolved"]))
    conn.commit()

    counts: dict[str, int] = {}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    types: dict[str, int] = {}
    for f in findings:
        types[f["finding_type"]] = types.get(f["finding_type"], 0) + 1
    persisted = list_findings(conn, zone_id=zone_id, status=None, limit=1000)
    return {
        "zone_id": zone_id, "zone_name": zone["name"],
        "check_run_id": check_run_id, "check_mode": mode,
        "checked_at": checked_at,
        "scopes_checked": len(scopes),
        "objects_in_zone": objects_in_zone,
        "live_notes": [s.get("live_note") for s in scopes if s.get("live_note")],
        "findings_count": len(findings),
        "by_severity": counts,
        "by_type": types,
        "persisted": persist,
        "findings": sorted(persisted,
                           key=lambda f: SEVERITY_ORDER.get(f["severity"], 9)),
    }


def check_all_zones(conn: sqlite3.Connection, *, site_id: str | None = None,
                    mode: str = "baseline", client: Any = None) -> list[dict]:
    """Check every enabled zone (optionally of one site); errors are per-zone."""
    where = "WHERE site_id = ? AND enabled = 1" if site_id else "WHERE enabled = 1"
    params = [site_id] if site_id else []
    results = []
    for row in conn.execute(f"SELECT zone_id FROM protected_zones {where}", params):
        try:
            results.append(check_zone(conn, row["zone_id"], mode=mode, client=client))
        except ValueError as error:
            results.append({"zone_id": row["zone_id"], "error": str(error)})
    return results


# ---------------------------------------------------------------------------
# Queries: findings / summary / report / status updates
# ---------------------------------------------------------------------------

def list_findings(conn: sqlite3.Connection, *, site_id: str | None = None,
                  zone_id: int | None = None, status: str | None = "open",
                  limit: int = 500) -> list[dict]:
    clauses, params = [], []
    if site_id:
        clauses.append("f.site_id = ?"); params.append(site_id)
    if zone_id:
        clauses.append("f.zone_id = ?"); params.append(zone_id)
    if status:
        clauses.append("f.status = ?"); params.append(status)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    params.append(limit)
    rows = conn.execute(
        "SELECT f.*, z.name AS zone_name FROM compliance_findings f "
        "LEFT JOIN protected_zones z ON z.zone_id = f.zone_id "
        f"{where} ORDER BY CASE f.severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1 "
        "WHEN 'medium' THEN 2 ELSE 3 END, f.checked_at DESC, f.finding_id DESC "
        "LIMIT ?", params)
    out = []
    for r in rows:
        item = dict(r)
        try:
            item["detail"] = json.loads(item.pop("detail_json") or "{}")
        except json.JSONDecodeError:
            item["detail"] = {}
        out.append(item)
    return out


def update_finding_status(conn: sqlite3.Connection, finding_ids: list[int],
                          status: str) -> int:
    if status not in VALID_STATUSES:
        raise ValueError(f"status 必须是 {'/'.join(VALID_STATUSES)}")
    ids = [int(i) for i in finding_ids if str(i).strip().isdigit()]
    if not ids:
        raise ValueError("finding_ids 为空")
    ph = ",".join("?" for _ in ids)
    resolved = (datetime.now(timezone.utc).isoformat(timespec="seconds")
                if status in ("resolved",) else None)
    cursor = conn.execute(
        f"UPDATE compliance_findings SET status = ?, resolved_at = ? "
        f"WHERE finding_id IN ({ph})", [status, resolved, *ids])
    conn.commit()
    return cursor.rowcount


def compliance_summary(conn: sqlite3.Connection,
                       site_id: str | None = None) -> dict:
    where = "WHERE status = 'open'"
    params: list = []
    if site_id:
        where += " AND site_id = ?"
        params.append(site_id)
    zone_where = ("WHERE site_id = ? AND enabled = 1" if site_id
                  else "WHERE enabled = 1")
    zone_params = [site_id] if site_id else []
    by_severity = {"critical": 0, "high": 0, "medium": 0, "info": 0}
    by_type: dict[str, int] = {}
    total = 0
    for row in conn.execute(
        f"SELECT severity, finding_type FROM compliance_findings {where}", params):
        total += 1
        by_severity[row["severity"]] = by_severity.get(row["severity"], 0) + 1
        by_type[row["finding_type"]] = by_type.get(row["finding_type"], 0) + 1
    last = conn.execute(
        "SELECT MAX(checked_at) AS t FROM compliance_findings"
        + (" WHERE site_id = ?" if site_id else ""),
        [site_id] if site_id else []).fetchone()
    return {
        "zones_enabled": conn.execute(
            f"SELECT COUNT(*) FROM protected_zones {zone_where}", zone_params
        ).fetchone()[0],
        "open_findings": total,
        "by_severity": by_severity,
        "by_type": by_type,
        "last_checked_at": last["t"] if last else None,
    }


def compliance_report(conn: sqlite3.Connection,
                      site_id: str | None = None) -> dict:
    """Full JSON compliance report (export source)."""
    from compliance.zones import list_zones
    summary = compliance_summary(conn, site_id)
    zones = list_zones(conn, site_id=site_id)
    trend = [dict(r) for r in conn.execute(
        "SELECT c.checked_at, c.check_mode, c.findings_count, c.critical, c.high, "
        "c.medium, c.new_findings, c.resolved_findings, z.name AS zone_name "
        "FROM compliance_check_runs c LEFT JOIN protected_zones z "
        "ON z.zone_id = c.zone_id "
        + ("WHERE c.site_id = ? " if site_id else "")
        + "ORDER BY c.checked_at DESC LIMIT 60",
        [site_id] if site_id else [])]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "site_id": site_id,
        "summary": summary,
        "zones": zones,
        "trend": trend,
        "findings": list_findings(conn, site_id=site_id, status=None, limit=1000),
    }
