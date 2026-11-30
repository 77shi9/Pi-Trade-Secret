import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from query.snapshot import create_snapshot, diff_snapshots, list_snapshots
from scan.scanner import run_scan
from store.schema import connect
from tests.test_m1_scanner import FakeClient


class SnapshotTest(unittest.TestCase):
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

    def test_create_and_list(self):
        conn = self._conn()
        try:
            result = create_snapshot(conn, trigger="清理前")
            self.assertEqual(result["row_count"], 6)  # 3 grants + 1 member + 2 links
            snapshots = list_snapshots(conn)
            self.assertEqual(len(snapshots), 1)
            self.assertEqual(snapshots[0]["trigger"], "清理前")
        finally:
            conn.close()

    def test_diff_detects_removal_after_remediation(self):
        # snapshot A (current state)
        conn = self._conn()
        try:
            create_snapshot(conn, trigger="before")
        finally:
            conn.close()

        # rescan with the writer's direct grant removed (simulated remediation)
        class RemedyClient(FakeClient):
            def get_json(self, url, **kw):
                body = super().get_json(url, **kw)
                if isinstance(body, dict) and "value" in body:
                    kept = [e for e in body["value"]
                            if not (isinstance(e, dict) and e.get("id") == "p4")]
                    if len(kept) != len(body["value"]):
                        return {"value": kept}
                return body

        run_scan("https://danfoss.sharepoint.com/sites/TS", self.db_path,
                 client=RemedyClient())

        conn = self._conn()
        try:
            create_snapshot(conn, trigger="after")
            result = diff_snapshots(conn)  # latest two
        finally:
            conn.close()

        self.assertEqual(result["summary"]["removed"], 1)
        removed = result["removed"][0]
        self.assertEqual(removed["grant_kind"], "role_assignment")
        self.assertEqual(removed["principal_key"], "user:writer@danfoss.com")
        self.assertEqual(result["summary"]["added"], 0)
        # email filter narrows to the same row
        filtered = None
        conn = self._conn()
        try:
            filtered = diff_snapshots(conn, email="writer@danfoss.com")
        finally:
            conn.close()
        self.assertEqual(filtered["summary"]["removed"], 1)

    def test_diff_requires_two_snapshots(self):
        tmp = tempfile.mkdtemp()
        db = str(Path(tmp) / "gov.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", db, client=FakeClient())
        conn = connect(db)
        try:
            create_snapshot(conn)
            with self.assertRaises(ValueError):
                diff_snapshots(conn)
        finally:
            conn.close()


class VerifySnapshotIntegrationTest(unittest.TestCase):
    def test_verify_creates_before_after_snapshots(self):
        tmp = tempfile.mkdtemp()
        db = str(Path(tmp) / "gov.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", db, client=FakeClient())

        from remediate.verify import verify_user

        class RemedyClient(FakeClient):
            def get_json(self, url, **kw):
                body = super().get_json(url, **kw)
                if isinstance(body, dict) and "value" in body:
                    kept = [e for e in body["value"]
                            if not (isinstance(e, dict) and e.get("id") == "p4")]
                    if len(kept) != len(body["value"]):
                        return {"value": kept}
                return body

        result = verify_user("https://danfoss.sharepoint.com/sites/TS", db,
                             "writer@danfoss.com", client=RemedyClient())
        self.assertFalse(result["residual"])
        self.assertIsNotNone(result["before_snapshot_id"])
        self.assertIsNotNone(result["after_snapshot_id"])
        self.assertNotEqual(result["before_snapshot_id"], result["after_snapshot_id"])

        conn = connect(db)
        try:
            diff = diff_snapshots(conn, email="writer@danfoss.com")
            self.assertEqual(diff["summary"]["removed"], 1)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
