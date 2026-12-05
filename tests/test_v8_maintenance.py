import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from query.snapshot import _matches_email, create_snapshot, diff_snapshots
from scan.scanner import run_scan
from store.maintenance import prune_snapshots, prune_stale
from store.schema import connect
from tests.test_m1_scanner import FakeClient


class R1EmailFilterTest(unittest.TestCase):
    """R1 regression: email filter must not leak other people's rows."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", cls.db_path,
                 client=FakeClient())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_group_row_matches_only_its_member(self):
        conn = self._conn()
        try:
            rows = [
                dict(r) | {"detail": json.loads(r["detail_json"] or "{}")}
                for r in conn.execute(
                    "SELECT row_number, scope_id, object_path, grant_kind, "
                    "principal_key, principal_type, principal_email, roles, "
                    "link_scope, detail_json FROM scope_snapshot_rows "
                    "WHERE snapshot_id = 1")
            ]
        finally:
            conn.close()
        group_rows = [r for r in rows if r["grant_kind"] == "site_group"]
        self.assertEqual(len(group_rows), 1)  # yong.hu in TS Owners
        self.assertTrue(_matches_email(group_rows[0], "yong.hu@danfoss.com"))
        # the R1 bug: group rows used to match ANY email
        self.assertFalse(_matches_email(group_rows[0], "xuguifang@danfoss.com"))

    def test_diff_filter_does_not_leak_other_members(self):
        # snapshot A -> remediation removes writer grant -> snapshot B;
        # diff filtered by yong.hu must NOT include writer's removed row
        conn = self._conn()
        try:
            create_snapshot(conn, trigger="before")
        finally:
            conn.close()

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
            wrong = diff_snapshots(conn, email="yong.hu@danfoss.com")
            right = diff_snapshots(conn, email="writer@danfoss.com")
        finally:
            conn.close()
        self.assertEqual(wrong["summary"]["removed"], 0)  # no leakage
        self.assertEqual(right["summary"]["removed"], 1)

    def _conn(self):
        return connect(self.db_path)

    # _matches_email direct checks on link rows
    def test_link_row_recipient_match(self):
        row = {
            "grant_kind": "sharing_link", "principal_key": "link:p1",
            "principal_email": None,
            "detail": {"recipients": [{"user": {"email": "a@x.com"}}]},
        }
        self.assertTrue(_matches_email(row, "a@x.com"))
        self.assertFalse(_matches_email(row, "b@x.com"))


class O4PruneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", cls.db_path,
                 client=FakeClient())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_prune_snapshots_keeps_newest(self):
        conn = self._conn()
        try:
            for _ in range(5):
                create_snapshot(conn)
            result = prune_snapshots(conn, keep=2)
            self.assertEqual(result["removed_snapshots"], 3)
            self.assertEqual(result["remaining_snapshots"], 2)
            rows = conn.execute(
                "SELECT COUNT(*) FROM scope_snapshot_rows").fetchone()[0]
            snapshots = [r["snapshot_id"] for r in conn.execute(
                "SELECT snapshot_id FROM scope_snapshots ORDER BY snapshot_id")]
            self.assertEqual(snapshots, [4, 5])
            # no orphan rows
            self.assertEqual(
                rows,
                conn.execute(
                    "SELECT COUNT(*) FROM scope_snapshot_rows WHERE snapshot_id IN (4,5)"
                ).fetchone()[0],
            )
        finally:
            conn.close()

    def test_prune_stale_removes_rows_deleted_from_site(self):
        # rescan where a whole object subtree disappears (simulated site change)
        class RemedyClient(FakeClient):
            def get_json(self, url, **kw):
                body = super().get_json(url, **kw)
                if isinstance(body, dict) and "value" in body and "/items?" in url:
                    kept = [e for e in body["value"]
                            if not (isinstance(e, dict) and e.get("Id") == 3)]
                    if len(kept) != len(body["value"]):
                        return {"value": kept}
                return body

        run_scan("https://danfoss.sharepoint.com/sites/TS", self.db_path,
                 client=RemedyClient())
        # the scan itself now auto-prunes stale rows (deleted item gone)
        conn = self._conn()
        try:
            gone = conn.execute(
                "SELECT COUNT(*) FROM objects WHERE object_key = 'item:LIB1:3'"
            ).fetchone()[0]
            self.assertEqual(gone, 0)
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM objects").fetchone()[0],
                5,  # web + library + 4 remaining items
            )
            # a manual prune afterwards is a no-op (already clean)
            result = prune_stale(conn)
            self.assertEqual(result["total"], 0)
        finally:
            conn.close()

    def _conn(self):
        return connect(self.db_path)


if __name__ == "__main__":
    unittest.main()
