"""Regression for v9.1: stage_seconds must reflect real request time.

The v8.2 implementation read wrong keys (sp_items vs file_enumeration) and
never timed paged calls, so every stage reported 0s. This test uses a fake
client that sleeps briefly per request/page and asserts nonzero stages.
"""

import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scan.scanner import run_scan
from tests.test_m1_scanner import FakeClient


class SlowFakeClient(FakeClient):
    """Adds ~25ms latency to every request and every enumeration page."""

    def get_json(self, url, **kwargs):
        time.sleep(0.025)
        return super().get_json(url, **kwargs)

    def pages(self, url, **kwargs):
        for page in super().pages(url, **kwargs):
            time.sleep(0.025)
            yield page


class StageTimingTest(unittest.TestCase):
    def test_stage_seconds_nonzero(self):
        tmp = tempfile.mkdtemp()
        db = str(Path(tmp) / "governance.sqlite3")
        stats = run_scan("https://danfoss.sharepoint.com/sites/TS", db,
                         client=SlowFakeClient())
        stage = stats["stage_seconds"]
        # paged enumeration: 1 items page + 1 group-users page + 1 groups page
        self.assertGreaterEqual(stage["file_enumeration"], 0.02)
        self.assertGreater(stage["groups"], 0.0)
        # permissions are direct get_json calls (2 of them)
        self.assertGreaterEqual(stage["permissions"], 0.04)
        # lazy mode: id_map comes only from the single path lookup (no delta)
        self.assertLessEqual(stage["id_map"], 0.1)
        self.assertNotIn("graph_delta", stats["requests"])
        # sanity: stages roughly consistent with total duration
        total_stage = sum(stage.values())
        self.assertLess(total_stage, stats["duration_seconds"] + 1)


if __name__ == "__main__":
    unittest.main()
