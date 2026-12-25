"""Regression tests for v22.7 saved resolved links & item permission management."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from server.app import create_app
from store.schema import connect, init_schema

TEST_HOST = "contoso" + ".sharepoint.com"


class _FakeGraphClient:
    """Minimal mock for Graph /shares, /permissions, /invite, DELETE."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, object]] = []

    def get_json(self, url: str):
        self.calls.append(("GET", url, None))
        if "/shares/" in url and "/driveItem" in url:
            return {
                "id": "ITEM_ONENOTE_1",
                "name": "Engineering Notebook",
                "parentReference": {"driveId": "DRIVE_DOC_1"},
            }
        if "/drives/DRIVE_DOC_1/items/ITEM_ONENOTE_1/permissions" in url:
            return {
                "value": [
                    {
                        "id": "PERM_DIRECT_1",
                        "roles": ["write"],
                        "grantedToV2": {
                            "user": {
                                "email": "alice@contoso.com",
                                "displayName": "Alice",
                            }
                        },
                    },
                    {
                        "id": "PERM_INHERITED_1",
                        "roles": ["read"],
                        "inheritedFrom": {"path": "/drives/DRIVE_DOC_1/root:"},
                        "grantedToV2": {
                            "user": {
                                "email": "bob@contoso.com",
                                "displayName": "Bob",
                            }
                        },
                    },
                    {
                        "id": "LINK_DIRECT_1",
                        "roles": ["read"],
                        "link": {
                            "type": "view",
                            "scope": "users",
                            "webUrl": f"https://{TEST_HOST}/:o:/g/sites/Eng/Shared%20Documents/Notebook",
                        },
                        "grantedToIdentitiesV2": [
                            {"user": {"email": "carol@contoso.com", "displayName": "Carol"}}
                        ],
                    },
                ]
            }
        raise AssertionError(f"Unexpected GET {url}")

    def post_json(self, url: str, body, **_kwargs):
        self.calls.append(("POST", url, body))
        return {"value": [{"id": "NEW_PERM_99"}]}

    def patch_json(self, url: str, body, **_kwargs):
        self.calls.append(("PATCH", url, body))
        return {"id": "LINK_DIRECT_1", "ok": True}

    def delete(self, url: str, **_kwargs):
        self.calls.append(("DELETE", url, None))
        return None


class NoteLinksApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.sqlite3"
        conn = connect(self.db_path)
        init_schema(conn)
        conn.close()
        self.app = create_app(self.db_path)
        self.fake_client = _FakeGraphClient()
        self.app.state.apply_client = self.fake_client
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_resolve_save_dedup_view_and_delete(self) -> None:
        share_url = (
            f"https://{TEST_HOST}/:o:/r/sites/Eng/Shared%20Documents/"
            "01_Notes/Team%20Notebook?d=w123456&csf=1"
        )
        r1 = self.client.post("/api/note/resolve", json={"link": share_url})
        self.assertEqual(r1.status_code, 200)
        d1 = r1.json()
        self.assertFalse(d1["already_exists"])
        self.assertEqual(d1["server_relative_path"], "/sites/Eng/Shared Documents/01_Notes/Team Notebook")
        self.assertEqual(d1["raw_link"], share_url)
        first_id = d1["link_id"]

        # Same destination via direct URL & different casing must NOT overwrite original
        direct_url = (
            f"https://{TEST_HOST}/sites/eng/Shared%20Documents/01_Notes/team%20notebook"
        )
        r2 = self.client.post("/api/note/resolve", json={"link": direct_url})
        self.assertEqual(r2.status_code, 200)
        d2 = r2.json()
        self.assertTrue(d2["already_exists"])
        self.assertEqual(d2["link_id"], first_id)
        self.assertEqual(d2["raw_link"], share_url)  # original preserved!
        self.assertEqual(d2["form"], "native_share")

        # List & view
        listed = self.client.get("/api/note/links").json()["links"]
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["link_id"], first_id)

        detail = self.client.get(f"/api/note/links/{first_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["object_name"], "01_Notes/Team Notebook")

        # Delete
        deleted = self.client.delete(f"/api/note/links/{first_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get("/api/note/links").json()["links"], [])
        self.assertEqual(self.client.get(f"/api/note/links/{first_id}").status_code, 404)

    def test_live_permissions_grant_and_revoke(self) -> None:
        share_url = (
            f"https://{TEST_HOST}/:o:/r/sites/Eng/Shared%20Documents/Engineering%20Notebook?d=w999"
        )
        saved = self.client.post("/api/note/resolve", json={"link": share_url}).json()
        link_id = saved["link_id"]

        # Auto mode on empty baseline returns not_in_baseline cleanly
        auto_res = self.client.get(f"/api/note/links/{link_id}/permissions?mode=auto").json()
        self.assertEqual(auto_res["source"], "not_in_baseline")

        # Live mode resolves drive/item, caches them, and returns direct + inherited permissions
        live_res = self.client.get(f"/api/note/links/{link_id}/permissions?mode=live").json()
        self.assertEqual(live_res["source"], "live")
        self.assertEqual(live_res["graph_drive_id"], "DRIVE_DOC_1")
        self.assertEqual(live_res["graph_item_id"], "ITEM_ONENOTE_1")
        self.assertEqual(len(live_res["grants"]), 2)
        self.assertEqual(len(live_res["links"]), 1)

        direct = [g for g in live_res["grants"] if not g["inherited"]][0]
        inherited = [g for g in live_res["grants"] if g["inherited"]][0]
        self.assertTrue(direct["removable"])
        self.assertFalse(inherited["removable"])

        # Dry-run grant does not call POST
        dry_grant = self.client.post(
            f"/api/note/links/{link_id}/permissions/grant",
            json={"email": "dave@contoso.com", "roles": "write", "confirm": False},
        ).json()
        self.assertEqual(dry_grant["summary"]["executed"], 0)

        # Confirmed grant executes POST /invite and writes audit_log
        apply_grant = self.client.post(
            f"/api/note/links/{link_id}/permissions/grant",
            json={"email": "dave@contoso.com", "roles": "write", "confirm": True},
        ).json()
        self.assertEqual(apply_grant["summary"]["ok"], 1)

        # Confirmed revoke executes DELETE on both direct grant and sharing link
        revoke_res = self.client.post(
            f"/api/note/links/{link_id}/permissions/revoke",
            json={
                "confirm": True,
                "items": [
                    {
                        "kind": "grant",
                        "permission_id": "PERM_DIRECT_1",
                        "principal_email": "alice@contoso.com",
                        "roles": "write",
                    },
                    {
                        "kind": "link",
                        "link_id": "LINK_DIRECT_1",
                        "link_type": "view",
                        "link_scope": "users",
                    },
                ],
            },
        ).json()
        self.assertEqual(revoke_res["summary"]["ok"], 2)

        # Verify audit_log captured all 3 confirmed write operations
        conn = connect(self.db_path)
        try:
            audit_actions = [
                r["action_type"]
                for r in conn.execute("SELECT action_type FROM audit_log ORDER BY action_id").fetchall()
            ]
        finally:
            conn.close()
        self.assertEqual(
            audit_actions,
            ["grant_permission", "delete_role_assignment", "revoke_sharing_link"],
        )

    def test_batch_resolve_dedup_and_error(self) -> None:
        link_a = f"https://{TEST_HOST}/:o:/r/sites/Eng/Shared%20Documents/Alpha?d=w1"
        link_a_dup = f"https://{TEST_HOST}/sites/eng/Shared%20Documents/alpha"
        link_b = f"https://{TEST_HOST}/:o:/r/sites/Eng/Shared%20Documents/Beta?d=w2"
        bad = "not-a-valid-url"

        resp = self.client.post(
            "/api/note/resolve/batch",
            json={"links": [link_a, "", link_a_dup, link_b, bad]},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["total"], 4)
        self.assertEqual(data["added"], 2)
        self.assertEqual(data["skipped"], 1)
        self.assertEqual(data["failed"], 1)

        listed = self.client.get("/api/note/links").json()["links"]
        self.assertEqual(len(listed), 2)

    def test_remove_recipient_from_multi_person_link(self) -> None:
        share_url = (
            f"https://{TEST_HOST}/:o:/r/sites/Eng/Shared%20Documents/Engineering%20Notebook?d=w999"
        )
        saved = self.client.post("/api/note/resolve", json={"link": share_url}).json()
        link_id = saved["link_id"]

        # Cache Graph IDs via live read
        self.client.get(f"/api/note/links/{link_id}/permissions?mode=live")

        recipients = [
            {"email": "carol@contoso.com", "name": "Carol"},
            {"email": "dave@contoso.com", "name": "Dave"},
        ]

        # Reject removing the last remaining recipient
        bad = self.client.post(
            f"/api/note/links/{link_id}/permissions/remove-recipient",
            json={
                "sharing_link_id": "LINK_DIRECT_1",
                "remove_email": "carol@contoso.com",
                "current_recipients": [recipients[0]],
                "link_type": "view",
                "link_scope": "users",
                "confirm": False,
            },
        )
        self.assertEqual(bad.status_code, 400)

        # Confirmed removal keeps Dave and executes PATCH
        ok = self.client.post(
            f"/api/note/links/{link_id}/permissions/remove-recipient",
            json={
                "sharing_link_id": "LINK_DIRECT_1",
                "remove_email": "carol@contoso.com",
                "current_recipients": recipients,
                "link_type": "view",
                "link_scope": "users",
                "confirm": True,
            },
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["summary"]["ok"], 1)
        patch_calls = [c for c in self.fake_client.calls if c[0] == "PATCH"]
        self.assertEqual(len(patch_calls), 1)
        self.assertEqual(
            patch_calls[0][2]["recipients"],
            [{"@odata.type": "microsoft.graph.sharingRecipient", "email": "dave@contoso.com"}],
        )


if __name__ == "__main__":
    unittest.main()
