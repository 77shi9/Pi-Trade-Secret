"""v20.0 — whitelist compliance tests: schema v5, zones CRUD, compliance
engine (baseline + live), remediation plan, API endpoints, CLI smoke.

All offline: baseline built by the FakeClient scan; live checks reuse the
same canned Graph routes; no real HTTP anywhere.
"""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from cli import main as cli_main
from compliance.engine import (check_zone, compliance_report,
                               compliance_summary, update_finding_status)
from compliance.remediate import build_remediation_plan
from compliance.zones import (add_allow_entry, allowlist_candidates,
                              create_zone, delete_zone, get_zone,
                              import_current_state, list_allowlist, list_zones,
                              update_allow_entry, update_zone, zone_in_baseline)
from query.files import list_folders
from scan.scanner import run_scan
from server.app import create_app
from store.schema import connect, init_schema
from tests.test_m1_scanner import FakeClient

ZONE_PATH = "/sites/TS/Docs/sub"


def _latest_run(conn) -> str:
    return conn.execute(
        "SELECT run_id FROM scan_runs WHERE scan_mode='scope_full' "
        "ORDER BY started_at DESC, rowid DESC LIMIT 1").fetchone()["run_id"]


class ComplianceTestBase(unittest.TestCase):
    """One FakeClient scan shared by the whole suite (read-mostly checks)."""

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

    def setUp(self):
        # scan baseline is shared (read-only); zone registry starts clean
        for table in ("compliance_findings", "zone_allowlist", "protected_zones"):
            self.conn.execute(f"DELETE FROM {table}")
        self.conn.commit()

    def make_zone(self, path=ZONE_PATH, **kwargs) -> int:
        kwargs.setdefault("name", f"zone-{path}")
        zone = create_zone(self.conn, "WEB1", kwargs.pop("name"), path, **kwargs)
        return zone["zone_id"]


class SchemaV5Test(ComplianceTestBase):
    def test_schema_version_and_tables(self):
        from store.schema import SCHEMA_VERSION
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        self.assertEqual(version, SCHEMA_VERSION)
        for table in ("protected_zones", "zone_allowlist", "compliance_findings",
                      "compliance_check_runs", "compliance_seen"):
            self.conn.execute(f"SELECT COUNT(*) FROM {table}")

    def test_effective_scopes_folder(self):
        from compliance.engine import effective_scopes
        keys, root = effective_scopes(self.conn, "WEB1", ZONE_PATH)
        self.assertEqual(keys, ["item:LIB1:1"])
        self.assertEqual(root["object_key"], "item:LIB1:1")

    def test_effective_scopes_inherited_walks_up(self):
        from compliance.engine import effective_scopes
        # /sites/TS/Docs/f1.txt inherits from the unique library
        keys, root = effective_scopes(self.conn, "WEB1", "/sites/TS/Docs/f1.txt")
        self.assertEqual(keys, ["list:LIB1"])
        self.assertIsNone(root["unique_flag"] or None)

    def test_effective_scopes_unknown_path(self):
        from compliance.engine import effective_scopes
        keys, root = effective_scopes(self.conn, "WEB1", "/sites/TS/nope")
        self.assertEqual(keys, [])
        self.assertIsNone(root)


class ZoneCrudTest(ComplianceTestBase):
    def test_create_list_update_delete(self):
        zone_id = self.make_zone(name="核心配方区")
        zones = list_zones(self.conn)
        self.assertEqual(len(zones), 1)
        self.assertEqual(zones[0]["folder_path"], ZONE_PATH)
        updated = update_zone(self.conn, zone_id, link_policy="none",
                              max_role="read", enabled=False,
                              description="测试描述")
        self.assertEqual(updated["link_policy"], "none")
        self.assertEqual(updated["max_role"], "read")
        self.assertFalse(updated["enabled"])
        self.assertEqual(delete_zone(self.conn, zone_id), zone_id)
        self.assertEqual(list_zones(self.conn), [])

    def test_duplicate_path_rejected(self):
        self.make_zone()
        with self.assertRaises(ValueError):
            create_zone(self.conn, "WEB1", "another", ZONE_PATH)

    def test_validation(self):
        with self.assertRaises(ValueError):
            create_zone(self.conn, "WEB1", "bad", ZONE_PATH, link_policy="weird")
        with self.assertRaises(ValueError):
            create_zone(self.conn, "WEB1", "bad", ZONE_PATH, max_role="root")
        with self.assertRaises(ValueError):
            create_zone(self.conn, "WEB1", "", "/sites/TS/x")
        zone_id = self.make_zone()
        with self.assertRaises(ValueError):
            add_allow_entry(self.conn, zone_id, "bad@x.com", "alien")

    def test_allowlist_crud(self):
        zone_id = self.make_zone()
        entry = add_allow_entry(self.conn, zone_id, "writer@danfoss.com", "user",
                                email="writer@danfoss.com", max_role="read")
        self.assertEqual(entry["principal_key"], "user:writer@danfoss.com")
        with self.assertRaises(ValueError):
            add_allow_entry(self.conn, zone_id, "writer@danfoss.com", "user")
        entries = list_allowlist(self.conn, zone_id)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["max_role"], "read")


class BaselineCheckTest(ComplianceTestBase):
    def test_unknown_path_raises(self):
        zone_id = self.make_zone(path="/sites/TS/nonexistent")
        with self.assertRaises(ValueError):
            check_zone(self.conn, zone_id)

    def test_extra_principal_and_link_recipients(self):
        zone_id = self.make_zone(name="sub 区", link_policy="people",
                                 max_role="write")
        report = check_zone(self.conn, zone_id)
        self.assertEqual(report["check_mode"], "baseline")
        self.assertEqual(report["objects_in_zone"], 2)     # sub + f4
        self.assertEqual(report["scopes_checked"], 1)
        by_type = report["by_type"]
        self.assertEqual(by_type.get("extra_principal"), 1)   # writer
        self.assertEqual(by_type.get("disallowed_link"), 1)   # link p5 (a,b)
        writer = next(f for f in report["findings"]
                      if f["finding_type"] == "extra_principal")
        self.assertEqual(writer["principal_email"], "writer@danfoss.com")
        self.assertEqual(writer["severity"], "high")          # write role
        self.assertEqual(writer["roles"], "write")
        link = next(f for f in report["findings"]
                    if f["finding_type"] == "disallowed_link")
        self.assertEqual(link["link_id"], "p5")
        offending = link["detail"]["offending_recipients"]
        self.assertEqual({r["email"] for r in offending},
                         {"a@x.com", "b@x.com"})

    def test_import_current_then_allow_recipients_zero_findings(self):
        zone_id = self.make_zone(name="干净区")
        result = import_current_state(self.conn, zone_id)
        self.assertEqual(result["added"], 1)   # writer (write ceiling)
        entries = {e["principal_key"]: e for e in
                   list_allowlist(self.conn, zone_id)}
        self.assertEqual(entries["user:writer@danfoss.com"]["max_role"], "write")
        # recipients still not allowlisted -> link finding remains
        report = check_zone(self.conn, zone_id)
        self.assertEqual(report["by_type"].get("extra_principal", 0), 0)
        self.assertEqual(report["by_type"].get("disallowed_link"), 1)
        add_allow_entry(self.conn, zone_id, "a@x.com", "user", email="a@x.com")
        add_allow_entry(self.conn, zone_id, "b@x.com", "user", email="b@x.com")
        report = check_zone(self.conn, zone_id)
        self.assertEqual(report["findings_count"], 0)

    def test_excess_role(self):
        zone_id = self.make_zone(name="只读区", max_role="read")
        add_allow_entry(self.conn, zone_id, "writer@danfoss.com", "user",
                        email="writer@danfoss.com", max_role="read")
        add_allow_entry(self.conn, zone_id, "a@x.com", "user", email="a@x.com")
        add_allow_entry(self.conn, zone_id, "b@x.com", "user", email="b@x.com")
        report = check_zone(self.conn, zone_id)
        self.assertEqual(report["by_type"].get("extra_principal", 0), 0)
        self.assertEqual(report["by_type"].get("excess_role"), 1)
        finding = report["findings"][0]
        self.assertEqual(finding["severity"], "medium")
        self.assertEqual(finding["detail"]["allowed_ceiling"], "read")
        self.assertEqual(finding["detail"]["excess_roles"], ["write"])

    def test_site_zone_group_allowlist_and_membership(self):
        zone_id = self.make_zone(path="/sites/TS", name="全站区",
                                 link_policy="none")
        report = check_zone(self.conn, zone_id)
        # web(reader) + spgroup:3(owner) + writer all flagged
        self.assertGreaterEqual(report["by_type"].get("extra_principal", 0), 3)
        # web org link (policy none) + item users link
        self.assertEqual(report["by_type"].get("disallowed_link"), 2)
        sp = next(f for f in report["findings"]
                  if f["principal_key"] == "spgroup:WEB1:3")
        self.assertEqual(sp["severity"], "critical")     # owner role

        # allow the owners group -> group grant OK; member writes via group OK
        add_allow_entry(self.conn, zone_id, "spgroup:3", "spgroup")   # short form -> site-qualified
        # seed a direct grant for the group member (write on the unique folder)
        run_id = _latest_run(self.conn)
        self.conn.execute(
            "INSERT OR REPLACE INTO role_assignments "
            "(scope_id, principal_key, principal_id, roles, permission_id, "
            "first_seen_run_id, last_seen_run_id) VALUES "
            "('item:LIB1:1', 'user:yong.hu@danfoss.com', NULL, 'write', 'p9', "
            "?, ?)", (run_id, run_id))
        self.conn.commit()
        report = check_zone(self.conn, zone_id)
        keys = {f["principal_key"] for f in report["findings"]
                if f["finding_type"] == "extra_principal"}
        self.assertNotIn("spgroup:WEB1:3", keys)
        self.assertNotIn("user:yong.hu@danfoss.com", keys)   # via group
        self.assertIn("user:reader@danfoss.com", keys)
        self.assertIn("user:writer@danfoss.com", keys)
        # remove the seeded grant so later tests see the pristine baseline
        self.conn.execute(
            "DELETE FROM role_assignments WHERE scope_id = 'item:LIB1:1' "
            "AND principal_key = 'user:yong.hu@danfoss.com'")
        self.conn.commit()

    def test_policy_variants(self):
        # policy 'any': org link becomes unverifiable instead of disallowed
        zone_id = self.make_zone(path="/sites/TS", name="any区", link_policy="any")
        report = check_zone(self.conn, zone_id)
        self.assertEqual(report["by_type"].get("unverifiable"), 1)  # org link
        self.assertEqual(report["by_type"].get("disallowed_link"), 1)  # users link

    def test_acknowledged_carry_over(self):
        zone_id = self.make_zone(name="确认区")
        first = check_zone(self.conn, zone_id)
        fid = first["findings"][0]["finding_id"]
        update_finding_status(self.conn, [fid], "acknowledged")
        second = check_zone(self.conn, zone_id)
        self.assertEqual(second["persisted"]["carried_over"], 1)
        # replace-on-recheck assigns new ids; the carried status must survive
        self.assertEqual(second["persisted"]["inserted"], len(second["findings"]))
        self.assertIn("acknowledged",
                      {f["status"] for f in second["findings"]})

    def test_summary_and_report(self):
        self.make_zone(name="汇总区")
        check_zone(self.conn, next(z["zone_id"] for z in list_zones(self.conn)))
        summary = compliance_summary(self.conn, site_id="WEB1")
        self.assertEqual(summary["zones_enabled"], 1)
        self.assertGreater(summary["open_findings"], 0)
        report = compliance_report(self.conn)
        self.assertIn("zones", report)
        self.assertIn("findings", report)
        self.assertGreater(len(report["zones"]), 0)


class RemediationPlanTest(ComplianceTestBase):
    def test_user_grant_removal_plan(self):
        zone_id = self.make_zone(name="清权区")
        report = check_zone(self.conn, zone_id)
        writer = next(f for f in report["findings"]
                      if f["finding_type"] == "extra_principal")
        plan = build_remediation_plan(self.conn, [writer["finding_id"]])
        self.assertEqual(plan["plan_kind"], "zone_compliance")
        self.assertEqual(plan["zone_id"], zone_id)
        op = plan["operations"][0]
        self.assertEqual(op["op"], "delete_role_assignment")
        self.assertEqual(op["method"], "graph")
        self.assertEqual(op["graph_permission_id"], "p4")
        self.assertEqual(op["graph_drive_id"], "DRIVE1")
        self.assertEqual(op["graph_item_id"], "g_sub")
        self.assertIn("ui_links", op)
        self.assertEqual(plan["summary"]["auto_operations"], 1)

    def test_link_plan_revoke_and_update(self):
        zone_id = self.make_zone(name="链接区")
        report = check_zone(self.conn, zone_id)
        link_finding = next(f for f in report["findings"]
                            if f["finding_type"] == "disallowed_link")
        # both recipients offending -> whole link revoke
        plan = build_remediation_plan(self.conn, [link_finding["finding_id"]])
        op = plan["operations"][0]
        self.assertEqual(op["op"], "revoke_sharing_link")
        self.assertEqual(op["method"], "graph")
        self.assertEqual(op["link_id"], "p5")
        # allow one recipient -> recipient update instead of revoke
        add_allow_entry(self.conn, zone_id, "a@x.com", "user", email="a@x.com")
        report = check_zone(self.conn, zone_id)
        link_finding = next(f for f in report["findings"]
                            if f["finding_type"] == "disallowed_link")
        plan = build_remediation_plan(self.conn, [link_finding["finding_id"]])
        op = plan["operations"][0]
        self.assertEqual(op["op"], "update_sharing_link_recipients")
        self.assertEqual([r["email"] for r in op["remaining_recipients"]],
                         ["a@x.com"])

    def test_empty_selection_rejected(self):
        with self.assertRaises(ValueError):
            build_remediation_plan(self.conn, [])
        with self.assertRaises(ValueError):
            build_remediation_plan(self.conn, [99999])


class LiveCheckTest(ComplianceTestBase):
    def test_live_check_zone_folder(self):
        zone_id = self.make_zone(name="实时区")
        report = check_zone(self.conn, zone_id, mode="live", client=FakeClient())
        self.assertEqual(report["check_mode"], "live")
        self.assertEqual(report["scopes_checked"], 1)
        self.assertEqual(report["by_type"].get("extra_principal"), 1)
        self.assertEqual(report["by_type"].get("disallowed_link"), 1)
        # a zone-scan run row is recorded (scan_mode='zone')
        row = self.conn.execute(
            "SELECT scan_mode, status FROM scan_runs WHERE scan_mode = 'zone' "
            "ORDER BY rowid DESC LIMIT 1").fetchone()
        self.assertEqual(row["scan_mode"], "zone")
        self.assertEqual(row["status"], "success")

    def test_live_check_web_scope_falls_back(self):
        zone_id = self.make_zone(path="/sites/TS", name="全站实时区")
        report = check_zone(self.conn, zone_id, mode="live", client=FakeClient())
        self.assertTrue(any("站点级" in n for n in report["live_notes"]))


class ComplianceApiTest(ComplianceTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app = create_app(cls.db_path, "https://danfoss.sharepoint.com/sites/TS",
                             scan_client=FakeClient())
        cls.client = TestClient(cls.app)

    def test_zone_lifecycle_via_api(self):
        r = self.client.post("/api/zones", json={
            "site": "WEB1", "name": "API区", "folder_path": ZONE_PATH,
            "link_policy": "people", "max_role": "write"})
        self.assertEqual(r.status_code, 200)
        zone_id = r.json()["zone_id"]
        # allowlist add via API + duplicate 400 (writer now allowed -> no
        # extra_principal; the link recipients remain the only violation)
        r = self.client.post(f"/api/zones/{zone_id}/allowlist", json={
            "principal_key": "writer@danfoss.com", "principal_type": "user",
            "email": "writer@danfoss.com"})
        self.assertEqual(r.status_code, 200)
        r = self.client.post(f"/api/zones/{zone_id}/allowlist", json={
            "principal_key": "writer@danfoss.com", "principal_type": "user"})
        self.assertEqual(r.status_code, 400)
        # check (baseline)
        r = self.client.post(f"/api/zones/{zone_id}/check", json={})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["by_type"].get("disallowed_link"), 1)
        self.assertEqual(r.json()["by_type"].get("extra_principal", 0), 0)
        # findings list
        r = self.client.get("/api/compliance/findings")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(r.json()["total"], 1)
        findings = r.json()["findings"]
        link = next(f for f in findings
                    if f["finding_type"] == "disallowed_link")
        # remediate the link finding (auto op), then acknowledge it
        r = self.client.post("/api/compliance/remediate",
                             json={"finding_ids": [link["finding_id"]]})
        self.assertEqual(r.status_code, 200)
        plan = r.json()
        self.assertEqual(plan["plan_kind"], "zone_compliance")
        self.assertGreaterEqual(plan["summary"]["auto_operations"], 1)
        r = self.client.post("/api/compliance/findings/status",
                             json={"finding_ids": [link["finding_id"]],
                                   "status": "acknowledged"})
        self.assertEqual(r.status_code, 200)
        # summary + report
        r = self.client.get("/api/compliance/summary")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["zones_enabled"], 1)
        r = self.client.get("/api/compliance/report")
        self.assertEqual(r.status_code, 200)
        # import-current + zone update + delete
        r = self.client.post(f"/api/zones/{zone_id}/import-current")
        self.assertEqual(r.status_code, 200)
        # writer was already allowlisted above -> counted as skipped
        self.assertGreaterEqual(r.json()["added"] + r.json()["skipped"], 1)
        r = self.client.put(f"/api/zones/{zone_id}", json={"max_role": "read"})
        self.assertEqual(r.status_code, 200)
        r = self.client.delete(f"/api/zones/{zone_id}")
        self.assertEqual(r.status_code, 200)

    def test_zone_api_validation(self):
        r = self.client.post("/api/zones", json={
            "site": "WEB1", "name": "x", "folder_path": ZONE_PATH})
        self.assertEqual(r.status_code, 200)
        zone_id = r.json()["zone_id"]
        r = self.client.post("/api/zones", json={
            "site": "WEB1", "name": "y", "folder_path": ZONE_PATH})
        self.assertEqual(r.status_code, 400)  # duplicate path
        r = self.client.post("/api/zones", json={
            "site": "WEB1", "name": "z", "folder_path": ZONE_PATH,
            "link_policy": "bogus"})
        self.assertEqual(r.status_code, 400)
        self.client.delete(f"/api/zones/{zone_id}")


class CliSmokeTest(ComplianceTestBase):
    def test_cli_zone_flow(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(cli_main(["zone", "add", "--name", "CLI区",
                                       "--path", ZONE_PATH,
                                       "--db", self.db_path]), 0)
            out = buf.getvalue()
            self.assertIn("已创建白名单区域", out)
            zone_id = int(out.split("#")[1].split()[0])
            self.assertEqual(cli_main(["zone", "allow", "--zone", str(zone_id),
                                       "--email", "writer@danfoss.com",
                                       "--role", "write",
                                       "--db", self.db_path]), 0)
            self.assertEqual(cli_main(["zone", "check", "--zone", str(zone_id),
                                       "--db", self.db_path]), 0)
            out = buf.getvalue()
            self.assertIn("违规", out)
            self.assertEqual(cli_main(["zone", "findings", "--db", self.db_path]), 0)
            self.assertEqual(cli_main(["zone", "report", "--db", self.db_path]), 0)


class V201FixesTest(ComplianceTestBase):
    """round 46 反馈修复：URL 直贴解析 / 名单编辑 / 底账候选浏览 / 目录搜索。"""

    def test_zone_accepts_pasted_full_url(self):
        # 用户自然形态：完整 URL + %20 编码 + 查询串 + 尾斜杠
        zone = create_zone(self.conn, "WEB1", "URL区",
                           "https://danfoss.sharepoint.com/sites/TS/Docs/sub?x=1")
        self.assertEqual(zone["folder_path"], ZONE_PATH)
        # 尾斜杠 / 已解码空格同路径视为重复
        with self.assertRaises(ValueError):
            create_zone(self.conn, "WEB1", "同路径",
                        f"https://danfoss.sharepoint.com{ZONE_PATH}/")

    def test_update_allow_entry(self):
        zone_id = self.make_zone()
        entry = add_allow_entry(self.conn, zone_id, "writer@danfoss.com", "user",
                                email="writer@danfoss.com")
        updated = update_allow_entry(self.conn, zone_id, entry["entry_id"],
                                     max_role="read", note="临时借调")
        self.assertEqual(updated["max_role"], "read")
        self.assertEqual(updated["note"], "临时借调")
        with self.assertRaises(ValueError):
            update_allow_entry(self.conn, zone_id, entry["entry_id"], max_role="root")
        with self.assertRaises(ValueError):
            update_allow_entry(self.conn, zone_id, 999, max_role="read")

    def test_candidates_from_baseline(self):
        zone_id = self.make_zone()   # /sites/TS/Docs/sub
        cands = allowlist_candidates(self.conn, zone_id)
        user_keys = {c["principal_key"] for c in cands["users"]}
        group_keys = {c["principal_key"] for c in cands["groups"]}
        # 底账成员：reader（web 授权）、writer（sub 授权）、yong.hu（组成员）、a/b（链接）
        self.assertIn("user:writer@danfoss.com", user_keys)
        self.assertIn("user:yong.hu@danfoss.com", user_keys)
        # 组优先：TS Owners 在候选组里，且不在候选用户里（不是 user）
        self.assertIn("spgroup:WEB1:3", group_keys)
        self.assertNotIn("spgroup:WEB1:3", user_keys)
        # 已在名单中的不再出现
        add_allow_entry(self.conn, zone_id, "writer@danfoss.com", "user",
                        email="writer@danfoss.com")
        cands = allowlist_candidates(self.conn, zone_id)
        self.assertNotIn("user:writer@danfoss.com",
                         {c["principal_key"] for c in cands["users"]})
        # 关键字搜索（成员目录/组名）
        cands = allowlist_candidates(self.conn, zone_id, keyword="yong")
        self.assertEqual([c["principal_key"] for c in cands["users"]],
                         ["user:yong.hu@danfoss.com"])

    def test_zone_in_baseline(self):
        zone = get_zone(self.conn, self.make_zone())
        self.assertTrue(zone_in_baseline(self.conn, zone))
        bad = create_zone(self.conn, "WEB1", "错路径", "/sites/TS/Docs/nonexistent")
        self.assertFalse(zone_in_baseline(self.conn, bad))

    def test_list_folders_for_picker(self):
        folders = list_folders(self.conn, keyword="sub", site_id="WEB1")
        paths = [f["path"] for f in folders]
        self.assertIn(ZONE_PATH, paths)
        folders = list_folders(self.conn, keyword="Docs", site_id="WEB1")
        self.assertTrue(any(f["object_type"] == "library" for f in folders))
        self.assertTrue(all(f["object_type"] != "file" for f in folders))

    def test_api_candidates_entries_and_folders(self):
        r = self.client.post("/api/zones", json={
            "site": "WEB1", "name": "修夏区", "folder_path": ZONE_PATH})
        zone_id = r.json()["zone_id"]
        self.assertTrue(r.json()["in_baseline"])
        # 候选列表
        r = self.client.get(f"/api/zones/{zone_id}/candidates")
        self.assertEqual(r.status_code, 200)
        self.assertIn("spgroup:WEB1:3", {c["principal_key"] for c in r.json()["groups"]})
        # 加入后可改上限（PUT）
        r = self.client.post(f"/api/zones/{zone_id}/allowlist", json={
            "principal_key": "writer@danfoss.com", "principal_type": "user",
            "email": "writer@danfoss.com"})
        entry_id = r.json()["entry_id"]
        r = self.client.put(f"/api/zones/{zone_id}/allowlist/{entry_id}",
                            json={"max_role": "read"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["max_role"], "read")
        # 目录搜索端点
        r = self.client.get("/api/folders", params={"site": "WEB1", "keyword": "sub"})
        self.assertEqual(r.status_code, 200)
        self.assertIn(ZONE_PATH, [f["path"] for f in r.json()["folders"]])

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.app = create_app(cls.db_path, "https://danfoss.sharepoint.com/sites/TS",
                             scan_client=FakeClient())
        cls.client = TestClient(cls.app)


if __name__ == "__main__":
    unittest.main()
