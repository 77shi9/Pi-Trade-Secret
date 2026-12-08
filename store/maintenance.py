"""Maintenance: prune snapshots and stale rows (history lives in snapshots).

- prune_snapshots(conn, keep): keep only the newest ``keep`` snapshots
  (verify auto-generates 2 per run, so the table grows linearly otherwise).
- prune_stale(conn): delete rows whose last_seen_run_id is not the latest
  full scan — objects/permissions that no longer exist on the site.
  History is preserved via snapshots; current-state queries already filter
  by last_seen, so pruning changes nothing semantically — it just keeps
  the database from bloating.
"""

from __future__ import annotations

import sqlite3


_CURRENT_TABLES: tuple[tuple[str, str], ...] = (
    # (table, stale predicate column) — current-state tables, no FK between them
    ("objects", "last_seen_run_id"),
    ("permission_scopes", "last_seen_run_id"),
    ("role_assignments", "last_seen_run_id"),
    ("sharing_links", "last_seen_run_id"),
    ("site_groups", "last_seen_run_id"),
    ("site_group_members", "last_seen_run_id"),
    ("m365_group_members", "last_seen_run_id"),
)


def prune_snapshots(conn: sqlite3.Connection, keep: int = 10) -> dict:
    """Delete all but the newest ``keep`` snapshots (rows + metadata)."""
    if keep < 1:
        raise ValueError("keep 必须 >= 1")
    stale = [
        row["snapshot_id"] for row in conn.execute(
            "SELECT snapshot_id FROM scope_snapshots "
            "ORDER BY snapshot_id DESC LIMIT -1 OFFSET ?", (keep,)
        ).fetchall()
    ]
    for snapshot_id in stale:
        conn.execute(
            "DELETE FROM scope_snapshot_rows WHERE snapshot_id = ?", (snapshot_id,)
        )
        conn.execute(
            "DELETE FROM scope_snapshots WHERE snapshot_id = ?", (snapshot_id,)
        )
    conn.commit()
    remaining = conn.execute(
        "SELECT COUNT(*) FROM scope_snapshots"
    ).fetchone()[0]
    return {"removed_snapshots": len(stale), "remaining_snapshots": remaining}


def prune_stale(conn: sqlite3.Connection, run_id: str | None = None) -> dict:
    """Delete current-state rows not seen in the latest full scan.

    Objects deleted from the site are recorded in object_removals first,
    so content history (what disappeared and when) survives the cleanup.
    """
    from datetime import datetime, timezone

    from store.schema import get_latest_full_runs
    observed_by = run_id or "manual"
    latest_runs = get_latest_full_runs(conn)   # per-site current-state set
    if not latest_runs:
        raise ValueError("尚无扫描数据（先运行 cli.py scan）")
    placeholders = ",".join("?" for _ in latest_runs)

    # record disappearing objects before deleting them. A row is stale only
    # when its last_seen is not the latest run OF ITS OWN SITE — multi-site
    # inventories must never retire each other.
    removed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stale_objects = conn.execute(
        "SELECT object_key, object_type, path, name FROM objects "
        "WHERE last_seen_run_id IS NOT NULL "
        f"AND last_seen_run_id NOT IN ({placeholders})",
        latest_runs,
    ).fetchall()
    if stale_objects:
        conn.executemany(
            "INSERT OR IGNORE INTO object_removals"
            "(run_id, removed_at, object_key, object_type, path, name) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [(observed_by, removed_at, r["object_key"], r["object_type"],
              r["path"], r["name"]) for r in stale_objects],
        )

    removed: dict[str, int] = {}
    for table, column in _CURRENT_TABLES:
        cursor = conn.execute(
            f"DELETE FROM {table} WHERE {column} IS NOT NULL "
            f"AND {column} NOT IN ({placeholders})",
            latest_runs,
        )
        removed[table] = cursor.rowcount
    conn.commit()
    return {"latest_run_ids": latest_runs, "removed": removed,
            "objects_removals_recorded": len(stale_objects),
            "total": sum(removed.values())}
