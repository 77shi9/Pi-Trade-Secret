"""v22.3 — undo tests: audit detail_json, reverse plan construction, API
preview/execute with FakeApplyClient (no real HTTP)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from remediate.undo import build_undo_plan, undoable_operations
from scan.scanner import run_scan
from server.app import create_app
from store.schema import connect, init_schema
from tests.test_m1_scanner import FakeClient
from tests.test_m3 import FakeApplyClient


class UndoTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", cls.db_path,
                 client=FakeClient())
        cls.conn = connect(cls.db_path)
        init_schema(cls.conn)
        cls.client = TestClient(create_app(cls.db_path,
                                           "https://danfoss.sharepoint.com/sites/TS",
                                           apply_client=FakeApplyClient()))

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        cls.tmp.cleanup()

    def _run_cleanup(self):
        """Execute a real selective cleanup (writer grant removal) + a group
        member removal, recording audit rows with detail_json."""
        plan = build_undo_plan  # placeholder to keep name-space stable
        from remediate.selective import build_selective_plan
        plan = build_selective_plan(self.conn, "user:writer@danfoss.com",
                                    [{"kind": "grant", "scope_id": "item:LIB1:1"}])
        self.client.post("/api/apply", json={"plan": plan, "confirm": True})


class AuditDetailTest(UndoTestBase):
    def test_audit_rows_carry_detail_json_and_site(self):
        self._run_cleanup()
        rows = [dict(r) for r in self.conn.execute(
            "SELECT * FROM audit_log WHERE result = 'ok' AND dry_run = 0")]
        self.assertGreaterEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["action_type"], "delete_role_assignment")
        self.assertEqual(row["site_id"], "WEB1")
        detail = json.loads(row["detail_json"])
        self.assertEqual(detail["graph_permission_id"], "p4")
        self.assertEqual(detail["roles"], "write")
        self.assertEqual(detail["graph_drive_id"], "DRIVE1")


class UndoPlanTest(UndoTestBase):
    def test_undo_grant_removal_builds_invite(self):
        self._run_cleanup()
        op_id = self.conn.execute(
            "SELECT operation_id FROM audit_log WHERE result='ok' LIMIT 1"
        ).fetchone()[0]
        plan = build_undo_plan(self.conn, op_id)
        self.assertEqual(plan["plan_kind"], "undo")
        self.assertEqual(plan["undo_of"], op_id)
        ops = plan["operations"]
        self.assertEqual(len(ops), 1)
        self.assertEqual(ops[0]["op"], "grant_permission")
        self.assertEqual(ops[0]["principal_email"], "writer@danfoss.com")
        self.assertEqual(ops[0]["roles"], ["write"])
        self.assertEqual(ops[0]["graph_drive_id"], "DRIVE1")
        self.assertEqual(ops[0]["graph_item_id"], "g_sub")

    def test_undo_group_member_removal(self):
        # seed a real group-member removal into the audit trail
        self.conn.execute(
            "INSERT INTO audit_log(operation_id, acted_at, target_email, action_type, "
            "dry_run, result, site_id, detail_json) "
            "VALUES ('op-grp', '2026-12-17T00:00:00+00:00', 'yong.hu@danfoss.com', "
            "'remove_site_group_member', 0, 'ok', 'WEB1', ?)",
            (json.dumps({"group": "TS Owners", "group_id": 3,
                         "member_login": "i:0#.f|membership|yong.hu@danfoss.com"}),))
        self.conn.commit()
        plan = build_undo_plan(self.conn, "op-grp")
        self.assertEqual(plan["operations"][0]["op"], "re_add_group_member")
        self.assertEqual(plan["operations"][0]["group_id"], 3)
        self.assertIn("membership", plan["operations"][0]["member_login"])

    def test_undo_unknown_operation(self):
        with self.assertRaises(ValueError):
            build_undo_plan(self.conn, "op-does-not-exist")

    def test_undoable_operations_listing(self):
        self._run_cleanup()
        ops = undoable_operations(self.conn)
        self.assertGreaterEqual(len(ops), 1)
        self.assertTrue(ops[0]["undoable"])
        self.assertIn("delete_role_assignment", ops[0]["action_types"])


class UndoApiTest(UndoTestBase):
    def test_undo_preview_then_execute(self):
        self._run_cleanup()
        op_id = self.conn.execute(
            "SELECT operation_id FROM audit_log WHERE result='ok' LIMIT 1"
        ).fetchone()[0]
        # preview: nothing executed
        r = self.client.post("/api/undo", json={"operation_id": op_id,
                                                "confirm": False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["summary"]["executed"], 0)
        # execute: FakeApplyClient records the invite
        r = self.client.post("/api/undo", json={"operation_id": op_id,
                                                "confirm": True})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["summary"]["ok"], 1)
        # the undo runs under its OWN operation id and is audited like any write
        plan_id = r.json()["plan"]["operation_id"]
        self.assertIn("_undo_", plan_id)
        self.assertEqual(r.json()["plan"]["plan_kind"], "undo")
        rows = self.conn.execute(
            "SELECT action_type, result, site_id FROM audit_log "
            "WHERE operation_id = ? AND action_type = 'grant_permission'",
            (plan_id,)).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["result"], "ok")
        self.assertEqual(rows[0]["site_id"], "WEB1")

    def test_undo_listing_endpoint(self):
        r = self.client.get("/api/undo/operations")
        self.assertEqual(r.status_code, 200)
        self.assertIsInstance(r.json()["operations"], list)

    def test_undo_unknown_is_400(self):
        r = self.client.post("/api/undo", json={"operation_id": "nope",
                                                "confirm": False})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
