"""v22.0 — multi-site isolation (Bug 1) and the v6 migration.

Regression for the defects reproduced while planning phase 2:

  * the site-level scope used the bare key 'web' for EVERY site, so the site
    scanned last overwrote the other sites' root object/scope: their
    permission tree lost its root, their site-level grants vanished, a
    site-root whitelist zone failed with "区域路径在底账中不存在";
  * site groups were keyed 'spgroup:{groupId}' without the site (Owners is 3
    on many sites), so the group name shown for one site belonged to another;
  * /api/groups bucketed members by group_id only.

FakeClient2 scans a SECOND site (TS2 / WEB2) through the same canned routes:
URLs are mapped TS2->TS before route matching, responses TS->TS2 afterwards,
so list GUIDs and web ids differ per site exactly like a real tenant.
"""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from compliance.engine import check_zone, effective_scopes
from compliance.zones import create_zone
from query.offboarding import principal_grants
from query.tree import build_exception_tree
from scan.scanner import run_scan
from server.app import create_app
from store.schema import TABLES, INDEXES, connect, init_schema
from tests.legacy_ddl import (AUDIT_LOG_V5, COMPLIANCE_FINDINGS_V5,
                              TABLES_ADDED_IN_V6)
from tests.test_m1_scanner import FakeClient


class FakeClient2(FakeClient):
    """The same tenant fixture, as a second site (TS2 / WEB2 / LIB2)."""

    FWD = [("/sites/TS", "/sites/TS2"), ("LIB1", "LIB2"),
           ("WEB1", "WEB2"), ("TS Owners", "TS2 Owners")]

    def get_json(self, url, **kwargs):
        back = url
        for old, new in self.FWD:
            back = back.replace(new, old)
        body = super().get_json(back, **kwargs)
        text = json.dumps(body)
        for old, new in self.FWD:
            text = text.replace(old, new)
        return json.loads(text)

    def pages(self, url, **kwargs):
        yield self.get_json(url, **kwargs)


SITE1 = "https://danfoss.sharepoint.com/sites/TS"
SITE2 = "https://danfoss.sharepoint.com/sites/TS2"


class MultiSiteIsolationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "governance.sqlite3")
        run_scan(SITE1, cls.db_path, client=FakeClient())
        run_scan(SITE2, cls.db_path, client=FakeClient2())
        cls.conn = connect(cls.db_path)
        cls.client = TestClient(create_app(cls.db_path, SITE1))

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        cls.tmp.cleanup()

    def test_each_site_keeps_its_own_root_object_and_scope(self):
        sites = [tuple(r) for r in self.conn.execute(
            "SELECT object_key, site_id, path FROM objects "
            "WHERE object_type = 'site' ORDER BY site_id")]
        self.assertEqual(sites, [("web:WEB1", "WEB1", "/sites/TS"),
                                 ("web:WEB2", "WEB2", "/sites/TS2")])
        scopes = {r["scope_id"]: r["site_id"] for r in self.conn.execute(
            "SELECT scope_id, site_id FROM permission_scopes WHERE scope_type = 'site'")}
        self.assertEqual(scopes, {"web:WEB1": "WEB1", "web:WEB2": "WEB2"})

    def test_permission_tree_keeps_the_site_root_for_both_sites(self):
        for site, key in (("WEB1", "web:WEB1"), ("WEB2", "web:WEB2")):
            tree = build_exception_tree(self.conn, site)
            self.assertEqual([r["key"] for r in tree["roots"]], [key])
            self.assertEqual(tree["roots"][0]["type"], "site")

    def test_site_root_zone_resolves_and_checks_on_both_sites(self):
        for site, path, name in (("WEB1", "/sites/TS", "root-1"),
                                 ("WEB2", "/sites/TS2", "root-2")):
            keys, root = effective_scopes(self.conn, site, path)
            # the site-root scope comes first, then the unique objects below it
            lib = "LIB2" if site == "WEB2" else "LIB1"
            self.assertEqual(keys[0], f"web:{site}")       # site root first
            self.assertEqual(set(keys), {f"web:{site}", f"list:{lib}", f"item:{lib}:1"})
            self.assertIsNotNone(root)
            zone = create_zone(self.conn, site, name, path)
            report = check_zone(self.conn, zone["zone_id"])
            self.assertEqual(report["scopes_checked"], 3)
            # the site scope's own reader grant + organization link are found
            self.assertGreaterEqual(report["by_type"].get("extra_principal"), 1)
            self.assertGreaterEqual(report["by_type"].get("disallowed_link"), 1)

    def test_site_groups_are_keyed_and_named_per_site(self):
        names = {r["principal_key"]: r["display_name"] for r in self.conn.execute(
            "SELECT principal_key, display_name FROM principals "
            "WHERE principal_type = 'spgroup'")}
        self.assertEqual(names, {"spgroup:WEB1:3": "TS Owners",
                                 "spgroup:WEB2:3": "TS2 Owners"})
        owners1 = principal_grants(self.conn, "spgroup:WEB1:3", site_id="WEB1")
        owners2 = principal_grants(self.conn, "spgroup:WEB2:3", site_id="WEB2")
        self.assertEqual(owners1["principal"]["display_name"], "TS Owners")
        self.assertEqual(owners2["principal"]["display_name"], "TS2 Owners")
        self.assertEqual(owners1["group_member_count"], 1)
        self.assertEqual(owners2["group_member_count"], 1)
        # the legacy short form still resolves (qualified by the site filter)
        short = principal_grants(self.conn, "spgroup:3", site_id="WEB2")
        self.assertEqual(short["principal"]["principal_key"], "spgroup:WEB2:3")
        self.assertEqual(short["principal"]["display_name"], "TS2 Owners")

    def test_site_level_grants_of_site1_survive_scanning_site2(self):
        # the grant rows of the FIRST scanned site must still be current
        keys = {r["principal_key"] for r in self.conn.execute(
            "SELECT ra.principal_key FROM role_assignments ra "
            "WHERE ra.scope_id = 'web:WEB1' AND ra.last_seen_run_id IN "
            "  (SELECT run_id FROM scan_runs WHERE site_id = 'WEB1' "
            "   AND scan_mode = 'scope_full')")}
        self.assertEqual(keys, {"user:reader@danfoss.com"})   # the site-level grant

    def test_live_zone_check_does_not_blank_the_dashboard(self):
        """Bug 2: a live check wrote a scan_runs row and overview() picked the
        newest row regardless of scan_mode — the dashboard went blank."""
        r0 = self.client.get("/api/overview", params={"site": "WEB1"}).json()
        self.assertEqual(r0["last_run"]["objects"]["total"], 6)
        zone = create_zone(self.conn, "WEB1", "trigger", "/sites/TS/Docs/sub")
        from compliance.engine import check_zone
        check_zone(self.conn, zone["zone_id"], mode="live")
        r1 = self.client.get("/api/overview", params={"site": "WEB1"}).json()
        self.assertEqual(r1["last_run"]["run_id"], r0["last_run"]["run_id"])
        self.assertEqual(r1["last_run"]["objects"]["total"], 6)
        self.assertIsNotNone(r1["last_run"]["inheritance_rate"])
        self.assertIsNotNone(r1["last_run"]["stage_seconds"])

    def test_site_filtering_of_history_timeline_audit(self):
        # history: one run per site; the site filter selects exactly one
        self.assertEqual(len(self.client.get("/api/history").json()["runs"]), 2)
        runs1 = self.client.get("/api/history", params={"site": "WEB1"}).json()["runs"]
        self.assertEqual(len(runs1), 1)
        self.assertEqual(runs1[0]["status"], "success")
        # timeline: runs + removals both carry the site filter
        self.assertEqual(len(self.client.get("/api/timeline").json()["runs"]), 2)
        tl = self.client.get("/api/timeline", params={"site": "WEB2"}).json()
        self.assertEqual(len(tl["runs"]), 1)
        self.assertIsInstance(tl["removals"], list)
        # audit rows carry site_id after the v6 migration backfill
        self.client.post("/api/apply", json={"plan": {
            "operation_id": "op-site-test", "target_email": "zone:t",
            "operations": []}, "confirm": False})
        self.assertIsInstance(
            self.client.get("/api/audit").json()["entries"], list)

    def test_groups_endpoint_does_not_mix_members_across_sites(self):
        data = self.client.get("/api/groups").json()
        owners = {g["group_name"]: g for g in data["groups"]}
        self.assertEqual(set(owners), {"TS Owners", "TS2 Owners"})
        self.assertEqual(owners["TS Owners"]["site_id"], "WEB1")
        self.assertEqual(owners["TS2 Owners"]["site_id"], "WEB2")
        for group in owners.values():
            # one member each — not two (the old group_id-only bucketing
            # attached both sites' members to both groups)
            self.assertEqual(group["member_count"], 1)
            self.assertEqual(len(group["members"]), 1)
        only2 = self.client.get("/api/groups", params={"site": "WEB2"}).json()
        self.assertEqual([g["group_name"] for g in only2["groups"]], ["TS2 Owners"])


class MigrationV6Test(unittest.TestCase):
    """A real v5 database (legacy keys) upgrades in place and is backed up first."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.db_path = str(self.dir / "governance.sqlite3")
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        legacy = {"audit_log": AUDIT_LOG_V5,
                  "compliance_findings": COMPLIANCE_FINDINGS_V5}
        for name, ddl in TABLES.items():
            if name not in TABLES_ADDED_IN_V6:
                conn.execute(legacy.get(name, ddl))
        for ddl in INDEXES:
            if not any(skip in ddl for skip in ("compliance_check_runs", "idx_audit_site")):
                conn.execute(ddl)
        # --- v5 data shaped like the corrupted production state -------------
        conn.executescript("""
            INSERT INTO scan_runs(run_id, scan_mode, site_id, site_url, status, started_at)
                VALUES ('r1', 'scope_full', 'WEB1', 'https://x/sites/TS',  'success', '2026-12-01T00:00:00+00:00'),
                       ('r2', 'scope_full', 'WEB2', 'https://x/sites/TS2', 'success', '2026-12-02T00:00:00+00:00');
            -- the ONE shared 'web' object: first site's id, last site's path
            INSERT INTO objects(object_key, site_id, object_type, path, unique_flag, scope_id,
                                first_seen_run_id, last_seen_run_id)
                VALUES ('web', 'WEB1', 'site', '/sites/TS2', 1, 'web', 'r1', 'r2');
            INSERT INTO permission_scopes(scope_id, site_id, scope_type, root_path,
                                          first_seen_run_id, last_seen_run_id)
                VALUES ('web', 'WEB1', 'site', '/sites/TS2', 'r1', 'r2'),
                       ('list:L1', 'WEB1', 'library', '/sites/TS/Docs', 'r1', 'r1');
            INSERT INTO role_assignments(scope_id, principal_key, roles, first_seen_run_id, last_seen_run_id)
                VALUES ('web', 'spgroup:3', 'owner', 'r1', 'r2'),
                       ('list:L1', 'spgroup:3', 'write', 'r1', 'r1'),
                       ('list:L1', 'user:a@x.com', 'read', 'r1', 'r1');
            INSERT INTO sharing_links(scope_id, link_id, link_type, link_scope, first_seen_run_id, last_seen_run_id)
                VALUES ('web', 'p3', 'view', 'organization', 'r1', 'r2');
            INSERT INTO principals(principal_key, principal_type, display_name, first_seen_run_id, last_seen_run_id)
                VALUES ('spgroup:3', 'spgroup', 'TS2 Owners', 'r1', 'r2'),
                       ('user:a@x.com', 'user', 'A', 'r1', 'r1');
            INSERT INTO protected_zones(zone_id, site_id, name, folder_path, created_at, updated_at)
                VALUES (1, 'WEB1', 'z', '/sites/TS/Docs', 'c', 'u');
            INSERT INTO zone_allowlist(zone_id, principal_key, principal_type, created_at)
                VALUES (1, 'spgroup:3', 'spgroup', 'c');
            INSERT INTO compliance_findings(zone_id, site_id, check_run_id, check_mode, checked_at,
                                            finding_type, severity, scope_id, principal_key)
                VALUES (1, 'WEB1', 'baseline:r1', 'baseline', '2026-12-01T00:00:00+00:00',
                        'extra_principal', 'high', 'list:L1', 'spgroup:3');
            INSERT INTO audit_log(operation_id, acted_at, target_email, action_type, dry_run,
                                  scope_id, principal_key, result)
                VALUES ('op1', '2026-12-01T00:00:00+00:00', 'a@x.com', 'delete_role_assignment', 0,
                        'list:L1', 'user:a@x.com', 'ok'),
                       ('op1', '2026-12-01T00:00:01+00:00', 'a@x.com', 'remove_site_group_member', 0,
                        NULL, 'user:a@x.com', 'ok');
            PRAGMA user_version = 5;
        """)
        conn.commit()
        conn.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_upgrade_rekeys_and_backs_up(self):
        conn = connect(self.db_path)
        try:
            result = init_schema(conn)
            self.assertEqual((result["schema_version"], result["migrated_from"]), (8, 5))
            q = lambda sql: [tuple(r) for r in conn.execute(sql).fetchall()]

            self.assertEqual(q("SELECT object_key, scope_id FROM objects WHERE object_type = 'site'"),
                             [("web:WEB1", "web:WEB1")])
            self.assertEqual(q("SELECT scope_id FROM permission_scopes WHERE scope_type = 'site'"),
                             [("web:WEB1",)])
            # children follow their scope; site groups gain the scope's site
            self.assertEqual(q("SELECT scope_id, principal_key FROM role_assignments ORDER BY 1, 2"),
                             [("list:L1", "spgroup:WEB1:3"), ("list:L1", "user:a@x.com"),
                              ("web:WEB1", "spgroup:WEB1:3")])
            self.assertEqual(q("SELECT scope_id FROM sharing_links"), [("web:WEB1",)])
            # the shared, wrong group row is dropped; scans recreate it per site
            self.assertEqual(q("SELECT principal_key FROM principals WHERE principal_type = 'spgroup'"), [])
            # user-managed data is re-keyed through its zone's site
            self.assertEqual(q("SELECT principal_key FROM zone_allowlist"), [("spgroup:WEB1:3",)])
            self.assertEqual(q("SELECT scope_id, principal_key, first_seen_at, last_seen_at, times_seen "
                               "FROM compliance_findings"),
                             [("list:L1", "spgroup:WEB1:3",
                               "2026-12-01T00:00:00+00:00", "2026-12-01T00:00:00+00:00", 1)])
            # audit rows learn their site: from the scope, or from the operation
            self.assertEqual(q("SELECT action_type, site_id FROM audit_log ORDER BY action_id"),
                             [("delete_role_assignment", "WEB1"),
                              ("remove_site_group_member", "WEB1")])
            cols = {r[1] for r in conn.execute("PRAGMA table_info(audit_log)")}
            self.assertTrue({"site_id", "detail_json"} <= cols)
            self.assertEqual(q("SELECT COUNT(*) FROM compliance_check_runs"), [(0,)])
            self.assertEqual(q("SELECT COUNT(*) FROM compliance_seen"), [(0,)])
        finally:
            conn.close()
        backups = list(self.dir.glob("governance.sqlite3.backup-v5-*"))
        self.assertEqual(len(backups), 1, "the pre-migration backup must exist")
        # the backup still holds the legacy state
        old = sqlite3.connect(backups[0])
        try:
            self.assertEqual(old.execute("PRAGMA user_version").fetchone()[0], 5)
            self.assertEqual(old.execute(
                "SELECT object_key FROM objects WHERE object_type = 'site'").fetchone()[0], "web")
        finally:
            old.close()
        # a second init is a no-op (version reached, nothing re-applied)
        conn = connect(self.db_path)
        try:
            self.assertTrue(init_schema(conn)["already_initialized"])
            self.assertEqual([tuple(r) for r in conn.execute(
                "SELECT scope_id, principal_key FROM role_assignments ORDER BY 1, 2")],
                             [("list:L1", "spgroup:WEB1:3"), ("list:L1", "user:a@x.com"),
                              ("web:WEB1", "spgroup:WEB1:3")])
        finally:
            conn.close()
            self.assertEqual(len(list(self.dir.glob("*.backup-v5-*"))), 1)


if __name__ == "__main__":
    unittest.main()
