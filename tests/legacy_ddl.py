"""Pre-v6 table definitions used to build realistic legacy-database fixtures.

Migration tests fabricate OLD databases. Tables whose shape changed in a
later migration must be created with the OLD columns, otherwise the ALTER
statements of that migration fail with "duplicate column".
"""

AUDIT_LOG_V5 = """
    CREATE TABLE audit_log (
        action_id INTEGER PRIMARY KEY AUTOINCREMENT,
        operation_id TEXT NOT NULL,
        acted_at TEXT NOT NULL,
        target_email TEXT NOT NULL,
        action_type TEXT NOT NULL,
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
        result TEXT NOT NULL,
        error TEXT
    )
"""

COMPLIANCE_FINDINGS_V5 = """
    CREATE TABLE compliance_findings (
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
    )
"""

# tables that did not exist before v6
TABLES_ADDED_IN_V6 = ("compliance_check_runs",)
