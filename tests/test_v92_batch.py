"""v9.2 regression: $batch permission fetching + parallel resolution.

FakeBatchClient records $batch POSTs; the scan must use them for unique
scope permission reads (20 sub-requests per batch) and still produce the
same baseline a sequential scan produces.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scan.scanner import run_scan
from store.schema import connect
from tests.test_m1_scanner import FakeClient


class FakeBatchClient(FakeClient):
    """Adds Graph $batch support; serves sub-request GETs from ROUTES."""

    def __init__(self):
        super().__init__()
        self.batches = []

    def batch_json(self, requests):
        self.batches.append(list(requests))
        responses = []
        for req in requests:
            url = "https://graph.microsoft.com/v1.0" + req["url"]
            body = self.get_json(url)
            responses.append({"id": req["id"], "status": 200, "body": body})
        return responses


class BatchScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "governance.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_batch_used_and_baseline_identical(self):
        fake = FakeBatchClient()
        stats = run_scan("https://danfoss.sharepoint.com/sites/TS", self.db_path,
                         client=fake)
        self.assertEqual(stats["status"], "success")
        # unique item 'sub' -> exactly 1 batch POST covering 1 sub-request
        self.assertEqual(len(fake.batches), 1)
        self.assertEqual(len(fake.batches[0]), 1)
        self.assertIn("/permissions", fake.batches[0][0]["url"])
        self.assertEqual(stats["requests"].get("graph_batch"), 1)
        # direct graph_permissions requests should be zero in batch mode
        # (library root permissions still go through get_json -> 1)
        self.assertEqual(stats["requests"].get("graph_permissions"), 1)

        # baseline identical to the sequential scan
        seq_db = str(Path(self.tmp.name) / "seq.sqlite3")
        seq_stats = run_scan("https://danfoss.sharepoint.com/sites/TS", seq_db,
                             client=FakeClient())
        self.assertEqual(stats["objects"], seq_stats["objects"])
        self.assertEqual(stats["unique_scopes"], seq_stats["unique_scopes"])
        self.assertEqual(stats["grants"], seq_stats["grants"])

        conn = connect(self.db_path)
        try:
            grants = {(r["scope_id"], r["principal_key"]): r["roles"]
                      for r in conn.execute(
                          "SELECT scope_id, principal_key, roles FROM role_assignments")}
            self.assertIn(("item:LIB1:1", "user:writer@danfoss.com"), grants)
            links = conn.execute("SELECT COUNT(*) FROM sharing_links").fetchone()[0]
            self.assertEqual(links, 2)
        finally:
            conn.close()

    def test_batch_404_sub_triggers_error_record(self):
        fake = FakeBatchClient()
        # make every batch sub-request fail with 404
        fake.batch_json = lambda requests: [
            {"id": req["id"], "status": 404,
             "body": {"error": "itemNotFound"}} for req in requests
        ]
        stats = run_scan("https://danfoss.sharepoint.com/sites/TS", self.db_path,
                         client=fake)
        self.assertEqual(stats["status"], "partial")
        self.assertGreaterEqual(stats["errors"], 1)


if __name__ == "__main__":
    unittest.main()
