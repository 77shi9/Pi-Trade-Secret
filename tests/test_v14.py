"""v14.0 tests: reverse file query, site filtering, audit endpoint."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from query.files import file_access, list_sites, search_files
from scan.scanner import run_scan
from server.app import create_app
from store.schema import connect
from tests.test_m1_scanner import FakeClient
from tests.test_m3 import FakeApplyClient


class FilesQueryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", cls.db_path,
                 client=FakeClient())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _conn(self):
        return connect(self.db_path)

    def test_list_sites(self):
        conn = self._conn()
        try:
            sites = list_sites(conn)
            self.assertEqual(len(sites), 1)
            self.assertEqual(sites[0]["title"], "TS")
        finally:
            conn.close()

    def test_search_finds_files_and_folders(self):
        conn = self._conn()
        try:
            hits = search_files(conn, "f1", site_id="WEB1")
        finally:
            conn.close()
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["path"], "/sites/TS/Docs/f1.txt")

    def test_search_ordered_unique_first(self):
        conn = self._conn()
        try:
            hits = search_files(conn, "TS", site_id="WEB1")
        finally:
            conn.close()
        flags = [h["unique_flag"] for h in hits]
        self.assertEqual(flags, sorted(flags, reverse=True))

    def test_smart_search_multi_token_and_ranking(self):
        conn = self._conn()
        try:
            # multi-token AND: both tokens must appear
            hits = search_files(conn, "Docs f1", site_id="WEB1")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["name"], "f1.txt")
            # single token matches several
            hits = search_files(conn, "Docs", site_id="WEB1")
            self.assertGreater(len(hits), 1)
            # ranking: name hit ranks before path-only hit
            names = [h["name"] for h in hits]
            self.assertEqual(names[0], "Docs")
            # no tokens -> empty
            self.assertEqual(search_files(conn, "   "), [])
        finally:
            conn.close()

    def test_file_access_unique_object(self):
        conn = self._conn()
        try:
            result = file_access(conn, "item:LIB1:1")
        finally:
            conn.close()
        self.assertEqual(result["mode"], "unique")
        self.assertEqual(result["scope"]["scope_id"], "item:LIB1:1")
        principals = {g["principal_key"] for g in result["grants"]}
        self.assertIn("user:writer@danfoss.com", principals)
        self.assertEqual(result["summary"]["links"], 1)

    def test_file_access_inherited_object(self):
        # f1.txt inherits from the unique library scope
        conn = self._conn()
        try:
            result = file_access(conn, "item:LIB1:2")
        finally:
            conn.close()
        self.assertEqual(result["mode"], "inherited")
        self.assertEqual(result["scope"]["scope_id"], "list:LIB1")
        self.assertIn("无例外权限", result["inherited_note"])
        # the effective grants come from the library scope
        principals = {g["principal_key"] for g in result["grants"]}
        self.assertIn("spgroup:WEB1:3", principals)   # site groups are site-scoped (v6)

    def test_file_access_unknown(self):
        conn = self._conn()
        try:
            with self.assertRaises(ValueError):
                file_access(conn, "item:LIB1:999")
        finally:
            conn.close()


class SiteFilterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", cls.db_path,
                 client=FakeClient())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_query_grants_site_filter(self):
        from query.offboarding import query_grants
        conn = connect(self.db_path)
        try:
            full = query_grants(conn, "writer@danfoss.com")
            wrong = query_grants(conn, "writer@danfoss.com", site_id="other-site")
            right = query_grants(conn, "writer@danfoss.com", site_id="WEB1")
        finally:
            conn.close()
        self.assertEqual(len(full["direct_grants"]), 1)
        self.assertEqual(len(wrong["direct_grants"]), 0)
        self.assertEqual(len(right["direct_grants"]), 1)


class SiteFilterEndpointsTest(unittest.TestCase):
    """v14.4 regression: every site-aware endpoint must honour ?site=."""

    def test_groups_and_members_honour_site_param(self):
        tmp = tempfile.mkdtemp()
        db = str(Path(tmp) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", db, client=FakeClient())
        app = create_app(db, "https://danfoss.sharepoint.com/sites/TS",
                         scan_client=FakeClient(), apply_client=FakeApplyClient())
        c = TestClient(app)
        right = c.get("/api/groups?site=WEB1").json()
        wrong = c.get("/api/groups?site=OTHER").json()
        self.assertEqual(len(right["groups"]), 1)
        self.assertEqual(right["groups"][0]["member_count"], 1)
        self.assertEqual(wrong["groups"], [])
        m_right = c.get("/api/members?site=WEB1").json()
        m_wrong = c.get("/api/members?site=OTHER").json()
        self.assertGreater(m_right["total"], 0)
        self.assertEqual(m_wrong["total"], 0)


class AuditEndpointTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.mkdtemp()
        db = str(Path(tmp) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", db, client=FakeClient())
        cls.c = TestClient(create_app(
            db, "https://danfoss.sharepoint.com/sites/TS",
            scan_client=FakeClient(), apply_client=FakeApplyClient()))
        plan = cls.c.post("/api/plans", json={"email": "writer@danfoss.com"}).json()
        cls.c.post("/api/apply", json={"plan": plan, "confirm": True})

    def test_audit_after_apply(self):
        r = self.c.get("/api/audit")
        self.assertEqual(r.status_code, 200)
        entries = r.json()["entries"]
        self.assertGreaterEqual(len(entries), 1)
        self.assertEqual(entries[0]["action_type"], "delete_role_assignment")
        self.assertEqual(entries[0]["result"], "ok")

    def test_audit_paged_and_filtered(self):
        r = self.c.get("/api/audit", params={"limit": 1, "offset": 0})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(len(body["entries"]), 1)
        self.assertGreaterEqual(body["total"], 1)
        self.assertIn("delete_role_assignment", body["action_types"])
        # total is the filtered grand total, not the page size
        r = self.c.get("/api/audit", params={"limit": 1, "offset": 0, "result": "ok"})
        self.assertGreaterEqual(r.json()["total"], 1)
        self.assertEqual(len(r.json()["entries"]), 1)
        r = self.c.get("/api/audit", params={"result": "failed"})
        self.assertEqual(r.json()["total"], 0)
        r = self.c.get("/api/audit", params={"target": "writer"})
        self.assertGreaterEqual(r.json()["total"], 1)
        r = self.c.get("/api/audit", params={"target": "nobody-zzz"})
        self.assertEqual(r.json()["total"], 0)
        r = self.c.get("/api/audit", params={"limit": 0})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
