"""v21.0 — exception permission tree + read-friendly database views.

All offline against the FakeClient baseline:
  web (unique, reader+org-link) -> Docs library (unique, TS Owners)
    -> sub folder (unique, writer + users-link a/b) -> f4 (inheriting)
  f1/f2 inherit from the library.
"""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cli import main as cli_main
from compliance.zones import create_zone
from query.tree import build_exception_tree
from scan.scanner import run_scan
from store.schema import VIEWS, connect, init_schema, schema_status
from tests.test_m1_scanner import FakeClient

ZONE_PATH = "/sites/TS/Docs/sub"


class TreeViewsTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", cls.db_path,
                 client=FakeClient())
        cls.conn = connect(cls.db_path)
        init_schema(cls.conn)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        cls.tmp.cleanup()


class TreeTest(TreeViewsTestBase):
    def setUp(self):
        self.conn.execute("DELETE FROM compliance_findings")
        self.conn.execute("DELETE FROM zone_allowlist")
        self.conn.execute("DELETE FROM protected_zones")
        self.conn.commit()

    def tree(self):
        return build_exception_tree(self.conn, "WEB1")

    def test_structure_containers_and_unique_files_only(self):
        tree = self.tree()
        self.assertEqual(tree["site_id"], "WEB1")
        # roots: only the site node
        self.assertEqual(len(tree["roots"]), 1)
        root = tree["roots"][0]
        self.assertEqual(root["key"], "web:WEB1")
        self.assertTrue(root["unique"])
        # web -> Docs library -> sub folder
        self.assertEqual([c["name"] for c in root["children"]], ["Docs"])
        lib = root["children"][0]
        self.assertEqual(lib["key"], "list:LIB1")
        self.assertEqual([c["name"] for c in lib["children"]], ["sub"])
        sub = lib["children"][0]
        self.assertEqual(sub["key"], "item:LIB1:1")
        # inheriting files (f1/f2/f4) are NOT tree nodes
        self.assertEqual(sub["children"], [])
        self.assertEqual(tree["stats"]["unique_objects"], 3)
        self.assertEqual(tree["stats"]["unique_files"], 0)

    def test_badges(self):
        tree = self.tree()
        root = tree["roots"][0]
        # web: reader grant + org link
        self.assertEqual(root["grants"], 1)
        self.assertEqual(root["links"], 1)
        self.assertEqual(root["anonymous_links"], 0)
        self.assertEqual(root["covered"], 0)
        lib = root["children"][0]
        self.assertEqual(lib["grants"], 1)          # TS Owners (spgroup)
        self.assertEqual(lib["links"], 0)
        self.assertEqual(lib["covered"], 2)         # f1 + f2 inherit from lib
        sub = lib["children"][0]
        self.assertEqual(sub["grants"], 1)          # writer
        self.assertEqual(sub["links"], 1)           # users link p5
        self.assertEqual(sub["covered"], 1)         # f4

    def test_zone_marking(self):
        zone = create_zone(self.conn, "WEB1", "Tech", ZONE_PATH)
        tree = self.tree()
        root = tree["roots"][0]
        lib = root["children"][0]
        sub = lib["children"][0]
        self.assertIsNone(root["zone"])
        self.assertIsNone(lib["zone"])
        self.assertEqual(sub["zone"], zone["name"])
        self.assertEqual(tree["stats"]["zones"], 1)

    def test_timeline_api_carries_status_and_run_id(self):
        from fastapi.testclient import TestClient
        from server.app import create_app
        client = TestClient(create_app(self.db_path, "https://danfoss.sharepoint.com/sites/TS"))
        data = client.get("/api/timeline").json()
        self.assertGreaterEqual(len(data["runs"]), 1)
        self.assertIn("status", data["runs"][0])
        self.assertIsInstance(data["removals"], list)
        # every removal row exposes run_id for the 来源扫描 column
        for row in data["removals"]:
            self.assertIn("run_id", row)

    def test_unknown_site_raises(self):
        with self.assertRaises(ValueError):
            build_exception_tree(self.conn, "WEB-UNKNOWN")

    def test_api_endpoint(self):
        from fastapi.testclient import TestClient
        from server.app import create_app
        app = create_app(self.db_path, "https://danfoss.sharepoint.com/sites/TS")
        client = TestClient(app)
        r = client.get("/api/tree", params={"site": "WEB1"})
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["roots"][0]["key"], "web:WEB1")
        r = client.get("/api/tree", params={"site": "NOPE"})
        self.assertEqual(r.status_code, 400)


class ViewsTest(TreeViewsTestBase):
    def test_views_created_and_listed(self):
        names = {r[0] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='view'")}
        self.assertTrue(set(VIEWS) <= names)
        status = schema_status(self.conn)
        self.assertIn("views", status)
        self.assertIn("v_members", status["views"])

    def test_v_members_group_and_direct(self):
        rows = {(r["principal_key"], r["site_id"]): r for r in self.conn.execute(
            "SELECT * FROM v_members")}
        yong = rows[("user:yong.hu@danfoss.com", "WEB1")]
        self.assertEqual(yong["group_count"], 1)
        self.assertEqual(yong["groups"], "TS Owners")
        self.assertEqual(yong["direct_grants"], 0)
        writer = rows[("user:writer@danfoss.com", "WEB1")]
        self.assertEqual(writer["group_count"], 0)
        self.assertEqual(writer["direct_grants"], 1)

    def test_v_granted_folders_and_details(self):
        rows = {r["object_key"]: r for r in self.conn.execute(
            "SELECT * FROM v_granted_folders")}
        sub = rows["item:LIB1:1"]
        self.assertEqual(sub["grant_count"], 1)
        self.assertEqual(sub["link_count"], 1)
        self.assertEqual(sub["inheriting_count"], 1)
        self.assertEqual(sub["object_type"], "folder")
        self.assertIsNone(sub["zone_names"])
        # whitelist zone shows up in the view
        zone = create_zone(self.conn, "WEB1", "Tech", ZONE_PATH)
        sub = {r["object_key"]: r for r in self.conn.execute(
            "SELECT * FROM v_granted_folders")}["item:LIB1:1"]
        self.assertEqual(sub["zone_names"], zone["name"])
        # grant details
        details = {(d["scope_id"], d["principal_key"]): d for d in self.conn.execute(
            "SELECT * FROM v_grant_details")}
        self.assertIn(("item:LIB1:1", "user:writer@danfoss.com"), details)
        self.assertEqual(details[("item:LIB1:1", "user:writer@danfoss.com")]["roles"], "write")

    def test_v_groups(self):
        rows = {r["group_id"]: r for r in self.conn.execute(
            "SELECT * FROM v_groups")}
        self.assertEqual(rows[3]["group_name"], "TS Owners")
        self.assertEqual(rows[3]["member_count"], 1)

    def test_cli_db_views_and_export(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli_main(["db", "views", "--db", self.db_path]), 0)
            self.assertIn("v_members", buf.getvalue())
            csv_path = Path(self.tmp.name) / "members.csv"
            self.assertEqual(cli_main(["db", "export", "--view", "v_members",
                                       "--csv", str(csv_path),
                                       "--db", self.db_path]), 0)
        text = csv_path.read_text(encoding="utf-8-sig")
        self.assertIn("principal_key", text)
        self.assertIn("yong.hu@danfoss.com", text)
        self.assertIn("writer@danfoss.com", text)


if __name__ == "__main__":
    unittest.main()
