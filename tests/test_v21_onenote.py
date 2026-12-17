"""v21.6 — share-link resolver tests (pure parsing, no API calls).

Real link from CHAT/round_55: /:o:/r/ native share of a OneNote notebook
container in the SiteAssets library of HMS-HXModelisationSimulationTeam.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from query.onenote import resolve_share_link
from server.app import create_app
from tests.test_m1_scanner import FakeClient

REAL_LINK = ("https://danfoss.sharepoint.com/:o:/r/sites/HMS-HXModelisationSimulationTeam/"
             "SiteAssets/Haiyan%20R_D%20-%20Projects_"
             "?d=w249c84f125344e5ba5bd173164446fdc&csf=1&web=1&e=lAqEPy")


class ResolverTest(unittest.TestCase):
    def test_real_native_share_link(self):
        r = resolve_share_link(REAL_LINK)
        self.assertEqual(r["form"], "native_share")
        self.assertEqual(r["host"], "danfoss.sharepoint.com")
        self.assertEqual(r["site_url"],
                         "https://danfoss.sharepoint.com/sites/HMS-HXModelisationSimulationTeam")
        self.assertEqual(r["site_name"], "HMS-HXModelisationSimulationTeam")
        self.assertEqual(r["library"], "SiteAssets")
        self.assertEqual(r["object_name"], "Haiyan R_D - Projects_")
        self.assertEqual(r["server_relative_path"],
                         "/sites/HMS-HXModelisationSimulationTeam/SiteAssets/Haiyan R_D - Projects_")
        # 存储链接 = 父文件夹（用户确认的正确地址），不是 Notebook 本身
        self.assertEqual(r["storage_url"],
                         "https://danfoss.sharepoint.com/sites/HMS-HXModelisationSimulationTeam/"
                         "SiteAssets")
        self.assertEqual(r["library_url"], r["storage_url"])
        self.assertEqual(r["parent_path"],
                         "/sites/HMS-HXModelisationSimulationTeam/SiteAssets")
        self.assertEqual(r["item_guid"], "w249c84f125344e5ba5bd173164446fdc")
        self.assertTrue("权限校验" in r["notes"])

    def test_view_only_form_nested_object(self):
        # 只读分享（:b:）+ 嵌套子文件夹对象
        r = resolve_share_link(
            "https://contoso.sharepoint.com/:b:/r/sites/TeamX/LibraryY/"
            "SubFolder/Doc%20Name.docx?e=abc")
        self.assertEqual(r["form"], "native_share")
        self.assertEqual(r["site_name"], "TeamX")
        self.assertEqual(r["library"], "LibraryY")
        self.assertEqual(r["object_name"], "SubFolder/Doc Name.docx")
        self.assertEqual(r["server_relative_path"],
                         "/sites/TeamX/LibraryY/SubFolder/Doc Name.docx")

    def test_onedrive_personal_form(self):
        # OneDrive for Business 里的个人笔记本
        r = resolve_share_link(
            "https://contoso-my.sharepoint.com/:o:/r/personal/"
            "yong_hu_contoso_com/Documents/Notebooks/MyNotebook?d=abc123")
        self.assertEqual(r["site_url"],
                         "https://contoso-my.sharepoint.com/personal/yong_hu_contoso_com")
        self.assertEqual(r["library"], "Documents")
        self.assertEqual(r["object_name"], "Notebooks/MyNotebook")
        self.assertEqual(r["server_relative_path"],
                         "/personal/yong_hu_contoso_com/Documents/Notebooks/MyNotebook")
        self.assertEqual(r["storage_url"],
                         "https://contoso-my.sharepoint.com/personal/yong_hu_contoso_com/Documents/Notebooks")

    def test_direct_storage_url_normalized(self):
        r = resolve_share_link(
            "https://danfoss.sharepoint.com/sites/TS/Docs/Confidential/Plan.docx")
        self.assertEqual(r["form"], "direct_url")
        self.assertEqual(r["server_relative_path"], "/sites/TS/Docs/Confidential/Plan.docx")
        self.assertEqual(r["storage_url"],
                         "https://danfoss.sharepoint.com/sites/TS/Docs/Confidential")

    def test_onenote_client_link_rejected_with_clear_message(self):
        with self.assertRaises(ValueError) as ctx:
            resolve_share_link(
                "https://tenant.sharepoint.com/sites/SiteName/_layouts/15/Doc.aspx"
                "?sourcedoc={ABC-123}&file=x.one&action=edit")
        self.assertIn("sourcedoc", str(ctx.exception))
        self.assertIn("/:o:/", str(ctx.exception))

    def test_non_sharepoint_rejected(self):
        with self.assertRaises(ValueError):
            resolve_share_link("https://example.com/some/path")

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            resolve_share_link("")


class NoteResolveApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile
        tmp = tempfile.mkdtemp()
        from scan.scanner import run_scan
        cls.db = str(Path(tmp) / "t.sqlite3")
        run_scan("https://danfoss.sharepoint.com/sites/TS", cls.db, client=FakeClient())
        cls.client = TestClient(create_app(cls.db, "https://danfoss.sharepoint.com/sites/TS"))

    def test_resolve_endpoint(self):
        r = self.client.post("/api/note/resolve", json={"link": REAL_LINK})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["library"], "SiteAssets")
        self.assertIn("storage_url", r.json())

    def test_resolve_endpoint_error_is_400(self):
        r = self.client.post("/api/note/resolve",
                             json={"link": "https://example.com/x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("SharePoint", r.json()["detail"])


if __name__ == "__main__":
    unittest.main()
