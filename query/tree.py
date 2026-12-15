"""v21.0 — exception permission tree (resource-manager style, governance-first).

Renders the site's directory structure but highlights only what governance
cares about:

- every container (site / library / folder) is a node — they are few even on
  a 200k-object site;
- only UNIQUE-PERMISSION files become leaf nodes (inheriting files — 99.95%
  of the site — are summarized on their nearest unique ancestor via
  permission_scopes.inheriting_count);
- unique nodes carry badges: grant count (non-system principals), link count
  (+ anonymous count), covered-inheriting count;
- nodes inside an enabled protected zone carry the zone name (longest
  matching prefix wins), so whitelist coverage is visible at a glance.

Node click resolves details through the existing /api/files/access reverse
query — no duplicate logic.
"""

from __future__ import annotations

import sqlite3
from store.schema import get_latest_full_runs

_SYSTEM_PREFIXES = ("Limited Access", "SharingLinks.")


def _is_system_name(name: str | None) -> bool:
    name = str(name or "")
    return name.startswith(_SYSTEM_PREFIXES)


def build_exception_tree(conn: sqlite3.Connection, site_id: str) -> dict:
    """Build the exception-permission tree for one site (latest full scan)."""
    runs = get_latest_full_runs(conn, site_id)
    if not runs:
        raise ValueError(f"站点 {site_id} 尚无成功扫描")
    run_ph = ",".join("?" for _ in runs)

    containers = [dict(r) for r in conn.execute(
        "SELECT object_key, object_type, path, name, parent_path, unique_flag "
        "FROM objects WHERE site_id = ? AND object_type IN ('site', 'library', 'folder') "
        f"AND last_seen_run_id IN ({run_ph}) ORDER BY path",
        [site_id, *runs])]
    unique_files = [dict(r) for r in conn.execute(
        "SELECT object_key, object_type, path, name, parent_path, unique_flag "
        "FROM objects WHERE site_id = ? AND object_type = 'file' AND unique_flag = 1 "
        f"AND last_seen_run_id IN ({run_ph}) ORDER BY path",
        [site_id, *runs])]

    # per-scope badge counts (grants exclude SharePoint plumbing principals)
    scope_ids = {c["object_key"] for c in containers if c["unique_flag"]} | \
                {f["object_key"] for f in unique_files}
    grants: dict[str, int] = {}
    links: dict[str, int] = {}
    anonymous: dict[str, int] = {}
    if scope_ids:
        ph = ",".join("?" for _ in scope_ids)
        for row in conn.execute(
            "SELECT ra.scope_id, COUNT(*) AS n FROM role_assignments ra "
            "LEFT JOIN principals p ON p.principal_key = ra.principal_key "
            f"WHERE ra.scope_id IN ({ph}) AND ra.last_seen_run_id IN ({run_ph}) "
            "AND (p.principal_key IS NULL OR p.principal_type != 'other') "
            "AND (p.display_name IS NULL OR "
            "     (p.display_name NOT LIKE 'Limited Access%' "
            "      AND p.display_name NOT LIKE 'SharingLinks.%')) "
            "GROUP BY ra.scope_id",
            [*scope_ids, *runs]):
            grants[row["scope_id"]] = row["n"]
        for row in conn.execute(
            "SELECT scope_id, COUNT(*) AS n, "
            "SUM(CASE WHEN link_scope = 'anonymous' THEN 1 ELSE 0 END) AS anon "
            f"FROM sharing_links WHERE scope_id IN ({ph}) "
            f"AND last_seen_run_id IN ({run_ph}) GROUP BY scope_id",
            [*scope_ids, *runs]):
            links[row["scope_id"]] = row["n"]
            anonymous[row["scope_id"]] = row["anon"] or 0

    inheriting = {r["scope_id"]: r["inheriting_count"] for r in conn.execute(
        "SELECT scope_id, inheriting_count FROM permission_scopes "
        f"WHERE site_id = ? AND last_seen_run_id IN ({run_ph})",
        [site_id, *runs])}

    zones = [dict(r) for r in conn.execute(
        "SELECT zone_id, name, folder_path FROM protected_zones "
        "WHERE site_id = ? AND enabled = 1 ORDER BY LENGTH(folder_path) DESC",
        (site_id,))]

    def zone_for(path: str | None) -> str | None:
        if not path:
            return None
        for z in zones:   # longest folder_path first (pre-sorted)
            if path == z["folder_path"] or path.startswith(z["folder_path"] + "/"):
                return z["name"]
        return None

    nodes: dict[str, dict] = {}
    for row in containers + unique_files:
        unique = bool(row["unique_flag"])
        nodes[row["object_key"]] = {
            "key": row["object_key"],
            "path": row["path"],
            "name": row["name"] or (row["path"] or "").rsplit("/", 1)[-1] or row["object_key"],
            "type": row["object_type"],
            "parent": row["parent_path"],
            "unique": unique,
            "grants": grants.get(row["object_key"], 0) if unique else 0,
            "links": links.get(row["object_key"], 0) if unique else 0,
            "anonymous_links": anonymous.get(row["object_key"], 0) if unique else 0,
            "covered": inheriting.get(row["object_key"], 0) if unique else 0,
            "zone": zone_for(row["path"]) if unique else None,
            "children": [],
        }

    # attach children by parent_path; roots = site nodes. Library rows are
    # persisted with parent_path = NULL (write_library), so orphans fall back
    # to the longest path-prefix ancestor before becoming roots.
    roots = []
    by_path = {n["path"]: n for n in nodes.values() if n["path"]}
    for key, node in nodes.items():
        parent_node = by_path.get(node["parent"]) if node["parent"] else None
        if parent_node is None and node["type"] != "site" and node["path"]:
            prefixes = sorted(
                (p for p in by_path
                 if p != node["path"] and node["path"].startswith(p + "/")),
                key=len, reverse=True)
            if prefixes:
                parent_node = by_path[prefixes[0]]
        if parent_node is not None and parent_node is not node:
            parent_node["children"].append(node)
        else:
            roots.append(node)

    def sort_children(n: dict) -> None:
        n["children"].sort(key=lambda c: (0 if c["type"] != "file" else 1, c["name"].lower()))
        for child in n["children"]:
            sort_children(child)

    for root in roots:
        sort_children(root)

    unique_total = sum(1 for n in nodes.values() if n["unique"])
    return {
        "site_id": site_id,
        "roots": roots,
        "stats": {
            "containers": len(containers),
            "unique_objects": unique_total,
            "unique_files": len(unique_files),
            "zones": len(zones),
        },
        "zones": zones,
    }
