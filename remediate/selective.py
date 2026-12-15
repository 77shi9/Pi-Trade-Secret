"""v21.1 — selective cleanup: tick individual permissions -> executable plan.

Console flow (user-specified): pick a member or group -> see every permission
they hold -> tick the ones to remove -> generate a plan -> preview -> confirm.

Selection entry kinds (all map onto proven M3 apply operations):
  grant        delete one role assignment of the principal on one scope
               (graph / rest / manual decided by available ids, same rule as
               compliance/remediate and remediate/plan)
  group_member remove the user from one site group (REST removebyloginname)
  link         remove the user from a sharing link (PATCH recipients) or
               revoke the link when they are the last recipient / the link is
               anonymous / organization (whole-link blast radius is surfaced)

Every operation carries an `impact` block so the UI can show the blast radius
BEFORE anything is written. Execution reuses remediate/apply.execute_plan:
dry-run by default, confirm required, full audit.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from remediate.plan import scope_ui_links
from store.schema import get_latest_full_runs

LINK_ROLE = {"view": "read", "edit": "write"}


def _grant_row(conn: sqlite3.Connection, runs: list[str], scope_id: str,
               principal_key: str) -> dict | None:
    run_ph = ",".join("?" for _ in runs)
    return conn.execute(
        "SELECT ra.roles, ra.permission_id, ra.principal_id, "
        "ps.scope_type, ps.root_path, ps.site_id, ps.inheriting_count, "
        "ps.graph_drive_id, ps.graph_item_id, "
        "o.list_id, o.item_id "
        "FROM role_assignments ra "
        "JOIN permission_scopes ps ON ps.scope_id = ra.scope_id "
        "LEFT JOIN objects o ON o.object_key = ra.scope_id "
        f"WHERE ra.scope_id = ? AND ra.principal_key = ? "
        f"AND ra.last_seen_run_id IN ({run_ph}) LIMIT 1",
        [scope_id, principal_key, *runs]).fetchone()


def _group_row(conn: sqlite3.Connection, runs: list[str], site_id: str | None,
               group_id: int) -> dict | None:
    run_ph = ",".join("?" for _ in runs)
    row = conn.execute(
        "SELECT g.group_id, g.group_name, g.site_id, "
        "(SELECT COUNT(*) FROM site_group_members m WHERE m.site_id = g.site_id "
        " AND m.group_id = g.group_id "
        f" AND m.last_seen_run_id IN ({run_ph})) AS member_count "
        "FROM site_groups g WHERE g.group_id = ? "
        + ("AND g.site_id = ? " if site_id else "")
        + f"AND g.last_seen_run_id IN ({run_ph}) LIMIT 1",
        [*runs, group_id] + ([site_id] if site_id else []) + list(runs)).fetchone()
    return dict(row) if row else None


def _member_login(conn: sqlite3.Connection, runs: list[str], site_id: str,
                  group_id: int, principal_key: str) -> str | None:
    run_ph = ",".join("?" for _ in runs)
    email = principal_key[5:].strip().lower()
    row = conn.execute(
        "SELECT member_login FROM site_group_members "
        f"WHERE site_id = ? AND group_id = ? "
        f"AND (member_key = ? OR member_email = ?) "
        f"AND last_seen_run_id IN ({run_ph}) LIMIT 1",
        [site_id, group_id, principal_key, email, *runs]).fetchone()
    return row["member_login"] if row else None


def _link_row(conn: sqlite3.Connection, link_id: str) -> dict | None:
    row = conn.execute(
        "SELECT link_id, link_type, link_scope, web_url, recipients_json, "
        "recipient_count, drive_id, graph_item_id, scope_id "
        "FROM sharing_links WHERE link_id = ? LIMIT 1", (link_id,)).fetchone()
    if row is None:
        return None
    link = dict(row)
    link["recipients"] = json.loads(link.pop("recipients_json") or "[]")
    return link


def _link_emails(link: dict) -> list[str]:
    out = []
    for r in link.get("recipients") or []:
        if isinstance(r, dict) and isinstance(r.get("user"), dict):
            mail = str(r["user"].get("email") or "").strip().lower()
            if mail:
                out.append(mail)
    return out


def _removal_op(conn: sqlite3.Connection, runs: list[str], principal_key: str,
                principal_email: str | None, scope_id: str) -> dict:
    """One role assignment -> delete op (graph/rest) or manual review."""
    grant = _grant_row(conn, runs, scope_id, principal_key)
    if grant is None:
        return {"op": "review_grant", "method": "manual", "scope_id": scope_id,
                "principal_key": principal_key,
                "principal_email": principal_email,
                "note": "基线中未找到该授权行（可能已被清理），请人工核实"}
    drive, item, permission_id = (grant["graph_drive_id"],
                                  grant["graph_item_id"],
                                  grant["permission_id"])
    if drive and permission_id and (item or grant["scope_type"] == "library"):
        method = "graph"
    elif grant["scope_type"] == "site" or grant["principal_id"]:
        method = "rest"
    else:
        method = "manual"
    impact = {"covered_objects": (grant["inheriting_count"] or 0) + 1,
              "roles": grant["roles"]}
    if principal_key.startswith(("spgroup:", "m365group:")):
        impact["note"] = "组授权：移除影响该组全部成员的此作用域访问"
    base = {
        "op": "delete_role_assignment" if method != "manual" else "review_grant",
        "method": method,
        "principal_key": principal_key,
        "principal_email": principal_email,
        "principal_id": grant["principal_id"],
        "roles": grant["roles"],
        "scope_id": scope_id,
        "scope_type": grant["scope_type"],
        "path": grant["root_path"],
        "site_id": grant["site_id"],
        "list_id": grant["list_id"], "item_id": grant["item_id"],
        "graph_drive_id": drive, "graph_item_id": item,
        "graph_permission_id": permission_id,
        "impact": impact,
        "ui_links": scope_ui_links(conn, scope_id, principal_email),
    }
    if method == "manual":
        base["note"] = "无自动删除路径，请在权限页手动移除"
    return base


def _group_member_op(conn: sqlite3.Connection, runs: list[str],
                     site_id: str | None, principal_key: str,
                     group_id: int) -> dict:
    group = _group_row(conn, runs, site_id, group_id)
    if group is None:
        return {"op": "review_group_member", "method": "manual",
                "group_id": group_id, "principal_key": principal_key,
                "note": "基线中未找到该组（可能已变更），请人工核实"}
    if not principal_key.startswith("user:"):
        return {"op": "review_group_member", "method": "manual",
                "group_id": group_id, "principal_key": principal_key,
                "note": "仅支持将用户移出站点组；组授权请用授权类勾选项"}
    login = _member_login(conn, runs, group["site_id"], group_id, principal_key)
    return {
        "op": "remove_site_group_member", "method": "rest",
        "group": group["group_name"], "group_id": group["group_id"],
        "member_login": login,
        "member_email": principal_key[5:].strip().lower(),
        "principal_key": principal_key,
        "impact": {"group_members": group["member_count"],
                   "note": "将用户移出站点组（影响其在组内全部访问）"},
        "ui_links": {"group_page": ""},
        "note": None,
    }


def _link_op(conn: sqlite3.Connection, principal_key: str, link_id: str) -> dict:
    link = _link_row(conn, link_id)
    if link is None:
        return {"op": "review_link", "method": "manual", "link_id": link_id,
                "note": "基线中未找到该链接（可能已被删除），请人工核实"}
    if not principal_key.startswith("user:"):
        return {"op": "review_link", "method": "manual", "link_id": link_id,
                "note": "链接收件人清理仅支持用户主体"}
    email = principal_key[5:].strip().lower()
    recipient_emails = _link_emails(link)
    if link["link_scope"] in ("anonymous", "organization") or link["link_scope"] is None:
        return {"op": "revoke_sharing_link", "method": "graph",
                "link_id": link["link_id"],
                "graph_drive_id": link["drive_id"],
                "graph_item_id": link["graph_item_id"],
                "roles": [LINK_ROLE.get(link["link_type"] or "view", "read")],
                "impact": {"note": f"{link['link_scope'] or '匿名'}链接：撤销影响所有"
                                   f"持有链接者，链接 URL 失效"},
                "note": "撤销整条链接（盲区链接无法只移除单人）"}
    remaining = [{"email": m} for m in recipient_emails if m != email]
    offending = email in recipient_emails
    if not offending:
        return {"op": "review_link", "method": "manual", "link_id": link_id,
                "note": "该用户不是此链接的收件人（可能仅是创建者）；"
                        "如需删除请用整链接撤销，人工核实"}
    if remaining and link["drive_id"] and link["graph_item_id"] \
            and len(recipient_emails) > 1:
        return {"op": "update_sharing_link_recipients", "method": "graph",
                "link_id": link["link_id"],
                "graph_drive_id": link["drive_id"],
                "graph_item_id": link["graph_item_id"],
                "roles": [LINK_ROLE.get(link["link_type"] or "view", "read")],
                "remaining_recipients": remaining,
                "impact": {"note": f"仅从链接收件人中移除 {email}"
                                   f"（保留其余 {len(remaining)} 人）"},
                "note": None}
    if link["drive_id"] and link["graph_item_id"]:
        return {"op": "revoke_sharing_link", "method": "graph",
                "link_id": link["link_id"],
                "graph_drive_id": link["drive_id"],
                "graph_item_id": link["graph_item_id"],
                "roles": [LINK_ROLE.get(link["link_type"] or "view", "read")],
                "impact": {"note": "该用户是最后一位收件人（或链接无其他收件人），"
                                   "整条撤销，链接 URL 失效"},
                "note": None}
    return {"op": "review_link", "method": "manual", "link_id": link_id,
            "note": "链接缺少 Graph 标识，请人工处理"}


def build_selective_plan(conn: sqlite3.Connection, principal_key: str,
                         selection: list[dict],
                         *, operation_id: str | None = None) -> dict:
    """Ticked permissions -> plan dict compatible with apply.execute_plan."""
    principal_key = str(principal_key or "").strip()
    if principal_key.startswith("user:"):
        principal_key = "user:" + principal_key[5:].strip().lower()
    if not selection:
        raise ValueError("未勾选任何权限项")
    runs = get_latest_full_runs(conn)
    if not runs:
        raise ValueError("尚无扫描数据（先运行 cli.py scan）")

    prow = conn.execute(
        "SELECT email, display_name FROM principals WHERE principal_key = ?",
        (principal_key,)).fetchone()
    principal_email = (prow["email"] if prow else None) or \
        (principal_key[5:] if principal_key.startswith("user:") else None)

    operations: list[dict] = []
    skipped: list[dict] = []
    for item in selection:
        kind = str(item.get("kind") or "").strip()
        if kind == "grant":
            scope_id = str(item.get("scope_id") or "").strip()
            if not scope_id:
                skipped.append({"item": item, "reason": "缺少 scope_id"})
                continue
            operations.append(_removal_op(conn, runs, principal_key,
                                          principal_email, scope_id))
        elif kind == "group_member":
            try:
                group_id = int(item.get("group_id"))
            except (TypeError, ValueError):
                skipped.append({"item": item, "reason": "group_id 无效"})
                continue
            operations.append(_group_member_op(conn, runs, item.get("site_id"),
                                               principal_key, group_id))
        elif kind == "link":
            link_id = str(item.get("link_id") or "").strip()
            if not link_id:
                skipped.append({"item": item, "reason": "缺少 link_id"})
                continue
            operations.append(_link_op(conn, principal_key, link_id))
        else:
            skipped.append({"item": item, "reason": f"未知勾选类型: {kind or '空'}"})

    auto = sum(1 for o in operations
               if o.get("op") in ("delete_role_assignment",
                                  "revoke_sharing_link",
                                  "update_sharing_link_recipients",
                                  "remove_site_group_member"))
    manual = sum(1 for o in operations
                 if str(o.get("op", "")).startswith("review_"))
    site_row = conn.execute(
        "SELECT site_url FROM scan_runs WHERE scan_mode = 'scope_full' "
        "ORDER BY started_at DESC, rowid DESC LIMIT 1").fetchone()
    if not any(o.get("op") for o in operations):
        raise ValueError("没有可生成的操作（所选权限项均无效）")
    return {
        "operation_id": operation_id
        or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        + "_sel_" + uuid.uuid4().hex[:6],
        "plan_kind": "selective_cleanup",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "principal_key": principal_key,
        "target_email": principal_email or principal_key,
        "site_url": (site_row["site_url"] if site_row else "") or "",
        "operations": operations,
        "skipped": skipped,
        "summary": {
            "selected": len(selection),
            "auto_operations": auto,
            "manual_operations": manual,
        },
    }
