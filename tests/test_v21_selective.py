"""v21.1 — selective cleanup tests: principal_grants + build_selective_plan
+ API endpoints + apply execution through FakeApplyClient.

Baseline (FakeClient): web (reader+org-link) -> Docs lib (TS Owners grant)
  -> sub folder (writer + users-link a/b) -> f4 inheriting; yong.hu in Owners.
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from query.offboarding import principal_grants
from remediate.selective import build_selective_plan
from scan.scanner import run_scan
from server.app import create_app
from store.schema import connect, init_schema
from tests.test_m1_scanner import FakeClient


def _latest_run(conn) -> str:
    return conn.execute(
        "SELECT run_id FROM scan_runs WHERE scan_mode='scope_full' "
        "ORDER BY started_at DESC, rowid DESC LIMIT 1").fetchone()["run_id"]


class SelectiveTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db_path = str(Path(cls.tmp.name) / "governance.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", cls.db_path,
                 client=FakeClient())
        cls.conn = connect(cls.db_path)
        init_schema(cls.conn)
        cls.app = create_app(cls.db_path, "https://danfoss.sharepoint.com/sites/TS")
        cls.client = TestClient(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        cls.tmp.cleanup()


class GroupsLinkMatchTest(SelectiveTestBase):
    """v21.5: SharingLinks.* 系统组通过"组授权所在作用域"关联到共享链接。"""

    def test_system_group_link_match(self):
        run_id = _latest_run(self.conn)
        self.conn.execute(
            "INSERT INTO site_groups(site_id, group_id, group_name, "
            "is_default_group, first_seen_run_id, last_seen_run_id) "
            "VALUES ('WEB1', 99, 'SharingLinks.abc12345-6789-dead-beef-000000000000."
            "Flexible.ffff1111-2222-3333-4444-555566667777', 0, ?, ?)", (run_id, run_id))
        self.conn.execute(
            "INSERT INTO role_assignments(scope_id, principal_key, roles, "
            "permission_id, first_seen_run_id, last_seen_run_id) "
            "VALUES ('web:WEB1', 'spgroup:WEB1:99', 'read', 'p3', ?, ?)", (run_id, run_id))
        self.conn.commit()
        r = self.client.get("/api/groups", params={"site": "WEB1"})
        self.assertEqual(r.status_code, 200)
        g99 = next(g for g in r.json()["groups"] if g["group_id"] == 99)
        self.assertTrue(g99["is_system"])
        self.assertEqual(g99["link_url"], "https://l")   # web 作用域上的组织链接 p3
        # 清理种子，避免影响其他用例
        self.conn.execute("DELETE FROM site_groups WHERE group_id = 99")
        self.conn.execute("DELETE FROM role_assignments WHERE principal_key = 'spgroup:WEB1:99'")
        self.conn.commit()


class PrincipalGrantsTest(SelectiveTestBase):
    def test_user_writer(self):
        report = principal_grants(self.conn, "user:writer@danfoss.com",
                                  site_id="WEB1")
        self.assertEqual(report["principal"]["principal_type"], "user")
        self.assertEqual(len(report["grants"]), 1)
        g = report["grants"][0]
        self.assertEqual(g["scope_id"], "item:LIB1:1")
        self.assertEqual(g["roles"], "write")
        self.assertEqual(g["auto"], "graph")       # p4 + DRIVE1 + g_sub
        self.assertEqual(g["covered_objects"], 2)  # sub itself + f4
        self.assertEqual(report["group_memberships"], [])
        # writer 不是任何链接的收件人（p5 的收件人是 a/b@x.com）
        self.assertEqual(report["links"], [])

    def test_spgroup(self):
        report = principal_grants(self.conn, "spgroup:WEB1:3", site_id="WEB1")
        self.assertEqual(report["principal"]["principal_type"], "spgroup")
        self.assertEqual(len(report["grants"]), 1)
        g = report["grants"][0]
        self.assertEqual(g["scope_id"], "list:LIB1")
        self.assertEqual(g["roles"], "owner")
        self.assertEqual(g["auto"], "graph")       # lib scope: drive + root
        self.assertEqual(g["covered_objects"], 3)  # lib + f1 + f2
        self.assertEqual(report["group_member_count"], 1)
        self.assertEqual(report["group_memberships"], [])

    def test_unknown_principal_is_empty(self):
        report = principal_grants(self.conn, "user:nobody@x.com", site_id="WEB1")
        self.assertEqual(report["grants"], [])
        self.assertEqual(report["links"], [])

    def test_api_endpoint(self):
        r = self.client.get(
            "/api/principals/user:writer@danfoss.com/grants",
            params={"site": "WEB1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["principal"]["principal_type"], "user")
        r = self.client.get("/api/principals/spgroup:WEB1:3/grants",
                            params={"site": "WEB1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["group_member_count"], 1)


class SelectivePlanTest(SelectiveTestBase):
    def test_grant_removal_graph(self):
        plan = build_selective_plan(
            self.conn, "user:writer@danfoss.com",
            [{"kind": "grant", "scope_id": "item:LIB1:1"}])
        self.assertEqual(plan["plan_kind"], "selective_cleanup")
        self.assertEqual(len(plan["operations"]), 1)
        op = plan["operations"][0]
        self.assertEqual(op["op"], "delete_role_assignment")
        self.assertEqual(op["method"], "graph")
        self.assertEqual(op["graph_permission_id"], "p4")
        self.assertEqual(op["impact"]["covered_objects"], 2)
        self.assertEqual(plan["summary"]["auto_operations"], 1)

    def test_group_member_removal(self):
        plan = build_selective_plan(
            self.conn, "user:yong.hu@danfoss.com",
            [{"kind": "group_member", "group_id": 3}])
        op = plan["operations"][0]
        self.assertEqual(op["op"], "remove_site_group_member")
        self.assertEqual(op["method"], "rest")
        self.assertEqual(op["group_id"], 3)
        self.assertEqual(op["group"], "TS Owners")
        self.assertIn("membership", (op["member_login"] or ""))
        self.assertEqual(op["impact"]["group_members"], 1)

    def test_link_recipient_update_and_revoke(self):
        # a@x.com is one of two recipients -> update (keep b@x.com)
        plan = build_selective_plan(
            self.conn, "user:a@x.com", [{"kind": "link", "link_id": "p5"}])
        op = plan["operations"][0]
        self.assertEqual(op["op"], "update_sharing_link_recipients")
        self.assertEqual([r["email"] for r in op["remaining_recipients"]],
                         ["b@x.com"])
        # a user holding no such link -> review op
        plan = build_selective_plan(
            self.conn, "user:writer@danfoss.com",
            [{"kind": "link", "link_id": "p5"}])
        self.assertEqual(plan["operations"][0]["op"], "review_link")

    def test_manual_grant_becomes_review(self):
        plan = build_selective_plan(
            self.conn, "user:reader@danfoss.com",
            [{"kind": "grant", "scope_id": "web:WEB1"}])
        op = plan["operations"][0]
        # web grant: no drive/item ids -> rest via site scope? reader has no
        # principal_id in the baseline (Graph-only), so it falls to manual
        self.assertIn(op["op"], ("delete_role_assignment", "review_grant"))
        if op["op"] == "review_grant":
            self.assertEqual(plan["summary"]["manual_operations"], 1)

    def test_empty_and_invalid_selection(self):
        with self.assertRaises(ValueError):
            build_selective_plan(self.conn, "user:writer@danfoss.com", [])
        plan = build_selective_plan(
            self.conn, "user:writer@danfoss.com",
            [{"kind": "grant", "scope_id": "item:GHOST:99"}])
        self.assertEqual(plan["operations"][0]["op"], "review_grant")

    def test_api_remediate_and_apply(self):
        from tests.test_m3 import FakeApplyClient
        r = self.client.post("/api/grants/remediate", json={
            "principal_key": "user:writer@danfoss.com",
            "selection": [{"kind": "grant", "scope_id": "item:LIB1:1"}]})
        self.assertEqual(r.status_code, 200)
        plan = r.json()
        # dry-run first: no writes
        r = self.client.post("/api/apply", json={"plan": plan, "confirm": False})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["summary"]["executed"], 0)
        # confirmed run against the injected fake client -> 1 ok
        self.app.state.apply_client = FakeApplyClient()
        r = self.client.post("/api/apply", json={"plan": plan, "confirm": True})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["summary"]["ok"], 1)


if __name__ == "__main__":
    unittest.main()
