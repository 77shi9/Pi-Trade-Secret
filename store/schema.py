"""Versioned SQLite schema for the S3 permission-scope governance store.

Design decisions (see GOALS.md):
- One union table ``objects`` holds every securable discovered in Phase 1
  (site / library / folder / file) with the ``unique_flag`` boundary column.
  object_key: 'web:{siteId}' | 'list:{listGuid}' | 'item:{listGuid}:{itemId}'.
- ``permission_scopes`` rows exist only for unique-permission objects; the
  scope_id equals the scope root's object_key.
- ``role_assignments`` stores the SharePoint principal id needed later for
  ``DELETE .../roleassignments(principalId)`` remediation.
- ``sharing_links`` stores the full recipient list JSON so the remediation
  layer can decide "remove one recipient" vs "revoke the whole link".
- No cross-table foreign keys by design: scan tables follow a
  first_seen / last_seen discipline instead of cascade deletes.
- Schema evolves only additively, driven by ``PRAGMA user_version``.
"""

from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = 8

TABLES: dict[str, str] = {
    "scan_runs": """
        CREATE TABLE IF NOT EXISTS scan_runs (
            run_id TEXT PRIMARY KEY,
            scan_mode TEXT NOT NULL,          -- 'scope_full' | 'verify'
            site_id TEXT NOT NULL,            -- SharePoint web id (GUID)
            site_url TEXT NOT NULL,
            graph_site_id TEXT,
            status TEXT NOT NULL,             -- 'running' | 'success' | 'partial' | 'failed'
            started_at TEXT NOT NULL,
            completed_at TEXT,
            stats_json TEXT NOT NULL DEFAULT '{}',
            errors_json TEXT NOT NULL DEFAULT '[]'
        )
    """,
    "objects": """
        CREATE TABLE IF NOT EXISTS objects (
            object_key TEXT PRIMARY KEY,      -- 'web:{siteid}' | 'list:{guid}' | 'item:{listguid}:{itemid}'
            site_id TEXT NOT NULL,
            list_id TEXT,
            item_id INTEGER,
            object_type TEXT NOT NULL,        -- 'site' | 'library' | 'folder' | 'file'
            path TEXT,                        -- server-relative URL
            name TEXT,
            parent_path TEXT,
            unique_flag INTEGER NOT NULL DEFAULT 0,
            scope_id TEXT,                    -- set when unique_flag = 1 (equals object_key)
            graph_drive_id TEXT,              -- filled for library rows in Phase 2
            first_seen_run_id TEXT NOT NULL,
            last_seen_run_id TEXT NOT NULL
        )
    """,
    "permission_scopes": """
        CREATE TABLE IF NOT EXISTS permission_scopes (
            scope_id TEXT PRIMARY KEY,        -- equals the scope root's object_key
            site_id TEXT NOT NULL,
            scope_type TEXT NOT NULL,         -- 'site' | 'library' | 'folder' | 'file'
            root_path TEXT,
            inheriting_count INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            graph_drive_id TEXT,              -- Graph drive of the scope (Phase 2)
            graph_item_id TEXT,               -- Graph item id of the scope root (Phase 2)
            first_seen_run_id TEXT NOT NULL,
            last_seen_run_id TEXT NOT NULL
        )
    """,
    "principals": """
        CREATE TABLE IF NOT EXISTS principals (
            principal_key TEXT PRIMARY KEY,   -- 'user:{email}' | 'spgroup:{siteId}:{groupId}' | 'm365group:{guid}' | 'other:{login}'  (site groups site-scoped since v6)
            principal_type TEXT NOT NULL,     -- 'user' | 'spgroup' | 'm365group' | 'securitygroup' | 'other'
            login_name TEXT,                  -- e.g. i:0#.f|membership|user@tenant
            email TEXT,
            display_name TEXT,
            first_seen_run_id TEXT NOT NULL,
            last_seen_run_id TEXT NOT NULL
        )
    """,
    "role_assignments": """
        CREATE TABLE IF NOT EXISTS role_assignments (
            scope_id TEXT NOT NULL,
            principal_key TEXT NOT NULL,
            principal_id INTEGER,             -- SharePoint principal id (used by DELETE)
            roles TEXT,                       -- 'Full Control;Contribute' (Graph: owner;write;read)
            permission_id TEXT,               -- Graph permission id (Graph DELETE path)
            first_seen_run_id TEXT NOT NULL,
            last_seen_run_id TEXT NOT NULL,
            PRIMARY KEY (scope_id, principal_key)
        )
    """,
    "site_groups": """
        CREATE TABLE IF NOT EXISTS site_groups (
            site_id TEXT NOT NULL,
            group_id INTEGER NOT NULL,        -- SharePoint site group id
            group_name TEXT NOT NULL,
            owner_title TEXT,
            description TEXT,
            is_default_group INTEGER NOT NULL DEFAULT 0,
            first_seen_run_id TEXT NOT NULL,
            last_seen_run_id TEXT NOT NULL,
            PRIMARY KEY (site_id, group_id)
        )
    """,
    "site_group_members": """
        CREATE TABLE IF NOT EXISTS site_group_members (
            site_id TEXT NOT NULL,
            group_id INTEGER NOT NULL,
            member_key TEXT NOT NULL,         -- principals.principal_key
            member_login TEXT,
            member_email TEXT,
            member_name TEXT,
            member_type TEXT,                 -- 'user' | 'spgroup' | 'adgroup'
            first_seen_run_id TEXT NOT NULL,
            last_seen_run_id TEXT NOT NULL,
            PRIMARY KEY (site_id, group_id, member_key)
        )
    """,
    "m365_group_members": """
        CREATE TABLE IF NOT EXISTS m365_group_members (
            group_key TEXT NOT NULL,          -- 'm365group:{guid}'
            group_name TEXT,
            group_mail TEXT,
            member_key TEXT NOT NULL,
            member_email TEXT,
            member_name TEXT,
            first_seen_run_id TEXT NOT NULL,
            last_seen_run_id TEXT NOT NULL,
            PRIMARY KEY (group_key, member_key)
        )
    """,
    "sharing_links": """
        CREATE TABLE IF NOT EXISTS sharing_links (
            scope_id TEXT NOT NULL,
            link_id TEXT NOT NULL,            -- Graph permission id
            drive_id TEXT,
            graph_item_id TEXT,               -- Graph driveItem id (for DELETE/PATCH)
            link_type TEXT,                   -- 'view' | 'edit'
            link_scope TEXT,                  -- 'anonymous' | 'organization' | 'users'
            web_url TEXT,
            web_html TEXT,
            owner_key TEXT,                   -- link creator
            owner_name TEXT,
            owner_email TEXT,
            recipients_json TEXT NOT NULL DEFAULT '[]',  -- full grantedToIdentitiesV2
            recipient_count INTEGER NOT NULL DEFAULT 0,
            has_password INTEGER NOT NULL DEFAULT 0,
            prevents_download INTEGER NOT NULL DEFAULT 0,
            expiration TEXT,
            first_seen_run_id TEXT NOT NULL,
            last_seen_run_id TEXT NOT NULL,
            PRIMARY KEY (scope_id, link_id)
        )
    """,
    "scope_snapshots": """
        CREATE TABLE IF NOT EXISTS scope_snapshots (
            snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            source_run_id TEXT NOT NULL,
            site_id TEXT NOT NULL,
            row_count INTEGER NOT NULL,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            name TEXT,
            notes TEXT
        )
    """,
    "scope_snapshot_rows": """
        CREATE TABLE IF NOT EXISTS scope_snapshot_rows (
            snapshot_id INTEGER NOT NULL,
            row_number INTEGER NOT NULL,
            scope_id TEXT,
            object_path TEXT,
            grant_kind TEXT,                  -- 'role_assignment' | 'site_group' | 'sharing_link' | 'm365_group'
            principal_key TEXT,
            principal_type TEXT,
            principal_email TEXT,
            roles TEXT,
            link_scope TEXT,
            detail_json TEXT,
            PRIMARY KEY (snapshot_id, row_number)
        )
    """,
    "object_removals": """
        CREATE TABLE IF NOT EXISTS object_removals (
            run_id TEXT NOT NULL,             -- scan that observed the removal
            removed_at TEXT NOT NULL,
            object_key TEXT NOT NULL,
            object_type TEXT,
            path TEXT,
            name TEXT,
            PRIMARY KEY (run_id, object_key)
        )
    """,
    "protected_zones": """
        CREATE TABLE IF NOT EXISTS protected_zones (
            zone_id INTEGER PRIMARY KEY AUTOINCREMENT,
            site_id TEXT NOT NULL,            -- SharePoint web id (per-site isolation)
            name TEXT NOT NULL,               -- display name (e.g. 'TS-L1 core zone')
            folder_path TEXT NOT NULL,        -- server-relative folder path of the zone root
            description TEXT,
            link_policy TEXT NOT NULL DEFAULT 'people',  -- 'none' | 'people' | 'any'
            max_role TEXT NOT NULL DEFAULT 'write',      -- allowed ceiling: read|write|owner
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(site_id, folder_path)
        )
    """,
    "zone_allowlist": """
        CREATE TABLE IF NOT EXISTS zone_allowlist (
            entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
            zone_id INTEGER NOT NULL,
            principal_key TEXT NOT NULL,      -- 'user:{email}' | 'spgroup:{siteId}:{id}' | 'm365group:{guid}'
            principal_type TEXT NOT NULL,     -- 'user' | 'spgroup' | 'm365group'
            display_name TEXT,
            email TEXT,
            max_role TEXT,                    -- per-entry ceiling override; NULL = zone default
            note TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(zone_id, principal_key)
        )
    """,
    "compliance_findings": """
        CREATE TABLE IF NOT EXISTS compliance_findings (
            finding_id INTEGER PRIMARY KEY AUTOINCREMENT,
            zone_id INTEGER NOT NULL,
            site_id TEXT NOT NULL,
            check_run_id TEXT NOT NULL,       -- 'baseline:{run}' or the zone-scan run id
            check_mode TEXT NOT NULL,         -- 'baseline' | 'live'
            checked_at TEXT NOT NULL,
            finding_type TEXT NOT NULL,       -- extra_principal | excess_role | disallowed_link | unverifiable
            severity TEXT NOT NULL,           -- critical | high | medium | info
            scope_id TEXT,
            object_path TEXT,
            principal_key TEXT,
            principal_name TEXT,
            principal_email TEXT,
            roles TEXT,
            link_id TEXT,
            link_type TEXT,
            link_scope TEXT,
            detail_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'open',  -- open | acknowledged | dismissed | resolved
            resolved_at TEXT,
            first_seen_at TEXT,               -- v6: when this finding first appeared
            last_seen_at TEXT,                -- v6: last check that still observed it
            times_seen INTEGER NOT NULL DEFAULT 1
        )
    """,
    "compliance_check_runs": """
        CREATE TABLE IF NOT EXISTS compliance_check_runs (
            check_run_id TEXT PRIMARY KEY,
            zone_id INTEGER NOT NULL,
            site_id TEXT NOT NULL,
            check_mode TEXT NOT NULL,         -- 'baseline' | 'live'
            checked_at TEXT NOT NULL,
            findings_count INTEGER NOT NULL DEFAULT 0,
            critical INTEGER NOT NULL DEFAULT 0,
            high INTEGER NOT NULL DEFAULT 0,
            medium INTEGER NOT NULL DEFAULT 0,
            new_findings INTEGER NOT NULL DEFAULT 0,
            resolved_findings INTEGER NOT NULL DEFAULT 0
        )
    """,
    "compliance_seen": """
        CREATE TABLE IF NOT EXISTS compliance_seen (
            sig TEXT PRIMARY KEY,             -- hash of (zone,type,scope,principal,link)
            zone_id INTEGER NOT NULL,
            finding_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            scope_id TEXT,
            principal_key TEXT,
            link_id TEXT,
            first_seen_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            times_seen INTEGER NOT NULL DEFAULT 1
        )
    """,
    "audit_log": """
        CREATE TABLE IF NOT EXISTS audit_log (
            action_id INTEGER PRIMARY KEY AUTOINCREMENT,
            operation_id TEXT NOT NULL,       -- one id per apply run
            acted_at TEXT NOT NULL,
            target_email TEXT NOT NULL,
            action_type TEXT NOT NULL,        -- 'remove_site_group_member' | 'delete_role_assignment' | 'revoke_sharing_link' | 'update_sharing_link_recipients' | 'skip_manual'
            dry_run INTEGER NOT NULL DEFAULT 1,
            scope_id TEXT,
            object_path TEXT,
            principal_key TEXT,
            link_id TEXT,
            http_method TEXT,
            url TEXT,
            request_json TEXT,
            response_status INTEGER,
            response_excerpt TEXT,
            result TEXT NOT NULL,             -- 'ok' | 'failed' | 'skipped_manual' | 'skipped_protected'
            error TEXT,
            site_id TEXT,                     -- v6: site of the acted scope (per-site log filter)
            detail_json TEXT                  -- v6: op details (roles/ids/recipients) for undo
        )
    """,
    "resolved_links": """
        CREATE TABLE IF NOT EXISTS resolved_links (
            link_id INTEGER PRIMARY KEY AUTOINCREMENT,
            server_relative_path TEXT NOT NULL UNIQUE,
            raw_link TEXT NOT NULL,
            form TEXT NOT NULL,
            host TEXT NOT NULL,
            site_url TEXT NOT NULL,
            site_name TEXT NOT NULL,
            library TEXT,
            library_url TEXT,
            object_name TEXT,
            parent_path TEXT,
            storage_url TEXT NOT NULL,
            item_guid TEXT,
            notes TEXT,
            graph_drive_id TEXT,
            graph_item_id TEXT,
            created_at TEXT NOT NULL
        )
    """,
}

INDEXES: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS idx_objects_site_type ON objects(site_id, object_type)",
    "CREATE INDEX IF NOT EXISTS idx_objects_unique ON objects(unique_flag)",
    "CREATE INDEX IF NOT EXISTS idx_objects_path ON objects(path)",
    "CREATE INDEX IF NOT EXISTS idx_objects_scope ON objects(scope_id)",
    "CREATE INDEX IF NOT EXISTS idx_scopes_site ON permission_scopes(site_id)",
    "CREATE INDEX IF NOT EXISTS idx_ra_principal ON role_assignments(principal_key)",
    "CREATE INDEX IF NOT EXISTS idx_ra_scope ON role_assignments(scope_id)",
    "CREATE INDEX IF NOT EXISTS idx_sgm_member ON site_group_members(member_email)",
    "CREATE INDEX IF NOT EXISTS idx_links_scope ON sharing_links(scope_id)",
    "CREATE INDEX IF NOT EXISTS idx_links_owner ON sharing_links(owner_key)",
    "CREATE INDEX IF NOT EXISTS idx_principals_email ON principals(email)",
    "CREATE INDEX IF NOT EXISTS idx_audit_target ON audit_log(target_email, operation_id)",
    "CREATE INDEX IF NOT EXISTS idx_snapshots_source ON scope_snapshots(source_run_id)",
    "CREATE INDEX IF NOT EXISTS idx_zones_site ON protected_zones(site_id)",
    "CREATE INDEX IF NOT EXISTS idx_allow_zone ON zone_allowlist(zone_id)",
    "CREATE INDEX IF NOT EXISTS idx_findings_zone ON compliance_findings(zone_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_findings_site ON compliance_findings(site_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_check_runs_zone ON compliance_check_runs(zone_id, checked_at)",
    "CREATE INDEX IF NOT EXISTS idx_seen_zone ON compliance_seen(zone_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_site ON audit_log(site_id, acted_at)",
    "CREATE INDEX IF NOT EXISTS idx_resolved_links_path ON resolved_links(server_relative_path)",
)

# Read-friendly views over the scan baseline (v21.0, user-requested "清晰数据库"):
# every view already filters on the per-site latest full scan, so consumers
# never need to know about run_id. Idempotent, recreated on every connect.
VIEWS: dict[str, str] = {
    "v_latest_runs": """
        CREATE VIEW IF NOT EXISTS v_latest_runs AS
        SELECT run_id, site_id FROM scan_runs
        WHERE scan_mode = 'scope_full' AND status IN ('success', 'partial') AND rowid IN
          (SELECT MAX(rowid) FROM scan_runs
           WHERE scan_mode = 'scope_full' AND status IN ('success', 'partial') GROUP BY site_id)
    """,
    "v_members": """
        CREATE VIEW IF NOT EXISTS v_members AS
        SELECT m.site_id, m.member_key AS principal_key,
               COALESCE(NULLIF(m.member_email, ''), p.email) AS email,
               COALESCE(NULLIF(m.member_name, ''), p.display_name) AS name,
               COUNT(DISTINCT m.group_id) AS group_count,
               GROUP_CONCAT(DISTINCT g.group_name) AS groups,
               (SELECT COUNT(*) FROM role_assignments ra
                 WHERE ra.principal_key = m.member_key
                   AND ra.last_seen_run_id IN
                       (SELECT run_id FROM v_latest_runs WHERE site_id = m.site_id)
                   AND ra.scope_id IN
                       (SELECT scope_id FROM permission_scopes WHERE site_id = m.site_id))
               AS direct_grants
        FROM site_group_members m
        LEFT JOIN site_groups g ON g.site_id = m.site_id AND g.group_id = m.group_id
              AND g.last_seen_run_id IN
                  (SELECT run_id FROM v_latest_runs WHERE site_id = m.site_id)
        LEFT JOIN principals p ON p.principal_key = m.member_key
        WHERE m.last_seen_run_id IN
                  (SELECT run_id FROM v_latest_runs WHERE site_id = m.site_id)
        GROUP BY m.site_id, m.member_key
        UNION ALL
        SELECT ps.site_id, ra.principal_key, p.email, p.display_name,
               0 AS group_count, NULL AS groups,
               (SELECT COUNT(*) FROM role_assignments ra2
                 WHERE ra2.principal_key = ra.principal_key
                   AND ra2.last_seen_run_id IN
                       (SELECT run_id FROM v_latest_runs WHERE site_id = ps.site_id)
                   AND ra2.scope_id IN
                       (SELECT scope_id FROM permission_scopes WHERE site_id = ps.site_id))
               AS direct_grants
        FROM role_assignments ra
        JOIN permission_scopes ps ON ps.scope_id = ra.scope_id
        JOIN v_latest_runs lr ON lr.site_id = ps.site_id AND lr.run_id = ra.last_seen_run_id
        LEFT JOIN principals p ON p.principal_key = ra.principal_key
        WHERE ra.principal_key LIKE 'user:%'
          AND NOT EXISTS
              (SELECT 1 FROM site_group_members m2
               WHERE m2.site_id = ps.site_id AND m2.member_key = ra.principal_key
                 AND m2.last_seen_run_id IN
                     (SELECT run_id FROM v_latest_runs WHERE site_id = ps.site_id))
        GROUP BY ps.site_id, ra.principal_key
    """,
    "v_granted_folders": """
        CREATE VIEW IF NOT EXISTS v_granted_folders AS
        SELECT o.site_id, o.object_key, o.object_type, o.path, o.name,
               ps.inheriting_count,
               (SELECT COUNT(*) FROM role_assignments ra
                 WHERE ra.scope_id = o.object_key
                   AND ra.last_seen_run_id IN
                       (SELECT run_id FROM v_latest_runs WHERE site_id = o.site_id))
               AS grant_count,
               (SELECT COUNT(*) FROM sharing_links sl
                 WHERE sl.scope_id = o.object_key
                   AND sl.last_seen_run_id IN
                       (SELECT run_id FROM v_latest_runs WHERE site_id = o.site_id))
               AS link_count,
               (SELECT GROUP_CONCAT(z.name) FROM protected_zones z
                 WHERE z.site_id = o.site_id AND z.enabled = 1
                   AND (o.path = z.folder_path
                        OR o.path LIKE
                           REPLACE(REPLACE(REPLACE(z.folder_path, '\\', '\\\\'), '%', '\\%'), '_', '\\_')
                           || '/%' ESCAPE '\\')) AS zone_names
        FROM objects o
        LEFT JOIN permission_scopes ps ON ps.scope_id = o.object_key
        WHERE o.unique_flag = 1
          AND o.last_seen_run_id IN
              (SELECT run_id FROM v_latest_runs WHERE site_id = o.site_id)
    """,
    "v_grant_details": """
        CREATE VIEW IF NOT EXISTS v_grant_details AS
        SELECT ps.site_id, ps.scope_id, ps.scope_type, ps.root_path AS object_path,
               ra.principal_key, p.principal_type, p.email AS principal_email,
               p.display_name AS principal_name, ra.roles, ra.permission_id
        FROM role_assignments ra
        JOIN permission_scopes ps ON ps.scope_id = ra.scope_id
        JOIN v_latest_runs lr ON lr.site_id = ps.site_id AND lr.run_id = ra.last_seen_run_id
        LEFT JOIN principals p ON p.principal_key = ra.principal_key
        WHERE p.principal_key IS NULL OR p.principal_type != 'other'
    """,
    "v_groups": """
        CREATE VIEW IF NOT EXISTS v_groups AS
        SELECT g.site_id, g.group_id, g.group_name, g.is_default_group,
               (SELECT COUNT(*) FROM site_group_members m
                 WHERE m.site_id = g.site_id AND m.group_id = g.group_id
                   AND m.last_seen_run_id IN
                       (SELECT run_id FROM v_latest_runs WHERE site_id = g.site_id))
               AS member_count
        FROM site_groups g
        WHERE g.last_seen_run_id IN
              (SELECT run_id FROM v_latest_runs WHERE site_id = g.site_id)
    """,
}

TABLE_NAMES = tuple(TABLES)


# ---------------------------------------------------------------------------
# Site-qualified keys (schema v6). Before v6 the site-level scope used the
# bare key 'web' and site groups used 'spgroup:{groupId}' — both WITHOUT the
# site, so two scanned sites shared (and overwrote) the same rows: the site
# that was scanned last claimed the 'web' object/scope and every group name.
# Every key that identifies a per-site object now carries the site id.
# ---------------------------------------------------------------------------

def site_scope_id(site_id: str) -> str:
    """Object/scope key of a site's root scope: ``web:{site_id}``."""
    return f"web:{site_id}"


def is_site_scope(scope_id: str | None) -> bool:
    """True for the site-level scope of any site (legacy bare 'web' included)."""
    key = str(scope_id or "")
    return key == "web" or key.startswith("web:")


def spgroup_key(site_id: str, group_id) -> str:
    """Principal key of a SharePoint site group: ``spgroup:{site_id}:{groupId}``."""
    return f"spgroup:{site_id}:{group_id}"


# v6 migration helper: the site that owned the legacy shared 'web' scope row
# (whoever was scanned last). Those rows are re-attributed to that site; a
# re-scan of every site restores the complete per-site truth.
_SITE_OF_SCOPE = "(SELECT site_id FROM permission_scopes WHERE scope_id = 'web')"

# Additive migrations applied to EXISTING databases (never rewrite in place).
# Key = target version, value = statements to run when upgrading from (key-1).
MIGRATIONS: dict[int, tuple[str, ...]] = {
    2: (
        "ALTER TABLE role_assignments ADD COLUMN permission_id TEXT",
        "ALTER TABLE permission_scopes ADD COLUMN graph_drive_id TEXT",
        "ALTER TABLE permission_scopes ADD COLUMN graph_item_id TEXT",
    ),
    4: (
        "ALTER TABLE scope_snapshots ADD COLUMN name TEXT",
        "ALTER TABLE scope_snapshots ADD COLUMN notes TEXT",
    ),
    3: (
        """CREATE TABLE IF NOT EXISTS object_removals (
            run_id TEXT NOT NULL,
            removed_at TEXT NOT NULL,
            object_key TEXT NOT NULL,
            object_type TEXT,
            path TEXT,
            name TEXT,
            PRIMARY KEY (run_id, object_key)
        )""",
        "CREATE INDEX IF NOT EXISTS idx_removals_time ON object_removals(removed_at)",
    ),
    5: (
        """CREATE TABLE IF NOT EXISTS protected_zones (
            zone_id INTEGER PRIMARY KEY AUTOINCREMENT,
            site_id TEXT NOT NULL,
            name TEXT NOT NULL,
            folder_path TEXT NOT NULL,
            description TEXT,
            link_policy TEXT NOT NULL DEFAULT 'people',
            max_role TEXT NOT NULL DEFAULT 'write',
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(site_id, folder_path)
        )""",
        """CREATE TABLE IF NOT EXISTS zone_allowlist (
            entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
            zone_id INTEGER NOT NULL,
            principal_key TEXT NOT NULL,
            principal_type TEXT NOT NULL,
            display_name TEXT,
            email TEXT,
            max_role TEXT,
            note TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(zone_id, principal_key)
        )""",
        """CREATE TABLE IF NOT EXISTS compliance_findings (
            finding_id INTEGER PRIMARY KEY AUTOINCREMENT,
            zone_id INTEGER NOT NULL,
            site_id TEXT NOT NULL,
            check_run_id TEXT NOT NULL,
            check_mode TEXT NOT NULL,
            checked_at TEXT NOT NULL,
            finding_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            scope_id TEXT,
            object_path TEXT,
            principal_key TEXT,
            principal_name TEXT,
            principal_email TEXT,
            roles TEXT,
            link_id TEXT,
            link_type TEXT,
            link_scope TEXT,
            detail_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'open',
            resolved_at TEXT
        )""",
        "CREATE INDEX IF NOT EXISTS idx_zones_site ON protected_zones(site_id)",
        "CREATE INDEX IF NOT EXISTS idx_allow_zone ON zone_allowlist(zone_id)",
        "CREATE INDEX IF NOT EXISTS idx_findings_zone ON compliance_findings(zone_id, status)",
        "CREATE INDEX IF NOT EXISTS idx_findings_site ON compliance_findings(site_id, status)",
    ),
    6: (
        # --- Bug 1a: the site-level scope key 'web' was shared by every site.
        # Children first: each needs the old parent row to look up its site.
        f"""UPDATE role_assignments SET scope_id = 'web:' || {_SITE_OF_SCOPE}
            WHERE scope_id = 'web'
              AND EXISTS (SELECT 1 FROM permission_scopes WHERE scope_id = 'web')""",
        f"""UPDATE sharing_links SET scope_id = 'web:' || {_SITE_OF_SCOPE}
            WHERE scope_id = 'web'
              AND EXISTS (SELECT 1 FROM permission_scopes WHERE scope_id = 'web')""",
        f"""UPDATE compliance_findings SET scope_id = 'web:' || {_SITE_OF_SCOPE}
            WHERE scope_id = 'web'
              AND EXISTS (SELECT 1 FROM permission_scopes WHERE scope_id = 'web')""",
        f"""UPDATE audit_log SET scope_id = 'web:' || {_SITE_OF_SCOPE}
            WHERE scope_id = 'web'
              AND EXISTS (SELECT 1 FROM permission_scopes WHERE scope_id = 'web')""",
        """UPDATE objects SET object_key = 'web:' || site_id, scope_id = 'web:' || site_id
           WHERE object_key = 'web'""",
        """UPDATE permission_scopes SET scope_id = 'web:' || site_id
           WHERE scope_id = 'web'""",
        # --- Bug 1b: site-group principal keys gain the site id ---------------
        """UPDATE role_assignments SET principal_key = 'spgroup:' ||
                   (SELECT ps.site_id FROM permission_scopes ps
                    WHERE ps.scope_id = role_assignments.scope_id) || ':' ||
                   substr(principal_key, 9)
           WHERE principal_key LIKE 'spgroup:%' AND principal_key NOT LIKE 'spgroup:%:%'
             AND EXISTS (SELECT 1 FROM permission_scopes ps
                         WHERE ps.scope_id = role_assignments.scope_id)""",
        """UPDATE audit_log SET principal_key = 'spgroup:' ||
                   (SELECT ps.site_id FROM permission_scopes ps
                    WHERE ps.scope_id = audit_log.scope_id) || ':' ||
                   substr(principal_key, 9)
           WHERE principal_key LIKE 'spgroup:%' AND principal_key NOT LIKE 'spgroup:%:%'
             AND EXISTS (SELECT 1 FROM permission_scopes ps
                         WHERE ps.scope_id = audit_log.scope_id)""",
        """UPDATE compliance_findings SET principal_key = 'spgroup:' ||
                   (SELECT z.site_id FROM protected_zones z
                    WHERE z.zone_id = compliance_findings.zone_id) || ':' ||
                   substr(principal_key, 9)
           WHERE principal_key LIKE 'spgroup:%' AND principal_key NOT LIKE 'spgroup:%:%'
             AND EXISTS (SELECT 1 FROM protected_zones z
                         WHERE z.zone_id = compliance_findings.zone_id)""",
        """UPDATE zone_allowlist SET principal_key = 'spgroup:' ||
                   (SELECT z.site_id FROM protected_zones z
                    WHERE z.zone_id = zone_allowlist.zone_id) || ':' ||
                   substr(principal_key, 9)
           WHERE principal_key LIKE 'spgroup:%' AND principal_key NOT LIKE 'spgroup:%:%'
             AND EXISTS (SELECT 1 FROM protected_zones z
                         WHERE z.zone_id = zone_allowlist.zone_id)""",
        # the single shared 'spgroup:{id}' rows were wrong for all but one
        # site; the next scan of each site recreates them per site
        "DELETE FROM principals WHERE principal_type = 'spgroup'",
        # --- audit log: site + op detail (per-site log filter, undo) ---------
        "ALTER TABLE audit_log ADD COLUMN site_id TEXT",
        "ALTER TABLE audit_log ADD COLUMN detail_json TEXT",
        """UPDATE audit_log SET site_id =
                   (SELECT ps.site_id FROM permission_scopes ps
                    WHERE ps.scope_id = audit_log.scope_id)
           WHERE site_id IS NULL""",
        """UPDATE audit_log SET site_id =
                   (SELECT a2.site_id FROM audit_log a2
                    WHERE a2.operation_id = audit_log.operation_id
                      AND a2.site_id IS NOT NULL LIMIT 1)
           WHERE site_id IS NULL""",
        "CREATE INDEX IF NOT EXISTS idx_audit_site ON audit_log(site_id, acted_at)",
        # --- findings history (first seen / last seen / check-run trend) -----
        "ALTER TABLE compliance_findings ADD COLUMN first_seen_at TEXT",
        "ALTER TABLE compliance_findings ADD COLUMN last_seen_at TEXT",
        "ALTER TABLE compliance_findings ADD COLUMN times_seen INTEGER NOT NULL DEFAULT 1",
        "UPDATE compliance_findings SET first_seen_at = checked_at, last_seen_at = checked_at",
        """CREATE TABLE IF NOT EXISTS compliance_check_runs (
            check_run_id TEXT PRIMARY KEY,
            zone_id INTEGER NOT NULL,
            site_id TEXT NOT NULL,
            check_mode TEXT NOT NULL,
            checked_at TEXT NOT NULL,
            findings_count INTEGER NOT NULL DEFAULT 0,
            critical INTEGER NOT NULL DEFAULT 0,
            high INTEGER NOT NULL DEFAULT 0,
            medium INTEGER NOT NULL DEFAULT 0,
            new_findings INTEGER NOT NULL DEFAULT 0,
            resolved_findings INTEGER NOT NULL DEFAULT 0
        )""",
        "CREATE INDEX IF NOT EXISTS idx_check_runs_zone ON compliance_check_runs(zone_id, checked_at)",
    ),
    7: (
        """CREATE TABLE IF NOT EXISTS compliance_seen (
            sig TEXT PRIMARY KEY,
            zone_id INTEGER NOT NULL,
            finding_type TEXT NOT NULL,
            severity TEXT NOT NULL,
            scope_id TEXT,
            principal_key TEXT,
            link_id TEXT,
            first_seen_at TEXT NOT NULL,
            last_seen_at TEXT NOT NULL,
            times_seen INTEGER NOT NULL DEFAULT 1
        )""",
        "CREATE INDEX IF NOT EXISTS idx_seen_zone ON compliance_seen(zone_id)",
    ),
    8: (
        """CREATE TABLE IF NOT EXISTS resolved_links (
            link_id INTEGER PRIMARY KEY AUTOINCREMENT,
            server_relative_path TEXT NOT NULL UNIQUE,
            raw_link TEXT NOT NULL,
            form TEXT NOT NULL,
            host TEXT NOT NULL,
            site_url TEXT NOT NULL,
            site_name TEXT NOT NULL,
            library TEXT,
            library_url TEXT,
            object_name TEXT,
            parent_path TEXT,
            storage_url TEXT NOT NULL,
            item_guid TEXT,
            notes TEXT,
            graph_drive_id TEXT,
            graph_item_id TEXT,
            created_at TEXT NOT NULL
        )""",
        "CREATE INDEX IF NOT EXISTS idx_resolved_links_path ON resolved_links(server_relative_path)",
    ),
}


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open (and create) the governance database with safe pragmas."""
    path = str(db_path)
    if path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def init_schema(conn: sqlite3.Connection) -> dict:
    """Create all tables/indexes on a fresh database; migrate additively otherwise.

    Existing databases are copied next to themselves BEFORE a migration
    (see _backup_before_migration); a migration that fails halfway is rolled
    back entirely. Read-friendly VIEWS are version-independent and are
    ensured on every connect.
    """
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    migrated_from = current
    if current < SCHEMA_VERSION:
        if current > 0:
            _backup_before_migration(conn, current)
        try:
            if current == 0:
                # fresh database: CREATE statements carry the latest columns
                for statement in TABLES.values():
                    conn.execute(statement)
                for statement in INDEXES:
                    conn.execute(statement)
            else:
                # existing database: additive migrations only (never re-create)
                for version in range(current, SCHEMA_VERSION):
                    for statement in MIGRATIONS.get(version + 1, ()):
                        conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        except Exception:
            conn.rollback()      # a half-applied migration must never be committed
            raise
    for view_name, statement in VIEWS.items():
        conn.execute(f"DROP VIEW IF EXISTS {view_name}")
        conn.execute(statement)
    conn.commit()
    return {"schema_version": SCHEMA_VERSION,
            "already_initialized": migrated_from >= SCHEMA_VERSION,
            "migrated_from": migrated_from}


def _backup_before_migration(conn: sqlite3.Connection, current: int):
    """Copy the database file next to itself before an additive migration.

    The governance DB is the single source of truth AND the audit trail; a
    migration that goes wrong must never cost data. Best effort: a failed
    backup (read-only folder, disk full) is reported, not fatal.
    """
    try:
        row = conn.execute("PRAGMA database_list").fetchone()
        path = (row[2] if row else "") or ""
        if not path:
            return None
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        src = Path(path)
        if not src.exists() or src.stat().st_size == 0:
            return None
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        dst = src.with_name(f"{src.name}.backup-v{current}-{stamp}")
        shutil.copy2(src, dst)
        return dst
    except Exception:
        return None


def get_latest_full_runs(conn: sqlite3.Connection,
                         site_id: str | None = None) -> list[str]:
    """Latest scope_full run id PER SITE (the multi-site current-state set).

    With site_id: the latest run of that one site (single-element list).
    Without: the latest run of each scanned site — a row from any of these
    runs is "current" for its own site, which is what per-site queries and
    the pruning policy must use (a global 'latest' would wrongly retire the
    other sites' inventories).
    """
    if site_id:
        row = conn.execute(
            "SELECT run_id FROM scan_runs WHERE scan_mode = 'scope_full' "
            "AND status IN ('success', 'partial') AND site_id = ? "
            "ORDER BY started_at DESC, rowid DESC LIMIT 1",
            (site_id,),
        ).fetchone()
        return [row["run_id"]] if row else []
    return [
        r["run_id"] for r in conn.execute(
            "SELECT run_id FROM scan_runs WHERE scan_mode = 'scope_full' "
            "AND status IN ('success', 'partial') AND rowid IN (SELECT MAX(rowid) FROM scan_runs "
            "WHERE scan_mode = 'scope_full' AND status IN ('success', 'partial') GROUP BY site_id)"
        ).fetchall()
    ]


def get_latest_full_run(conn: sqlite3.Connection,
                        site_id: str | None = None) -> str | None:
    """Public interface: run_id of the latest successful-ish full scan.

    All "current state" queries filter on this run_id, so callers must not
    reimplement the ordering (started_at DESC, rowid DESC = stable even for
    same-second runs).
    """
    runs = get_latest_full_runs(conn, site_id)
    return runs[0] if runs else None


def schema_status(conn: sqlite3.Connection) -> dict:
    """Read-only schema inventory (tables + views row counts + user_version)."""
    tables = {}
    for name in TABLE_NAMES:
        tables[name] = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
    views = {}
    for name in VIEWS:
        views[name] = conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
    return {
        "schema_version": conn.execute("PRAGMA user_version").fetchone()[0],
        "tables": tables,
        "views": views,
    }
