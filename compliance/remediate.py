"""v20.0 — findings -> remediation plan (reuses the M3 apply executor).

Consumes open compliance_findings and produces a plan dict with the SAME
operation schema as remediate/plan.py, so remediate/apply.execute_plan runs
it unchanged (dry-run default, --apply/confirm to execute, full audit).

Automation mapping (agreed L2 scope):
  extra_principal (user)      -> delete_role_assignment (graph/rest/manual)
  extra_principal (sp/m365组) -> delete_role_assignment rest when principal_id
                                 is known, else manual review (组授权需评估组内成员)
  excess_role                 -> review_role_change (manual; role PATCHing is
                                 W6-unverified, changed via permission page)
  disallowed_link             -> revoke_sharing_link / update_sharing_link_recipients
  unverifiable                -> anyone/org links are Graph DELETE-able, so they
                                 produce revoke ops too (gated by preview+confirm);
                                 unresolved identities -> manual review
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from compliance.zones import get_zone
from remediate.plan import scope_ui_links
from store.schema import get_latest_full_runs

LINK_ROLE = {"view": "read", "edit": "write"}


def _grant_row(conn: sqlite3.Connection, runs: list[str], scope_id: str,
               principal_key: str) -> dict | None:
    run_ph = ",".join("?" for _ in runs)
    return conn.execute(
        "SELECT ra.roles, ra.permission_id, ra.principal_id, "
        "ps.scope_type, ps.root_path, ps.graph_drive_id, ps.graph_item_id, "
        "o.list_id, o.item_id, o.site_id "
        "FROM role_assignments ra "
        "LEFT JOIN permission_scopes ps ON ps.scope_id = ra.scope_id "
        "LEFT JOIN objects o ON o.object_key = ra.scope_id "
        f"WHERE ra.scope_id = ? AND ra.principal_key = ? "
        f"AND ra.last_seen_run_id IN ({run_ph}) LIMIT 1",
        [scope_id, principal_key, *runs]).fetchone()


def _link_row(conn: sqlite3.Connection, link_id: str) -> dict | None:
    return conn.execute(
        "SELECT link_id, link_type, link_scope, web_url, recipients_json, "
        "drive_id, graph_item_id FROM sharing_links WHERE link_id = ? LIMIT 1",
        (link_id,)).fetchone()


def _auto_grant_removal(conn: sqlite3.Connection, runs: list[str], finding: dict,
                        allowed_emails: set[str] | None = None) -> dict:
    """extra_principal finding -> delete_role_assignment operation."""
    grant = _grant_row(conn, runs, finding["scope_id"],
                       finding["principal_key"])
    ui_links = scope_ui_links(conn, finding["scope_id"],
                              finding.get("principal_email"))
    if grant is None:
        return {"op": "review_extra_principal", "method": "manual",
                "scope_id": finding["scope_id"], "path": finding.get("object_path"),
                "principal_key": finding["principal_key"],
                "principal_email": finding.get("principal_email"),
                "note": "基线中未找到该授权行（可能已被清理或来自实时核查），请人工核实",
                "ui_links": ui_links}
    drive = grant["graph_drive_id"]
    permission_id = grant["permission_id"]
    item = grant["graph_item_id"]
    if drive and permission_id and (item or grant["scope_type"] == "library"):
        method = "graph"
    elif grant["scope_type"] == "site" or grant["principal_id"]:
        method = "rest"
    else:
        method = "manual"
    op = {
        "op": "delete_role_assignment", "method": method,
        "principal_key": finding["principal_key"],
        "principal_email": finding.get("principal_email"),
        "principal_id": grant["principal_id"],
        "roles": grant["roles"],
        "scope_id": finding["scope_id"],
        "scope_type": grant["scope_type"],
        "path": finding.get("object_path") or grant["root_path"],
        "site_id": finding.get("site_id") or grant["site_id"],
        "list_id": grant["list_id"], "item_id": grant["item_id"],
        "graph_drive_id": drive, "graph_item_id": item,
        "graph_permission_id": permission_id,
        "compliance_finding_id": finding["finding_id"],
        "ui_links": ui_links,
        "note": "白名单外主体的区域内授权",
    }
    return op


def _link_operation(conn: sqlite3.Connection, finding: dict,
                    allowed_emails: set[str]) -> dict:
    """Link finding -> revoke / recipient-update operation."""
    link = _link_row(conn, finding["link_id"])
    if link is None:
        return {"op": "review_sharing_link", "method": "manual",
                "link_id": finding["link_id"], "path": finding.get("object_path"),
                "note": "基线中未找到该链接（可能已被删除），请人工核实",
                "compliance_finding_id": finding["finding_id"]}
    detail = json.loads(finding.get("detail_json") or "{}") \
        if finding.get("detail_json") else {}
    recipients = json.loads(link["recipients_json"] or "[]")
    recipient_emails = []
    for r in recipients:
        if isinstance(r, dict) and isinstance(r.get("user"), dict):
            mail = str(r["user"].get("email") or "").strip().lower()
            if mail:
                recipient_emails.append(mail)
    offending = {str(x.get("email") or "").strip().lower()
                 for x in (detail.get("offending_recipients") or [])} or \
        {m for m in recipient_emails if m not in allowed_emails}
    remaining = [{"email": m} for m in recipient_emails
                 if m and m not in offending]
    roles = [LINK_ROLE.get(link["link_type"] or "view", "read")]
    base = {"op": None, "link_id": link["link_id"],
            "path": finding.get("object_path"),
            "graph_drive_id": link["drive_id"],
            "graph_item_id": link["graph_item_id"],
            "roles": roles,
            "compliance_finding_id": finding["finding_id"],
            "ui_links": {"item_url": finding.get("object_path") or ""},
            "note": None}
    if remaining and link["graph_item_id"] and link["drive_id"] and len(recipient_emails) > len(remaining):
        base.update({"op": "update_sharing_link_recipients", "method": "graph",
                     "remaining_recipients": remaining,
                     "note": "移除链接中不在白名单内的收件人（保留其余收件人）"})
        return base
    base.update({"op": "revoke_sharing_link", "method": "graph",
                 "note": "撤销共享链接（ anyone/组织链接或全部收件人均不在名单内；"
                         "撤销后原链接 URL 失效）"
                 if link["link_scope"] in ("anonymous", "organization")
                 else "撤销共享链接（链接 URL 将失效）"})
    return base


def build_remediation_plan(conn: sqlite3.Connection, finding_ids: list[int],
                           *, operation_id: str | None = None) -> dict:
    """Selected open findings -> executable plan (dry-run source).

    Raises ValueError when no valid open findings are given.
    """
    ids = [int(i) for i in finding_ids if str(i).strip().isdigit()]
    if not ids:
        raise ValueError("未选择任何违规项")
    ph = ",".join("?" for _ in ids)
    rows = [dict(r) for r in conn.execute(
        f"SELECT f.*, z.name AS zone_name, z.max_role AS zone_max_role "
        f"FROM compliance_findings f LEFT JOIN protected_zones z "
        f"ON z.zone_id = f.zone_id WHERE f.finding_id IN ({ph}) "
        f"AND f.status = 'open' ORDER BY f.finding_id", ids)]
    if not rows:
        raise ValueError("所选违规项不存在或已不是 open 状态")

    zone_id = rows[0]["zone_id"]
    zone = get_zone(conn, zone_id)
    runs = get_latest_full_runs(conn, zone["site_id"])
    from compliance.engine import _AllowIndex
    allow = _AllowIndex(conn, zone, runs)

    operations: list[dict] = []
    skipped: list[dict] = []
    for finding in rows:
        ftype = finding["finding_type"]
        if ftype == "extra_principal":
            operations.append(_auto_grant_removal(conn, runs, finding))
        elif ftype == "excess_role":
            operations.append({
                "op": "review_role_change", "method": "manual",
                "scope_id": finding["scope_id"], "path": finding.get("object_path"),
                "principal_key": finding["principal_key"],
                "principal_email": finding.get("principal_email"),
                "roles": finding.get("roles"),
                "allowed_ceiling": finding.get("zone_max_role"),
                "note": "权限级别调整（W6 角色切换未实证）请在权限页手动修改",
                "compliance_finding_id": finding["finding_id"],
                "ui_links": scope_ui_links(conn, finding["scope_id"],
                                           finding.get("principal_email")),
            })
        elif ftype in ("disallowed_link", "unverifiable") and finding.get("link_id"):
            operations.append(_link_operation(conn, finding, allow.allowed_emails))
        else:
            skipped.append({
                "finding_id": finding["finding_id"], "type": ftype,
                "reason": "该违规类型暂无自动处置路径，请人工处理",
            })

    site_row = conn.execute(
        "SELECT site_url FROM scan_runs WHERE site_id = ? "
        "ORDER BY started_at DESC, rowid DESC LIMIT 1", (zone["site_id"],)).fetchone()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return {
        "operation_id": operation_id
        or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        + "_zone_" + uuid.uuid4().hex[:6],
        "plan_kind": "zone_compliance",
        "created_at": now,
        "zone_id": zone_id,
        "zone_name": rows[0]["zone_name"],
        "target_email": f"zone:{rows[0]['zone_name']}",
        "site_url": (site_row["site_url"] if site_row else "") or "",
        "finding_ids": [f["finding_id"] for f in rows],
        "operations": operations,
        "skipped": skipped,
        "summary": {
            "findings_selected": len(rows),
            "auto_operations": sum(
                1 for o in operations if o.get("op") in
                ("delete_role_assignment", "revoke_sharing_link",
                 "update_sharing_link_recipients")),
            "manual_operations": sum(
                1 for o in operations if str(o.get("op", "")).startswith("review_")),
        },
    }
