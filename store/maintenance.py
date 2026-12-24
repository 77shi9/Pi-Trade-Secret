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

    # Never prune stale rows for a site whose latest scan was partial:
    # a partial scan has not seen every object, so pruning would wipe valid
    # inventory. Only prune sites whose latest run succeeded cleanly.
    ph_all = ",".join("?" for _ in latest_runs)
    run_rows = conn.execute(
        f"SELECT run_id, site_id, status FROM scan_runs WHERE run_id IN ({ph_all})",
        latest_runs,
    ).fetchall()
    prunable_sites = [r["site_id"] for r in run_rows if r["status"] == "success"]
    if not prunable_sites:
        return {"latest_run_ids": latest_runs, "removed": {t: 0 for t, _ in _CURRENT_TABLES},
                "objects_removals_recorded": 0, "total": 0,
                "skipped_partial_sites": [r["site_id"] for r in run_rows if r["status"] != "success"]}
    site_ph = ",".join("?" for _ in prunable_sites)
    placeholders = ph_all

    # record disappearing objects before deleting them. A row is stale only
    # when its last_seen is not the latest run OF ITS OWN SITE — multi-site
    # inventories must never retire each other.
    removed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stale_objects = conn.execute(
        "SELECT object_key, object_type, path, name FROM objects "
        f"WHERE site_id IN ({site_ph}) "
        "AND last_seen_run_id IS NOT NULL "
        f"AND last_seen_run_id NOT IN ({placeholders})",
        [*prunable_sites, *latest_runs],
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
    site_scoped_tables = {"objects", "permission_scopes", "site_groups", "site_group_members"}
    scope_scoped_tables = {"role_assignments", "sharing_links"}
    for table, column in _CURRENT_TABLES:
        if table in site_scoped_tables:
            cursor = conn.execute(
                f"DELETE FROM {table} WHERE site_id IN ({site_ph}) "
                f"AND {column} IS NOT NULL AND {column} NOT IN ({placeholders})",
                [*prunable_sites, *latest_runs],
            )
        elif table in scope_scoped_tables:
            cursor = conn.execute(
                f"DELETE FROM {table} WHERE scope_id IN "
                f"(SELECT scope_id FROM permission_scopes WHERE site_id IN ({site_ph})) "
                f"AND {column} IS NOT NULL AND {column} NOT IN ({placeholders})",
                [*prunable_sites, *latest_runs],
            )
        else:
            # m365_group_members is tenant-scoped: only prune when all scanned sites succeeded
            if len(prunable_sites) == len(run_rows):
                cursor = conn.execute(
                    f"DELETE FROM {table} WHERE {column} IS NOT NULL "
                    f"AND {column} NOT IN ({placeholders})",
                    latest_runs,
                )
            else:
                removed[table] = 0
                continue
        removed[table] = cursor.rowcount
    conn.commit()
    return {"latest_run_ids": latest_runs, "removed": removed,
            "objects_removals_recorded": len(stale_objects),
            "total": sum(removed.values())}
