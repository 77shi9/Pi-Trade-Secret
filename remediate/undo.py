"""v22.3 — undo: reverse a previously executed cleanup operation.

Reads the audit trail (dry_run=0, result='ok') for one operation_id and
builds a reverse plan compatible with remediate/apply.execute_plan:

  delete_role_assignment           -> grant_permission  (Graph invite, W1-proven)
  remove_site_group_member         -> re_add_group_member (REST, inverse of the
                                      proven removebyloginname)
  revoke_sharing_link              -> re-create the link by re-inviting its
                                      recorded recipients (NEW url; warned)
  update_sharing_link_recipients   -> PATCH recipients back to the pre-change
                                      list (read from sharing_links)

Anything that cannot be reversed automatically (missing ids, link row already
gone) becomes a manual item with the reason — never silently dropped.
Execution is dry-run by default; confirm runs it and every step is audited.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from store.schema import get_latest_full_runs

UNDOABLE_TYPES = ("delete_role_assignment", "remove_site_group_member",
                  "revoke_sharing_link", "update_sharing_link_recipients")
LINK_ROLE = {"view": "read", "edit": "write"}


def undoable_operations(conn: sqlite3.Connection, *, limit: int = 20) -> list[dict]:
    """Recent real write operations, newest first, with undoability flag."""
    rows = conn.execute(
        "SELECT operation_id, MIN(acted_at) AS acted_at, MAX(site_id) AS site_id, "
        "COUNT(*) AS actions, "
        "SUM(CASE WHEN result = 'failed' THEN 1 ELSE 0 END) AS failed, "
        "GROUP_CONCAT(DISTINCT action_type) AS action_types "
        "FROM audit_log WHERE dry_run = 0 "
        "GROUP BY operation_id ORDER BY acted_at DESC, operation_id LIMIT ?",
        (limit,)).fetchall()
    out = []
    for r in rows:
        types = set(str(r["action_types"] or "").split(","))
        undoable = bool(types & set(UNDOABLE_TYPES)) and not int(r["failed"] or 0)
        out.append({"operation_id": r["operation_id"], "acted_at": r["acted_at"],
                    "site_id": r["site_id"], "actions": r["actions"],
                    "failed": r["failed"], "action_types": r["action_types"],
                    "undoable": undoable})
    return out


def build_undo_plan(conn: sqlite3.Connection, operation_id: str) -> dict:
    """Reverse plan for one executed operation. Raises ValueError when the
    operation has no executed write actions or does not exist."""
    operation_id = str(operation_id or "").strip()
    undo_operations: list[dict] = []
    manual: list[dict] = []
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM audit_log WHERE operation_id = ? AND dry_run = 0 "
        "AND result = 'ok' ORDER BY action_id", (operation_id,))]
    if not rows:
        raise ValueError(f"操作 {operation_id} 不存在，或没有已成功执行的写动作可撤销")

        undo_operations: list[dict] = []
    manual: list[dict] = []
    site_id: str | None = rows[0].get("site_id") or None
    runs = get_latest_full_runs(conn, site_id) if site_id else []
    run_ph = ",".join("?" for _ in runs) if runs else "''"
    run_params: list = list(runs)

    for r in rows:
        try:
            detail = json.loads(r["detail_json"] or "{}")
        except json.JSONDecodeError:
            detail = {}
        kind = r["action_type"]
        path = r["object_path"]

        if kind == "delete_role_assignment":
            drive = detail.get("graph_drive_id")
            roles = [x for x in str(detail.get("roles") or "read").split(";") if x]
            email = (r["target_email"] or "").strip().lower()
            if drive and email and roles:
                undo_operations.append({
                    "op": "grant_permission", "method": "graph",
                    "graph_drive_id": drive,
                    "graph_item_id": detail.get("graph_item_id"),
                    "roles": roles, "principal_email": email,
                    "principal_key": r["principal_key"],
                    "path": path, "site_id": r["site_id"],
                    "impact": {"note": f"重新授予 {email} {roles} @ {path}"},
                    "note": None,
                })
            else:
                manual.append({"action_type": kind, "path": path,
                               "reason": "缺少重新授权所需的 Graph 标识/角色，请人工授权"})

        elif kind == "remove_site_group_member":
            gid, login = detail.get("group_id"), detail.get("member_login")
            if gid is not None and login:
                undo_operations.append({
                    "op": "re_add_group_member", "method": "rest",
                    "group": detail.get("group"), "group_id": gid,
                    "member_login": login, "principal_key": r["principal_key"],
                    "impact": {"note": f"将成员加回组 {detail.get('group')}"},
                    "note": None,
                })
            else:
                manual.append({"action_type": kind, "path": path,
                               "reason": "审计里缺少组 ID / 登录名，请人工把成员加回组"})

        elif kind == "revoke_sharing_link":
            link_id = r["link_id"]
            link = conn.execute(
                "SELECT recipients_json, link_type FROM sharing_links "
                f"WHERE link_id = ? AND last_seen_run_id IN ({run_ph or 'NULL'}) LIMIT 1",
                [link_id, *run_params]).fetchone() if runs else None
            if link is None and runs:
                link = conn.execute(
                    "SELECT recipients_json, link_type FROM sharing_links "
                    "WHERE link_id = ? LIMIT 1", (link_id,)).fetchone()
            recipients = json.loads(link["recipients_json"] or "[]") if link else []
            emails = [str((x.get("user") or {}).get("email") or "").strip().lower()
                      for x in recipients
                      if isinstance(x, dict) and isinstance(x.get("user"), dict)]
            emails = [e for e in emails if e]
            if emails:
                undo_operations.append({
                    "op": "update_sharing_link_recipients", "method": "graph",
                    "link_id": link_id, "path": path,
                    "roles": [LINK_ROLE.get(link["link_type"] or "view", "read")],
                    "remaining_recipients": [{"email": e} for e in emails],
                    "impact": {"note": f"按记录重建链接收件人（{len(emails)} 人，"
                                       f"原链接 URL 已失效，新链接会生成）"},
                    "note": "撤销整链接删除：按记录重新邀请原收件人（生成新链接）",
                })
            else:
                manual.append({"action_type": kind, "path": path,
                               "reason": "底账里没有该链接的收件人记录"
                                         "（或已被后续扫描清理），无法自动重建，请人工重发链接"})

        elif kind == "update_sharing_link_recipients":
            link_id = r["link_id"]
            link = conn.execute(
                "SELECT recipients_json, link_type FROM sharing_links "
                "WHERE link_id = ? LIMIT 1", (link_id,)).fetchone()
            recipients = json.loads(link["recipients_json"] or "[]") if link else []
            emails = [str((x.get("user") or {}).get("email") or "").strip().lower()
                      for x in recipients
                      if isinstance(x, dict) and isinstance(x.get("user"), dict)]
            emails = [e for e in emails if e]
            if emails:
                undo_operations.append({
                    "op": "update_sharing_link_recipients", "method": "graph",
                    "link_id": link_id, "path": path,
                    "roles": [LINK_ROLE.get(link["link_type"] or "view", "read")],
                    "remaining_recipients": [{"email": e} for e in emails],
                    "impact": {"note": "恢复移除前的完整收件人列表"},
                    "note": None,
                })
            else:
                manual.append({"action_type": kind, "path": path,
                               "reason": "底账里没有该链接的收件人记录，请人工处理"})

    target_email = rows[0]["target_email"]
    site_row = conn.execute(
        "SELECT site_url FROM scan_runs "
        + ("WHERE site_id = ? " if site_id else "")
        + "ORDER BY started_at DESC, rowid DESC LIMIT 1",
        [site_id] if site_id else []).fetchone()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return {
        "operation_id": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        + "_undo_" + uuid.uuid4().hex[:6],
        "plan_kind": "undo",
        "undo_of": operation_id,
        "created_at": now,
        "target_email": target_email,
        "site_url": (site_row["site_url"] if site_row else "") or "",
        "operations": undo_operations,
        "skipped": manual,
        "summary": {
            "selected": len(rows),
            "auto_operations": sum(1 for o in undo_operations
                                   if o.get("op") != "review_x"),
            "manual_operations": len(manual),
            "note": ("撤销已生成（dry-run 预览默认）；撤销执行同样写入审计日志"
                     if undo_operations else "没有可自动撤销的项"),
        } if (undo_operations or manual) else {},
    }
