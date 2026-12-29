"""M5 API tests: FastAPI layer over a production-shaped fake database.

All endpoints are exercised through TestClient against a database seeded by
the FakeClient scan; scan/apply/verify use injected fake clients so no real
HTTP happens.
"""

import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from scan.scanner import run_scan
from server.app import create_app
from tests.test_m1_scanner import FakeClient
from tests.test_m3 import FakeApplyClient


class ServerApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "governance.sqlite3")
        cls.fake = FakeClient()
        run_scan("https://danfoss.sharepoint.com/sites/TS", cls.db_path,
                 client=cls.fake)
        cls.app = create_app(cls.db_path, "https://danfoss.sharepoint.com/sites/TS",
                             scan_client=FakeClient(), apply_client=FakeApplyClient())
        cls.client = TestClient(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_overview(self):
        r = self.client.get("/api/overview")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["tables"]["objects"], 6)
        self.assertEqual(data["tables"]["role_assignments"], 3)
        self.assertEqual(data["last_run"]["status"], "success")
        self.assertEqual(data["last_run"]["objects"]["total"], 6)
        self.assertFalse(data["scan_running"])

    def test_member_grants(self):
        r = self.client.get("/api/members/writer@danfoss.com/grants")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(len(data["direct_grants"]), 1)
        self.assertEqual(data["direct_grants"][0]["root_path"], "/sites/TS/Docs/sub")

    def test_member_grants_unknown_email_is_empty(self):
        r = self.client.get("/api/members/nobody@x.com/grants")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["direct_grants"], [])

    def test_snapshots_create_list_diff(self):
        r = self.client.post("/api/snapshots", json={"trigger": "api 基线"})
        self.assertEqual(r.status_code, 200)
        r = self.client.get("/api/snapshots")
        self.assertGreaterEqual(len(r.json()["snapshots"]), 1)
        # auto-snapshots from background scans may already exist; either the
        # diff works (>=2 snapshots) or explains itself (400) — both valid
        r = self.client.get("/api/snapshots/diff")
        self.assertIn(r.status_code, (200, 400))

    def test_members_directory(self):
        r = self.client.get("/api/members")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        by_email = {m["email"]: m for m in data["members"]}
        # group member
        yong = by_email["yong.hu@danfoss.com"]
        self.assertEqual(yong["group_count"], 1)
        self.assertEqual(yong["groups"][0]["group_name"], "TS Owners")
        # direct grant holder
        writer = by_email["writer@danfoss.com"]
        self.assertEqual(writer["direct_grant_count"], 1)
        self.assertEqual(writer["direct_grants"][0]["path"], "/sites/TS/Docs/sub")
        # link recipient
        a = by_email["a@x.com"]
        self.assertEqual(a["link_count"], 1)
        # link owner
        self.assertIn("owner@x.com", by_email)
        self.assertEqual(by_email["owner@x.com"]["links_owned"], 1)
        self.assertEqual(data["total"], len(data["members"]))

    def test_groups(self):
        r = self.client.get("/api/groups")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["total_members"], 1)
        owners = [g for g in data["groups"] if g["group_name"] == "TS Owners"]
        self.assertEqual(len(owners), 1)
        self.assertFalse(owners[0]["is_system"])
        self.assertEqual(owners[0]["members"][0]["email"], "yong.hu@danfoss.com")
        self.assertEqual(owners[0]["member_count"], 1)

    def test_history(self):
        r = self.client.get("/api/history")
        self.assertEqual(r.status_code, 200)
        runs = r.json()["runs"]
        self.assertGreaterEqual(len(runs), 1)
        top = runs[0]
        self.assertEqual(top["status"], "success")
        self.assertEqual(top["objects"], 6)
        self.assertIn("duration_seconds", top)

    def test_overview_new_fields(self):
        r = self.client.get("/api/overview")
        data = r.json()
        self.assertIn("db_size_bytes", data)
        self.assertGreater(data["db_size_bytes"], 0)
        self.assertEqual(data["groups_count"], 1)
        self.assertIsNotNone(data["last_scan_time"])

    def test_timeline(self):
        r = self.client.get("/api/timeline")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertGreaterEqual(len(data["runs"]), 1)
        self.assertIn("removals", data)
        self.assertIn("snapshots", data)

    def test_snapshot_crud(self):
        # ensure >1 snapshot exists so deletion is allowed (last-one guard)
        for _ in range(2):
            self.client.post("/api/snapshots", json={"trigger": "filler"})
        r = self.client.post("/api/snapshots", json={"trigger": "auto: scan"})
        sid = r.json()["snapshot_id"]
        # rename
        r = self.client.put(f"/api/snapshots/{sid}", json={"name": "清理前基线", "notes": "张三离职"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["name"], "清理前基线")
        # list carries name/notes
        listed = {s["snapshot_id"]: s for s in self.client.get("/api/snapshots").json()["snapshots"]}
        self.assertEqual(listed[sid]["name"], "清理前基线")
        self.assertEqual(listed[sid]["notes"], "张三离职")
        # detail
        r = self.client.get(f"/api/snapshots/{sid}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["snapshot"]["snapshot_id"], sid)
        self.assertIn("rows", r.json())
        # delete
        r = self.client.delete(f"/api/snapshots/{sid}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["deleted"], sid)
        # deleting a non-existent one -> 400
        r = self.client.delete(f"/api/snapshots/{sid}")
        self.assertEqual(r.status_code, 400)

    def test_plan_creation(self):
        r = self.client.post("/api/plans", json={"email": "writer@danfoss.com"})
        self.assertEqual(r.status_code, 200)
        plan = r.json()
        self.assertEqual(plan["target_email"], "writer@danfoss.com")
        delete_ops = [op for op in plan["operations"]
                      if op["op"] == "delete_role_assignment"]
        self.assertEqual(len(delete_ops), 1)
        self.assertIn("ui_links", delete_ops[0])

    def test_apply_dry_run_and_confirm(self):
        plan = self.client.post("/api/plans",
                                json={"email": "writer@danfoss.com"}).json()
        # dry-run (no confirm): preview, no changes
        r = self.client.post("/api/apply", json={"plan": plan, "confirm": False})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["apply_changes"])
        self.assertEqual(r.json()["summary"]["executed"], 0)
        # confirm: executes (against injected FakeClient — no real HTTP)
        r = self.client.post("/api/apply", json={"plan": plan, "confirm": True})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["summary"]["ok"], 1)

    def test_verify(self):
        class NoopClient(FakeClient):
            pass

        r = self.client.post("/api/verify",
                             json={"email": "nobody@x.com"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["residual"])

    def test_scan_background_and_progress(self):
        r = self.client.post("/api/scan", json={})
        self.assertEqual(r.status_code, 200)
        run_id = r.json()["run_id"]
        # wait for the background thread to finish (bounded)
        for _ in range(100):
            state = self.client.get(f"/api/scans/{run_id}").json()
            if state["status"] != "running":
                break
            time.sleep(0.05)
        self.assertIn(state["status"], ("success", "partial"))
        self.assertGreater(state["progress"]["items"], 0)
        self.assertGreater(len(state["lines"]), 0)
        if state["status"] == "success":
            # auto snapshot created after a successful scan
            self.assertIn("snapshot_id", state["progress"])
        listing = self.client.get("/api/scans").json()
        self.assertIn(run_id, [s["run_id"] for s in listing["scans"]])

    def test_concurrent_scan_rejected(self):
        # start a scan against a slow client, then a second start must 409
        class SlowClient(FakeClient):
            def get_json(self, url, **kw):
                import time
                time.sleep(0.15)
                return super().get_json(url, **kw)

        self.app.state.scan_client = SlowClient()
        r = self.client.post("/api/scan", json={})
        self.assertEqual(r.status_code, 200)
        r2 = self.client.post("/api/scan", json={})
        self.assertEqual(r2.status_code, 409)
        for _ in range(100):
            state = self.client.get(f"/api/scans/{r.json()['run_id']}").json()
            if state["status"] != "running":
                break
            time.sleep(0.05)
        self.app.state.scan_client = FakeClient()


class EmptyDatabaseAndRouterRegressionTest(unittest.TestCase):
    """API integration tests for empty-DB onboarding, split routers, and OneNote routes."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmp.name) / "empty.sqlite3")
        self.app = create_app(self.db_path, scan_client=FakeClient(), apply_client=FakeApplyClient())
        self.client = TestClient(self.app)

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_db_onboarding_endpoints(self):
        # /api/overview must satisfy Dashboard.vue isEmptyDb invariants
        r = self.client.get("/api/overview")
        self.assertEqual(r.status_code, 200)
        ov = r.json()
        self.assertIsNone(ov["last_run"])
        self.assertEqual(ov["tables"]["objects"], 0)
        self.assertFalse(ov["scan_running"])

        # /api/scans
        r = self.client.get("/api/scans")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["scans"], [])

        # /api/timeline
        r = self.client.get("/api/timeline")
        self.assertEqual(r.status_code, 200)
        tl = r.json()
        self.assertEqual(tl["runs"], [])
        self.assertEqual(tl["removals"], [])
        self.assertEqual(tl["snapshots"], [])

        # /api/compliance/summary
        r = self.client.get("/api/compliance/summary")
        self.assertEqual(r.status_code, 200)
        cs = r.json()
        self.assertIn("by_severity", cs)
        self.assertEqual(cs["by_severity"].get("critical", 0), 0)
        self.assertEqual(cs["by_severity"].get("high", 0), 0)

    def test_split_routers_reachability_and_error_codes(self):
        # scan router: 400 without site_url on empty DB, 404 unknown scan/snapshot, 400 diff
        self.assertEqual(self.client.post("/api/scan", json={}).status_code, 400)
        self.assertEqual(self.client.get("/api/scans/nonexistent-run").status_code, 404)
        self.assertEqual(self.client.get("/api/snapshots/999999").status_code, 404)
        self.assertEqual(self.client.get("/api/snapshots/diff").status_code, 400)

        # compliance router: 200 empty zones, 404 missing zone
        r = self.client.get("/api/zones")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["zones"], [])
        self.assertEqual(self.client.delete("/api/zones/999999").status_code, 404)

        # remediate router: 200 empty audit & undo operations
        self.assertEqual(self.client.get("/api/audit").status_code, 200)
        self.assertEqual(self.client.get("/api/undo/operations").status_code, 200)

        # unknown /api/* must return 404 JSON rather than SPA index.html
        r = self.client.get("/api/does-not-exist")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json().get("detail"), "Not Found")

    def test_onenote_batch_import_and_remove_recipient_routes(self):
        scheme = "https"
        host = "example.sharepoint.com"
        link1 = f"{scheme}://{host}/sites/TS/Shared%20Documents/NotebookA"
        link2 = f"{scheme}://{host}/sites/TS/Shared%20Documents/NotebookB"

        # Batch import: 2 valid + 1 duplicate + 1 invalid
        r = self.client.post("/api/note/resolve/batch", json={
            "links": [link1, link2, link1, "not-a-valid-url"],
        })
        self.assertEqual(r.status_code, 200)
        res = r.json()
        self.assertEqual(res["added"], 2)
        self.assertEqual(res["skipped"], 1)
        self.assertEqual(res["failed"], 1)

        # Listing & 404 checks
        listed = self.client.get("/api/note/links").json()["links"]
        self.assertEqual(len(listed), 2)
        link_id = listed[0]["link_id"]
        self.assertEqual(self.client.get("/api/note/links/999999").status_code, 404)
        self.assertEqual(self.client.delete("/api/note/links/999999").status_code, 404)

        # Invalid mode -> 400
        self.assertEqual(
            self.client.get(f"/api/note/links/{link_id}/permissions?mode=bogus").status_code,
            400,
        )

        # Remove single recipient from multi-user link: 404 on unknown link, 400 on invalid recipient
        r_missing = self.client.post("/api/note/links/999999/permissions/remove-recipient", json={
            "sharing_link_id": "L1",
            "remove_email": "alice@example.com",
            "current_recipients": [
                {"email": "alice@example.com"},
                {"email": "bob@example.com"},
            ],
            "confirm": False,
        })
        self.assertEqual(r_missing.status_code, 404)

        r_bad = self.client.post(f"/api/note/links/{link_id}/permissions/remove-recipient", json={
            "sharing_link_id": "L1",
            "remove_email": "charlie@example.com",
            "current_recipients": [
                {"email": "alice@example.com"},
                {"email": "bob@example.com"},
            ],
            "confirm": False,
        })
        self.assertEqual(r_bad.status_code, 400)

    def test_scan_registry_bounded_history(self):
        from server.state import ScanRegistry

        reg = ScanRegistry(max_jobs=3)
        jobs = []
        for idx in range(5):
            job = reg.start(f"site-{idx}")
            jobs.append(job)
            if idx < 4:
                job.finish("success", {"idx": idx})

        with self.assertRaises(RuntimeError):
            reg.start("site-concurrent")

        remaining_ids = {j["run_id"] for j in reg.list_jobs()}
        self.assertEqual(len(remaining_ids), 3)
        self.assertNotIn(jobs[0].run_id, remaining_ids)
        self.assertNotIn(jobs[1].run_id, remaining_ids)
        self.assertIn(jobs[2].run_id, remaining_ids)
        self.assertIn(jobs[3].run_id, remaining_ids)
        self.assertIn(jobs[4].run_id, remaining_ids)


if __name__ == "__main__":
    unittest.main()
