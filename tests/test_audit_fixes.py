"""Regression tests for bug fixes & optimizations across compliance, store, http, and server."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from compliance.engine import check_zone, effective_scopes
from compliance.zones import add_allow_entry, create_zone, delete_zone
from core import http as core_http
from server.app import create_app
from server.state import ScanRegistry
from store.schema import connect, get_latest_full_runs, init_schema, site_scope_id


class ComplianceAndSchemaFixesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = connect(":memory:")
        init_schema(self.conn)
        self.conn.execute(
            "INSERT INTO scan_runs(run_id, scan_mode, site_id, site_url, status, started_at) "
            "VALUES ('run1', 'scope_full', 'site-a', '/sites/A', "
            "'success', '2026-12-20T01:00:00Z')"
        )
        self.conn.execute(
            "INSERT INTO objects(object_key, site_id, object_type, path, name, parent_path, "
            "unique_flag, scope_id, first_seen_run_id, last_seen_run_id) VALUES "
            "('web:site-a', 'site-a', 'site', '/sites/A', 'A', NULL, 1, 'web:site-a', 'run1', 'run1'),"
            "('item:L:1', 'site-a', 'folder', '/sites/A/Docs/Proj_A', 'Proj_A', '/sites/A/Docs', 1, 'item:L:1', 'run1', 'run1'),"
            "('item:L:2', 'site-a', 'folder', '/sites/A/Docs/Proj1A', 'Proj1A', '/sites/A/Docs', 1, 'item:L:2', 'run1', 'run1'),"
            "('item:L:3', 'site-a', 'folder', '/sites/A/Docs/Proj_A/sub', 'sub', '/sites/A/Docs/Proj_A', 1, 'item:L:3', 'run1', 'run1'),"
            "('item:L:4', 'site-a', 'folder', '/sites/A/Docs/Proj', 'Proj', '/sites/A/Docs', 1, 'item:L:4', 'run1', 'run1'),"
            "('item:L:5', 'site-a', 'folder', '/sites/A/Docs/Proj2', 'Proj2', '/sites/A/Docs', 1, 'item:L:5', 'run1', 'run1')"
        )
        self.conn.execute(
            "INSERT INTO permission_scopes(scope_id, site_id, scope_type, root_path, "
            "inheriting_count, status, first_seen_run_id, last_seen_run_id) VALUES "
            "('web:site-a', 'site-a', 'site', '/sites/A', 0, 'active', 'run1', 'run1'),"
            "('item:L:1', 'site-a', 'folder', '/sites/A/Docs/Proj_A', 1, 'active', 'run1', 'run1'),"
            "('item:L:2', 'site-a', 'folder', '/sites/A/Docs/Proj1A', 0, 'active', 'run1', 'run1'),"
            "('item:L:3', 'site-a', 'folder', '/sites/A/Docs/Proj_A/sub', 0, 'active', 'run1', 'run1'),"
            "('item:L:4', 'site-a', 'folder', '/sites/A/Docs/Proj', 0, 'active', 'run1', 'run1'),"
            "('item:L:5', 'site-a', 'folder', '/sites/A/Docs/Proj2', 0, 'active', 'run1', 'run1')"
        )
        self.conn.commit()

    def tearDown(self) -> None:
        self.conn.close()

    def test_effective_scopes_escapes_sql_like_wildcards(self) -> None:
        scopes, root = effective_scopes(self.conn, "site-a", "/sites/A/Docs/Proj_A")
        self.assertIsNotNone(root)
        self.assertIn("item:L:1", scopes)
        self.assertIn("item:L:3", scopes)
        self.assertNotIn("item:L:2", scopes)

    def test_allowlist_user_key_is_always_lowercased(self) -> None:
        zone = create_zone(self.conn, "site-a", "ProjA", "/sites/A/Docs/Proj_A")
        entry = add_allow_entry(self.conn, zone["zone_id"], "user:Alice@Example.COM", "user")
        self.assertEqual(entry["principal_key"], "user:alice@example.com")

    def test_delete_zone_cleans_seen_and_check_runs(self) -> None:
        zone = create_zone(self.conn, "site-a", "ProjA", "/sites/A/Docs/Proj_A")
        self.conn.execute(
            "INSERT INTO role_assignments(scope_id, principal_key, roles, "
            "first_seen_run_id, last_seen_run_id) VALUES "
            "('item:L:1', 'user:outsider@example.com', 'write', 'run1', 'run1')"
        )
        self.conn.commit()
        check_zone(self.conn, zone["zone_id"], mode="baseline")
        self.assertGreater(
            self.conn.execute("SELECT COUNT(*) FROM compliance_check_runs WHERE zone_id = ?",
                              (zone["zone_id"],)).fetchone()[0], 0
        )
        self.assertGreater(
            self.conn.execute("SELECT COUNT(*) FROM compliance_seen WHERE zone_id = ?",
                              (zone["zone_id"],)).fetchone()[0], 0
        )
        delete_zone(self.conn, zone["zone_id"])
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM compliance_check_runs WHERE zone_id = ?",
                              (zone["zone_id"],)).fetchone()[0], 0
        )
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM compliance_seen WHERE zone_id = ?",
                              (zone["zone_id"],)).fetchone()[0], 0
        )

    def test_v_granted_folders_respects_slash_boundary(self) -> None:
        create_zone(self.conn, "site-a", "ProjZone", "/sites/A/Docs/Proj")
        rows = {
            r["object_key"]: r["zone_names"]
            for r in self.conn.execute("SELECT object_key, zone_names FROM v_granted_folders")
        }
        self.assertEqual(rows["item:L:4"], "ProjZone")
        self.assertIsNone(rows["item:L:5"])

    def test_failed_scan_does_not_shadow_latest_full_run(self) -> None:
        self.conn.execute(
            "INSERT INTO scan_runs(run_id, scan_mode, site_id, site_url, status, started_at) "
            "VALUES ('run2', 'scope_full', 'site-a', '/sites/A', "
            "'failed', '2026-12-21T01:00:00Z')"
        )
        self.conn.commit()
        self.assertEqual(get_latest_full_runs(self.conn, "site-a"), ["run1"])
        view_runs = [r["run_id"] for r in self.conn.execute("SELECT run_id FROM v_latest_runs")]
        self.assertEqual(view_runs, ["run1"])


class HttpAndServerFixesTest(unittest.TestCase):
    def test_pages_raises_instead_of_silently_truncating(self) -> None:
        class DummyClient(core_http.ScHttpClient):
            def __init__(self) -> None:
                pass

            def request(self, method: str, url: str, **kwargs):
                return {"value": [1], "@odata.nextLink": url + "&next=1"}

        client = DummyClient()
        with patch.object(core_http, "MAX_PAGES", 2):
            with self.assertRaises(core_http.RequestError):
                list(client.pages(core_http.GRAPH_BATCH_URL + "?p=1"))

    def test_scan_registry_generates_unique_run_ids_in_same_second(self) -> None:
        reg = ScanRegistry()
        j1 = reg.start("/sites/A")
        j1.finish("success", {})
        j2 = reg.start("/sites/A")
        self.assertNotEqual(j1.run_id, j2.run_id)
        self.assertEqual(len(reg.list_jobs()), 2)

    def test_overview_filters_groups_count_and_last_scan_time_by_site(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "gov.sqlite3"
            conn = connect(db)
            init_schema(conn)
            conn.execute(
                "INSERT INTO scan_runs(run_id, scan_mode, site_id, site_url, status, started_at) VALUES "
                "('r1', 'scope_full', 'site-a', '/sites/A', 'success', '2026-12-20T01:00:00Z'),"
                "('r2', 'scope_full', 'site-b', '/sites/B', 'success', '2026-12-22T01:00:00Z')"
            )
            conn.execute(
                "INSERT INTO site_groups(site_id, group_id, group_name, first_seen_run_id, last_seen_run_id) VALUES "
                "('site-a', 3, 'A Owners', 'r1', 'r1'),"
                "('site-b', 3, 'B Owners', 'r2', 'r2'),"
                "('site-b', 4, 'B Members', 'r2', 'r2')"
            )
            conn.execute(
                "INSERT INTO permission_scopes(scope_id, site_id, scope_type, root_path, "
                "inheriting_count, status, first_seen_run_id, last_seen_run_id) VALUES "
                "(?, 'site-a', 'site', '/sites/A', 0, 'active', 'r1', 'r1'),"
                "(?, 'site-b', 'site', '/sites/B', 0, 'active', 'r2', 'r2')",
                (site_scope_id("site-a"), site_scope_id("site-b")),
            )
            conn.commit()
            conn.close()

            client = TestClient(create_app(db))
            res_a = client.get("/api/overview", params={"site": "site-a"})
            self.assertEqual(res_a.status_code, 200)
            body_a = res_a.json()
            self.assertEqual(body_a["groups_count"], 1)
            self.assertEqual(body_a["last_scan_time"], "2026-12-20T01:00:00Z")

            res_all = client.get("/api/overview")
            self.assertEqual(res_all.status_code, 200)
            self.assertEqual(res_all.json()["groups_count"], 3)


class SpecialCharPathEncodingTest(unittest.TestCase):
    def test_graph_path_lookup_encodes_ampersand_and_parens(self) -> None:
        from scan.expansion import _path_lookup

        seen_urls: list[str] = []

        class StubClient:
            def get_json(self, url: str):
                seen_urls.append(url)
                return {"id": "item-123"}

        root = "/sites/BPHERDEEngineering/Shared Documents"
        p1 = root + "/General/06_Waffle&Cell Design/01_Waffle"
        p2 = root + "/General/02_NPD/62/C62(L)-EZ"

        self.assertEqual(_path_lookup(StubClient(), "drv1", root, p1), "item-123")
        self.assertEqual(_path_lookup(StubClient(), "drv1", root, p2), "item-123")
        self.assertIn("06_Waffle%26Cell%20Design/01_Waffle:?$select=id", seen_urls[0])
        self.assertIn("C62%28L%29-EZ:?$select=id", seen_urls[1])

    def test_collect_zone_state_objects_count_escapes_underscore(self) -> None:
        from compliance.engine import collect_zone_state

        conn = connect(":memory:")
        init_schema(conn)
        try:
            conn.execute(
                "INSERT INTO scan_runs(run_id, scan_mode, site_id, site_url, status, started_at) "
                "VALUES ('r1', 'scope_full', 's1', '/sites/S1', 'success', '2026-12-20T01:00:00Z')"
            )
            conn.execute(
                "INSERT INTO objects(object_key, site_id, object_type, path, name, parent_path, "
                "unique_flag, scope_id, first_seen_run_id, last_seen_run_id) VALUES "
                "('item:L:1', 's1', 'folder', '/sites/S1/Docs/06_Waffle&Cell', '06_Waffle&Cell', '/sites/S1/Docs', 1, 'item:L:1', 'r1', 'r1'),"
                "('item:L:2', 's1', 'file', '/sites/S1/Docs/06_Waffle&Cell/a.xlsx', 'a.xlsx', '/sites/S1/Docs/06_Waffle&Cell', 0, NULL, 'r1', 'r1'),"
                "('item:L:3', 's1', 'file', '/sites/S1/Docs/06XWaffle&Cell/b.xlsx', 'b.xlsx', '/sites/S1/Docs/06XWaffle&Cell', 0, NULL, 'r1', 'r1')"
            )
            conn.commit()
            zone = create_zone(conn, "s1", "Waffle", "/sites/S1/Docs/06_Waffle&Cell")
            _, obj_count, _ = collect_zone_state(conn, zone, ["r1"], mode="baseline")
            self.assertEqual(obj_count, 2)
        finally:
            conn.close()

    def test_remove_group_member_escapes_odata_single_quote(self) -> None:
        from remediate.apply import _execute_operation

        called: list[str] = []

        class StubClient:
            def post_json(self, url: str, body=None, **kwargs):
                called.append(url)
                return {}

        op = {
            "op": "remove_site_group_member",
            "group_id": 5,
            "group": "Members",
            "member_login": "i:0#.f|membership|o'connor@example.com",
        }
        status, _ = _execute_operation(op, StubClient(), "/sites/S1", lambda: {"X-RequestDigest": "d"})
        self.assertEqual(status, 200)
        self.assertIn("o%27%27connor%40example.com", called[0])

    def test_search_files_and_list_folders_escape_underscore(self) -> None:
        from query.files import list_folders, search_files

        conn = connect(":memory:")
        init_schema(conn)
        try:
            conn.execute(
                "INSERT INTO scan_runs(run_id, scan_mode, site_id, site_url, status, started_at) "
                "VALUES ('r1', 'scope_full', 's1', '/sites/S1', 'success', '2026-12-20T01:00:00Z')"
            )
            conn.execute(
                "INSERT INTO objects(object_key, site_id, object_type, path, name, parent_path, "
                "unique_flag, scope_id, first_seen_run_id, last_seen_run_id) VALUES "
                "('item:L:1', 's1', 'folder', '/sites/S1/Docs/06_Waffle&Cell', '06_Waffle&Cell', '/sites/S1/Docs', 1, 'item:L:1', 'r1', 'r1'),"
                "('item:L:2', 's1', 'folder', '/sites/S1/Docs/06XWaffle&Cell', '06XWaffle&Cell', '/sites/S1/Docs', 1, 'item:L:2', 'r1', 'r1')"
            )
            conn.commit()
            self.assertEqual(len(search_files(conn, "06_Waffle&Cell", site_id="s1")), 1)
            self.assertEqual(len(list_folders(conn, keyword="06_Waffle&Cell", site_id="s1")), 1)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
