"""M4 — permission state snapshots: capture, list, diff.

A snapshot copies the CURRENT state (latest full scan) of every grant —
role assignments, site group memberships, sharing links — into append-only
tables. Diffing two snapshots yields the before/after change set that the
future frontend renders ("清理前后变化").

Typical closed-loop flow:

    snapshot create            # state before remediation
    ... remediation (manual or apply) ...
    verify <email> <site-url>  # rescans and snapshots the after-state
    snapshot diff              # auto-compares the latest two snapshots
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from store.schema import get_latest_full_runs

_GRANTS_SQL = """
SELECT ra.scope_id, ps.root_path, ps.scope_type, ra.principal_key,
       ra.principal_id, ra.roles, ra.permission_id,
       p.principal_type, p.email AS principal_email, p.display_name
FROM role_assignments ra
JOIN permission_scopes ps ON ps.scope_id = ra.scope_id
LEFT JOIN principals p ON p.principal_key = ra.principal_key
WHERE ra.last_seen_run_id IN ({})
ORDER BY ps.root_path, ra.principal_key
"""

_MEMBERS_SQL = """
SELECT m.site_id, m.group_id, sg.group_name, m.member_key, m.member_login,
       m.member_email, m.member_name, m.member_type
FROM site_group_members m
JOIN site_groups sg ON sg.site_id = m.site_id AND sg.group_id = m.group_id
WHERE m.last_seen_run_id IN ({})
ORDER BY m.site_id, sg.group_id, m.member_key
"""

_LINKS_SQL = """
SELECT sl.scope_id, ps.root_path, sl.link_id, sl.link_type, sl.link_scope,
       sl.web_url, sl.owner_email, sl.recipients_json, sl.recipient_count
FROM sharing_links sl
JOIN permission_scopes ps ON ps.scope_id = sl.scope_id
WHERE sl.last_seen_run_id IN ({})
ORDER BY ps.root_path, sl.link_id
"""


def create_snapshot(conn: sqlite3.Connection, trigger: str = "manual",
                    name: str | None = None, notes: str | None = None) -> dict:
    """Copy the current grant state (as of every site's latest scan) into a
    snapshot — covering ALL sites, not just the most recently scanned one."""
    runs = get_latest_full_runs(conn)   # per-site latest union
    if not runs:
        raise ValueError("尚无扫描数据（先运行 cli.py scan）")
    run_params: list = list(runs)
    site_row = conn.execute(
        "SELECT site_id FROM scan_runs WHERE run_id = ?",
        (runs[-1],)
    ).fetchone()

    rows: list[tuple] = []
    grants_sql = _GRANTS_SQL.format(", ".join("?" for _ in run_params))
    for r in conn.execute(grants_sql, run_params).fetchall():
        rows.append((
            r["scope_id"], r["root_path"], "role_assignment", r["principal_key"],
            r["principal_type"], r["principal_email"], r["roles"], None,
            json.dumps({
                "permission_id": r["permission_id"],
                "principal_id": r["principal_id"],
                "scope_type": r["scope_type"],
                "display_name": r["display_name"],
            }, ensure_ascii=False),
        ))
    members_sql = _MEMBERS_SQL.format(", ".join("?" for _ in run_params))
    for r in conn.execute(members_sql, run_params).fetchall():
        rows.append((
            f"group:{r['site_id']}:{r['group_id']}", r["group_name"], "site_group",
            r["member_key"], r["member_type"], r["member_email"], None, None,
            json.dumps({
                "site_id": r["site_id"],
                "member_login": r["member_login"],
                "member_name": r["member_name"],
                "group_id": r["group_id"],
            }, ensure_ascii=False),
        ))
    links_sql = _LINKS_SQL.format(", ".join("?" for _ in run_params))
    for r in conn.execute(links_sql, run_params).fetchall():
        rows.append((
            r["scope_id"], r["root_path"], "sharing_link",
            f"link:{r['link_id']}", None, r["owner_email"],
            r["link_type"], r["link_scope"],
            json.dumps({
                "link_id": r["link_id"],
                "web_url": r["web_url"],
                "recipient_count": r["recipient_count"],
                "recipients": json.loads(r["recipients_json"] or "[]"),
            }, ensure_ascii=False),
        ))

    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    cursor = conn.execute(
        "INSERT INTO scope_snapshots(created_at, source_run_id, site_id, "
        "row_count, metadata_json, name, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (created_at, ",".join(runs), site_row["site_id"] if site_row else None,
         len(rows), json.dumps({"trigger": trigger, "runs": runs}, ensure_ascii=False),
         name, notes),
    )
    snapshot_id = cursor.lastrowid
    conn.executemany(
        "INSERT INTO scope_snapshot_rows(snapshot_id, row_number, scope_id, "
        "object_path, grant_kind, principal_key, principal_type, principal_email, "
        "roles, link_scope, detail_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(snapshot_id, number, *row) for number, row in enumerate(rows, start=1)],
    )
    conn.commit()
    return {
        "snapshot_id": snapshot_id,
        "created_at": created_at,
        "source_run_id": ",".join(runs),
        "source_run_ids": runs,
        "row_count": len(rows),
        "trigger": trigger,
        "name": name,
        "notes": notes,
    }


def list_snapshots(conn: sqlite3.Connection) -> list[dict]:
    return [
        dict(row) | {"trigger": json.loads(row["metadata_json"] or "{}").get("trigger", "?")}
        for row in conn.execute(
            "SELECT snapshot_id, created_at, source_run_id, row_count, metadata_json, "
            "name, notes FROM scope_snapshots ORDER BY snapshot_id"
        ).fetchall()
    ]


def rename_snapshot(conn: sqlite3.Connection, snapshot_id: int,
                    name: str | None = None, notes: str | None = None) -> dict:
    """Update a snapshot's display name / notes (metadata only, rows untouched)."""
    row = conn.execute(
        "SELECT snapshot_id, name, notes FROM scope_snapshots WHERE snapshot_id = ?",
        (snapshot_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"快照 #{snapshot_id} 不存在")
    new_name = name if name is not None else row["name"]
    new_notes = notes if notes is not None else row["notes"]
    conn.execute(
        "UPDATE scope_snapshots SET name = ?, notes = ? WHERE snapshot_id = ?",
        (new_name, new_notes, snapshot_id),
    )
    conn.commit()
    return {"snapshot_id": snapshot_id, "name": new_name, "notes": new_notes}


def delete_snapshot(conn: sqlite3.Connection, snapshot_id: int) -> dict:
    """Delete one snapshot (rows + metadata). Never deletes the last one."""
    count = conn.execute("SELECT COUNT(*) FROM scope_snapshots").fetchone()[0]
    if count <= 1:
        raise ValueError("至少保留一个快照")
    row = conn.execute(
        "SELECT snapshot_id FROM scope_snapshots WHERE snapshot_id = ?",
        (snapshot_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"快照 #{snapshot_id} 不存在")
    conn.execute("DELETE FROM scope_snapshot_rows WHERE snapshot_id = ?", (snapshot_id,))
    conn.execute("DELETE FROM scope_snapshots WHERE snapshot_id = ?", (snapshot_id,))
    conn.commit()
    return {"deleted": snapshot_id, "remaining": count - 1}


def describe_snapshot(conn: sqlite3.Connection, snapshot_id: int) -> dict:
    """Full detail of one snapshot: metadata + all rows."""
    meta = next((s for s in list_snapshots(conn) if s["snapshot_id"] == snapshot_id), None)
    if meta is None:
        raise ValueError(f"快照 #{snapshot_id} 不存在")
    return {"snapshot": meta, "rows": _snapshot_rows(conn, snapshot_id)}


def _snapshot_rows(conn: sqlite3.Connection, snapshot_id: int) -> list[dict]:
    return [
        dict(row) | {"detail": json.loads(row["detail_json"] or "{}")}
        for row in conn.execute(
            "SELECT row_number, scope_id, object_path, grant_kind, principal_key, "
            "principal_type, principal_email, roles, link_scope, detail_json "
            "FROM scope_snapshot_rows WHERE snapshot_id = ? ORDER BY row_number",
            (snapshot_id,),
        ).fetchall()
    ]


def _row_identity(row: dict) -> tuple:
    return (row["grant_kind"], row["scope_id"], row["principal_key"])


def _row_state(row: dict) -> tuple:
    detail = row.get("detail") or {}
    return (
        row["roles"],
        row["link_scope"],
        json.dumps(detail, ensure_ascii=False, sort_keys=True),
    )


def _matches_email(row: dict, email: str) -> bool:
    """Whether one snapshot row belongs to the given person.

    Identity sources, in order: principal_email, principal_key
    ('user:<email>'), and for sharing links the recipient list in detail.
    NOTE: rows must never match unconditionally — group rows carry a
    specific member via principal_key.
    """
    email = email.strip().lower()
    if str(row.get("principal_email") or "").strip().lower() == email:
        return True
    principal_key = str(row.get("principal_key") or "").strip().lower()
    if principal_key == f"user:{email}":
        return True
    if row["grant_kind"] == "sharing_link":
        for recipient in (row.get("detail") or {}).get("recipients") or []:
            user = recipient.get("user") if isinstance(recipient, dict) else None
            if isinstance(user, dict) and \
                    str(user.get("email") or "").strip().lower() == email:
                return True
        return False
    return False


def diff_snapshots(conn: sqlite3.Connection, a_id: int | None = None,
                   b_id: int | None = None, email: str | None = None) -> dict:
    """Diff two snapshots (default: the latest two). Optional email filter."""
    if a_id is None or b_id is None:
        latest_two = conn.execute(
            "SELECT snapshot_id FROM scope_snapshots ORDER BY snapshot_id DESC LIMIT 2"
        ).fetchall()
        if len(latest_two) < 2:
            raise ValueError("需要至少两个快照才能对比（先 snapshot create）")
        b_id = b_id if b_id is not None else latest_two[0]["snapshot_id"]
        a_id = a_id if a_id is not None else latest_two[1]["snapshot_id"]

    meta = {}
    for snapshot_id in (a_id, b_id):
        row = conn.execute(
            "SELECT snapshot_id, created_at, source_run_id, row_count, metadata_json "
            "FROM scope_snapshots WHERE snapshot_id = ?", (snapshot_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"快照 #{snapshot_id} 不存在")
        meta[snapshot_id] = dict(row) | {
            "trigger": json.loads(row["metadata_json"] or "{}").get("trigger", "?")}

    rows_a = _snapshot_rows(conn, a_id)
    rows_b = _snapshot_rows(conn, b_id)
    by_a = {_row_identity(r): r for r in rows_a}
    by_b = {_row_identity(r): r for r in rows_b}

    removed = [r for key, r in by_a.items() if key not in by_b]
    added = [r for key, r in by_b.items() if key not in by_a]
    changed = []
    for key, row_a in by_a.items():
        row_b = by_b.get(key)
        if row_b is not None and _row_state(row_a) != _row_state(row_b):
            changed.append({"before": row_a, "after": row_b})

    if email:
        removed = [r for r in removed if _matches_email(r, email)]
        added = [r for r in added if _matches_email(r, email)]
        changed = [c for c in changed
                   if _matches_email(c["before"], email) or _matches_email(c["after"], email)]

    return {
        "a": meta[a_id],
        "b": meta[b_id],
        "email_filter": email,
        "removed": removed,
        "added": added,
        "changed": changed,
        "summary": {
            "removed": len(removed), "added": len(added), "changed": len(changed),
        },
    }
