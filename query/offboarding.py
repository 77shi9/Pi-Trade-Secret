"""M2 — email -> complete grant inventory (offboarding report source).

Reads ONLY the SQLite baseline produced by `cli.py scan` — no API calls.

Sections:
  direct_grants            role assignments granted to the user personally
  site_group_memberships   SharePoint site groups containing the user
  sharing_links            links where the user is a recipient or the owner
  m365_group_memberships   Microsoft 365 groups containing the user (if any)
  via_group_access         access derived through group memberships (context)

Remediation hints preview the M3 actions; system-managed groups
(Limited Access / SharingLinks.*) are flagged and never suggested for removal.
"""

from __future__ import annotations

import json
import sqlite3


def _is_system_group(group_name: str) -> bool:
    name = str(group_name or "")
    return name.startswith("Limited Access") or name.startswith("SharingLinks.")


def query_grants(conn: sqlite3.Connection, email: str,
                 site_id: str | None = None) -> dict:
    """Full grant inventory for one email (optionally within one site)."""
    email = str(email or "").strip().lower()
    principal_key = f"user:{email}"
    from store.schema import get_latest_full_runs
    runs = get_latest_full_runs(conn, site_id)
    if not runs:
        runs = ["__no_data__"]
    run_placeholders = ",".join("?" for _ in runs)
    run_params: list = list(runs)
    site_params: list = [site_id] if site_id else []

    direct = [
        dict(row) for row in conn.execute(
            "SELECT ps.scope_id, ps.scope_type, ps.root_path, ra.roles, "
            "ra.permission_id, ra.principal_id, p.principal_type, "
            "p.email AS principal_email, p.display_name, p.login_name "
            "FROM role_assignments ra "
            "JOIN permission_scopes ps ON ps.scope_id = ra.scope_id "
            "LEFT JOIN principals p ON p.principal_key = ra.principal_key "
            "WHERE ra.principal_key = ? AND ra.last_seen_run_id IN ("
            + run_placeholders + ")"
            + (" AND ps.site_id = ?" if site_id else "") +
            " ORDER BY ps.root_path",
            [principal_key] + run_params + site_params,
        )
    ]

    memberships = [
        dict(row) for row in conn.execute(
            "SELECT m.site_id, sg.group_id, sg.group_name, sg.is_default_group, m.member_login "
            "FROM site_group_members m "
            "JOIN site_groups sg ON sg.site_id = m.site_id AND sg.group_id = m.group_id "
            "WHERE (m.member_key = ? OR m.member_email = ?) "
            "AND m.last_seen_run_id IN (" + run_placeholders + ") "
            + ("AND m.site_id = ? " if site_id else "") +
            "ORDER BY sg.group_id",
            [principal_key, email] + run_params + ([site_id] if site_id else []),
        )
    ]
    for row in memberships:
        row["is_system"] = _is_system_group(row["group_name"])

    link_rows = conn.execute(
        "SELECT ps.scope_type, ps.root_path, sl.link_id, sl.link_type, sl.link_scope, "
        "sl.web_url, sl.recipients_json, sl.recipient_count, sl.owner_email "
        "FROM sharing_links sl "
        "JOIN permission_scopes ps ON ps.scope_id = sl.scope_id "
        "WHERE (sl.owner_email = ? OR sl.recipients_json LIKE ?) "
        "AND sl.last_seen_run_id IN (" + run_placeholders + ") "
        + ("AND ps.site_id = ? " if site_id else "") +
        "ORDER BY ps.root_path",
        [email, f"%{email}%"] + run_params + ([site_id] if site_id else []),
    ).fetchall()
    links = []
    for row in link_rows:
        recipients = json.loads(row["recipients_json"] or "[]")
        is_recipient = any(
            isinstance(r, dict) and isinstance(r.get("user"), dict)
            and str(r["user"].get("email", "")).strip().lower() == email
            for r in recipients
        )
        is_owner = str(row["owner_email"] or "").strip().lower() == email
        if not (is_recipient or is_owner):
            continue  # LIKE matched a substring only; verify precisely
        links.append({
            "scope_type": row["scope_type"],
            "root_path": row["root_path"],
            "link_id": row["link_id"],
            "link_type": row["link_type"],
            "link_scope": row["link_scope"],
            "web_url": row["web_url"],
            "recipient_count": int(row["recipient_count"] or 0),
            "owner_email": row["owner_email"],
            "is_recipient": is_recipient,
            "is_owner": is_owner,
            "multi_recipient": int(row["recipient_count"] or 0) > 1,
        })

    m365_memberships = [
        dict(row) for row in conn.execute(
            "SELECT group_key, group_name, group_mail "
            "FROM m365_group_members "
            "WHERE (member_key = ? OR member_email = ?) "
            "AND last_seen_run_id IN (" + run_placeholders + ") "
            "ORDER BY group_name",
            [principal_key, email] + run_params,
        )
    ]

    via_group = [
        dict(row) for row in conn.execute(
            "SELECT DISTINCT sg.group_id, sg.group_name, ps.scope_type, ps.root_path, "
            "ps.inheriting_count, ra.roles "
            "FROM site_group_members m "
            "JOIN site_groups sg ON sg.site_id = m.site_id AND sg.group_id = m.group_id "
            "JOIN role_assignments ra ON ra.principal_key = 'spgroup:' || m.site_id || ':' || m.group_id "
            "JOIN permission_scopes ps ON ps.scope_id = ra.scope_id "
            "WHERE (m.member_key = ? OR m.member_email = ?) "
            "AND m.last_seen_run_id IN (" + run_placeholders + ") "
            "AND ra.last_seen_run_id IN (" + run_placeholders + ") " +
            ("AND m.site_id = ? " if site_id else "") +
            "ORDER BY ps.root_path",
            [principal_key, email] + run_params + run_params
            + ([site_id] if site_id else []),
        )
    ]

    return {
        "email": email,
        "principal_key": principal_key,
        "direct_grants": direct,
        "site_group_memberships": memberships,
        "sharing_links": links,
        "m365_group_memberships": m365_memberships,
        "via_group_access": via_group,
    }


def list_site_members(conn: sqlite3.Connection,
                      site_id: str | None = None) -> dict:
    """Directory of every human member seen on the site, with their
    relationship summary: groups, direct grants, sharing links.

    Pure interface over the latest scan — used by /api/members and the
    frontend member directory. Group rows for system groups are flagged,
    never merged away (they explain access but are not editable).
    """
    from store.schema import get_latest_full_runs
    runs = get_latest_full_runs(conn, site_id)
    if not runs:
        if site_id:
            # unknown site / never scanned: empty directory is correct
            return {"members": [], "total": 0}
        raise ValueError("尚无扫描数据（先运行 cli.py scan）")
    run_placeholders = ",".join("?" for _ in runs)
    run_params: list = list(runs)
    site_params: list = [site_id] if site_id else []

    members: dict[str, dict] = {}

    def entry(key: str, email: str | None, name: str | None,
              mtype: str) -> dict:
        return members.setdefault(key, {
            "key": key, "email": email, "name": name, "type": mtype,
            "groups": [], "system_groups": 0,
            "direct_grants": [], "links": [], "links_owned": 0,
        })

    # group memberships
    for row in conn.execute(
        "SELECT m.member_key, m.member_email, m.member_name, m.member_type, "
        "m.group_id, g.group_name, g.last_seen_run_id AS gls "
        "FROM site_group_members m "
        "JOIN site_groups g ON g.site_id = m.site_id AND g.group_id = m.group_id "
        "WHERE m.last_seen_run_id IN (" + run_placeholders + ") "
        "AND g.last_seen_run_id IN (" + run_placeholders + ") "
        + ("AND m.site_id = ? " if site_id else ""),
        run_params + run_params + site_params,
    ).fetchall():
        e = entry(row["member_key"], row["member_email"],
                  row["member_name"], row["member_type"] or "user")
        gname = row["group_name"] or ""
        e["groups"].append({"group_id": row["group_id"], "group_name": gname})
        if gname.startswith(("Limited Access", "SharingLinks.")):
            e["system_groups"] += 1

    # direct grants (user principals only)
    for row in conn.execute(
        "SELECT ra.principal_key, p.email, p.display_name, "
        "ps.root_path, ps.scope_type, ra.roles "
        "FROM role_assignments ra "
        "JOIN permission_scopes ps ON ps.scope_id = ra.scope_id "
        "LEFT JOIN principals p ON p.principal_key = ra.principal_key "
        "WHERE ra.last_seen_run_id IN (" + run_placeholders + ") "
        "AND ra.principal_key LIKE 'user:%' "
        + ("AND ps.site_id = ? " if site_id else ""),
        run_params + site_params,
    ).fetchall():
        e = entry(row["principal_key"], row["email"],
                  row["display_name"], "user")
        e["direct_grants"].append({"path": row["root_path"],
                                   "roles": row["roles"],
                                   "scope_type": row["scope_type"]})

    # sharing links: recipients + owners
    for row in conn.execute(
        "SELECT sl.link_id, sl.link_type, sl.link_scope, sl.recipients_json, "
        "sl.owner_email, ps.root_path "
        "FROM sharing_links sl "
        "JOIN permission_scopes ps ON ps.scope_id = sl.scope_id "
        "WHERE sl.last_seen_run_id IN (" + run_placeholders + ") "
        + ("AND ps.site_id = ? " if site_id else ""),
        run_params + site_params,
    ).fetchall():
        for recipient in json.loads(row["recipients_json"] or "[]"):
            user = recipient.get("user") if isinstance(recipient, dict) else None
            if not isinstance(user, dict):
                continue
            email = (user.get("email") or "").strip().lower()
            if not email:
                continue
            e = entry(f"user:{email}", email,
                      user.get("displayName"), "user")
            e["links"].append({"path": row["root_path"],
                               "link_type": row["link_type"],
                               "link_scope": row["link_scope"]})
        if row["owner_email"]:
            e = entry(f"user:{row['owner_email'].strip().lower()}",
                      row["owner_email"].strip().lower(), None, "user")
            e["links_owned"] += 1

    # summary counts + sort
    result = sorted(members.values(),
                    key=lambda m: (m["email"] or m["key"]))
    for m in result:
        m["group_count"] = len(m["groups"])
        m["direct_grant_count"] = len(m["direct_grants"])
        m["link_count"] = len(m["links"])
    return {"members": result, "total": len(result)}


def remediation_hints(report: dict) -> list[dict]:
    """Preview of the M3 plan: what a cleanup would do for this user."""
    actions: list[dict] = []
    for grant in report["direct_grants"]:
        actions.append({
            "action": "delete_role_assignment",
            "scope_path": grant["root_path"],
            "scope_type": grant["scope_type"],
            "roles": grant["roles"],
        })
    for member in report["site_group_memberships"]:
        if member["is_system"]:
            actions.append({
                "action": "skip_system_group",
                "group": member["group_name"],
                "note": "系统管理组，不可手动移除",
            })
        else:
            actions.append({
                "action": "remove_site_group_member",
                "group": member["group_name"],
                "group_id": member["group_id"],
            })
    for link in report["sharing_links"]:
        if link["is_recipient"]:
            if link["multi_recipient"]:
                actions.append({
                    "action": "update_sharing_link_recipients",
                    "link": link["web_url"],
                    "scope_path": link["root_path"],
                    "note": "多人链接：仅移除该用户，保留链接",
                })
            else:
                actions.append({
                    "action": "revoke_sharing_link",
                    "link": link["web_url"],
                    "scope_path": link["root_path"],
                    "note": "唯一收件人：整条撤销",
                })
        if link["is_owner"]:
            actions.append({
                "action": "review_link_owner",
                "link": link["web_url"],
                "note": "该用户是链接创建者（人工决策）",
            })
    for member in report["m365_group_memberships"]:
        actions.append({
            "action": "skip_m365_group_manual",
            "group": member["group_name"] or member["group_key"],
            "note": "M365/Entra 组：输出建议，人工执行（已确认边界）",
        })
    return actions


def via_group_summary(report: dict) -> list[dict]:
    """Compact via-group view: (group, role) -> scope count."""
    summary: dict[tuple, dict] = {}
    for row in report["via_group_access"]:
        key = (row["group_name"], row["roles"])
        entry = summary.setdefault(key, {
            "group": row["group_name"], "roles": row["roles"],
            "scope_count": 0, "inheriting_objects": 0,
        })
        entry["scope_count"] += 1
        entry["inheriting_objects"] += int(row["inheriting_count"] or 0)
    return sorted(summary.values(), key=lambda r: -r["scope_count"])

def principal_grants(conn: sqlite3.Connection, principal_key: str,
                     site_id: str | None = None) -> dict:
    """v21.1 — unified permission inventory for ANY principal (user / group).

    Powers the console's "pick member or group -> see every permission ->
    tick and clean up" flow. Returns:
      principal          {principal_key, principal_type, email, display_name}
      grants             role assignments with scope context + automatability:
                         auto 'graph' | 'rest' | 'manual', covered_objects
                         (scope itself + inheriting descendants)
      group_memberships  users only (group_id/group_name/member_login)
      links              users only (recipient or owner, with link metadata)
      group_member_count groups only (blast radius of removing the grant)
    """
    from store.schema import get_latest_full_runs

    from store.schema import spgroup_key

    principal_key = str(principal_key or "").strip()
    if principal_key.startswith("user:"):
        principal_key = "user:" + principal_key[5:].strip().lower()
    elif principal_key.startswith("spgroup:") and site_id \
            and principal_key.count(":") == 1:
        # legacy short form 'spgroup:{id}' -> site-qualified (schema v6)
        principal_key = spgroup_key(site_id, principal_key.split(":")[1])
    ptype = ("user" if principal_key.startswith("user:")
             else "spgroup" if principal_key.startswith("spgroup:")
             else "m365group" if principal_key.startswith("m365group:") else "other")
    prow = conn.execute(
        "SELECT principal_key, principal_type, email, display_name "
        "FROM principals WHERE principal_key = ?", (principal_key,)).fetchone()
    info = dict(prow) if prow else {
        "principal_key": principal_key, "principal_type": ptype,
        "email": None, "display_name": None}

    runs = get_latest_full_runs(conn, site_id)
    if not runs:
        raise ValueError("尚无扫描数据（先运行 cli.py scan）")
    run_ph = ",".join("?" for _ in runs)
    params: list = [principal_key, *runs] + ([site_id] if site_id else [])

    grants = []
    first_site = site_id
    for row in conn.execute(
        "SELECT ra.scope_id, ps.scope_type, ps.root_path, ps.inheriting_count, "
        "ps.site_id, ps.graph_drive_id, ps.graph_item_id, "
        "ra.roles, ra.permission_id, ra.principal_id, "
        "o.list_id, o.item_id "
        "FROM role_assignments ra "
        "JOIN permission_scopes ps ON ps.scope_id = ra.scope_id "
        "LEFT JOIN objects o ON o.object_key = ra.scope_id "
        f"WHERE ra.principal_key = ? AND ra.last_seen_run_id IN ({run_ph}) "
        + ("AND ps.site_id = ?" if site_id else "") +
        " ORDER BY ps.root_path",
        params):
        g = dict(row)
        drive, item = g.pop("graph_drive_id"), g.pop("graph_item_id")
        if drive and g["permission_id"] and (item or g["scope_type"] == "library"):
            method = "graph"
        elif g["scope_type"] == "site" or g["principal_id"]:
            method = "rest"
        else:
            method = "manual"
        g["auto"] = method
        g["covered_objects"] = (g["inheriting_count"] or 0) + 1
        grants.append(g)
        if first_site is None:
            first_site = g["site_id"]

    member_count = None
    if ptype == "spgroup":
        parts = principal_key.split(":")          # spgroup:{siteId}:{groupId}
        group_site = parts[1] if len(parts) == 3 else site_id
        try:
            gid = int(parts[-1])
            if group_site:
                member_count = conn.execute(
                    "SELECT COUNT(*) FROM site_group_members "
                    f"WHERE site_id = ? AND group_id = ? AND last_seen_run_id IN ({run_ph})",
                    [group_site, gid, *runs]).fetchone()[0]
        except (ValueError, IndexError):
            member_count = None

    memberships: list[dict] = []
    links: list[dict] = []
    email = str((info.get("email") or "")
                or (principal_key[5:] if ptype == "user" else "")).strip().lower()
    if ptype == "user" and email:
        memberships = [dict(r) for r in conn.execute(
            "SELECT m.group_id, g.group_name, m.member_login "
            "FROM site_group_members m "
            "JOIN site_groups g ON g.site_id = m.site_id AND g.group_id = m.group_id "
            f"WHERE (m.member_key = ? OR m.member_email = ?) "
            f"AND m.last_seen_run_id IN ({run_ph}) "
            + ("AND m.site_id = ?" if site_id else "") +
            " ORDER BY g.group_name",
            [principal_key, email, *runs] + ([site_id] if site_id else []))]
        for row in conn.execute(
            "SELECT sl.link_id, sl.link_type, sl.link_scope, sl.web_url, "
            "sl.recipients_json, sl.recipient_count, sl.owner_email, "
            "ps.root_path, ps.scope_type "
            "FROM sharing_links sl "
            "JOIN permission_scopes ps ON ps.scope_id = sl.scope_id "
            f"WHERE (sl.owner_email = ? OR sl.recipients_json LIKE ?) "
            f"AND sl.last_seen_run_id IN ({run_ph}) "
            + ("AND ps.site_id = ?" if site_id else "") +
            " ORDER BY ps.root_path",
            [email, f"%{email}%", *runs] + ([site_id] if site_id else [])):
            recipients = json.loads(row["recipients_json"] or "[]")
            is_recipient = any(
                isinstance(r, dict) and isinstance(r.get("user"), dict)
                and str(r["user"].get("email", "")).strip().lower() == email
                for r in recipients)
            is_owner = str(row["owner_email"] or "").strip().lower() == email
            if not (is_recipient or is_owner):
                continue  # LIKE substring match only — verify precisely
            links.append({
                "link_id": row["link_id"], "link_type": row["link_type"],
                "link_scope": row["link_scope"], "web_url": row["web_url"],
                "recipient_count": int(row["recipient_count"] or 0),
                "owner_email": row["owner_email"],
                "root_path": row["root_path"], "scope_type": row["scope_type"],
                "is_recipient": is_recipient, "is_owner": is_owner,
            })

    return {
        "principal": info,
        "grants": grants,
        "group_memberships": memberships,
        "links": links,
        "group_member_count": member_count,
    }
