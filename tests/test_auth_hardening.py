"""Tests for P0 auth hardening: corrupt cache recovery and status/logout API."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from core.auth import (
    TokenSession,
    WRITE_GRAPH_SCOPES,
    clear_auth_cache,
    current_auth_status,
)
from server.app import create_app
from store.schema import connect, init_schema


class AuthHardeningTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cache_path = Path(self.tmp.name) / "msal_cache.bin"
        self.db_path = Path(self.tmp.name) / "test.sqlite3"
        conn = connect(self.db_path)
        init_schema(conn)
        conn.close()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_write_graph_scopes_include_write(self) -> None:
        self.assertIn("Files.ReadWrite.All", WRITE_GRAPH_SCOPES)

    def test_corrupt_cache_self_heals_in_status_and_session(self) -> None:
        self.cache_path.write_text("{corrupt-json", encoding="utf-8")

        status = current_auth_status(self.cache_path)
        self.assertFalse(status["signed_in"])
        self.assertTrue(status.get("recovered_corrupt"))
        self.assertFalse(self.cache_path.exists())

        # Re-create corrupt cache and verify TokenSession._application() also recovers
        # Mock PublicClientApplication so offline test runs don't hit login.microsoftonline.com
        self.cache_path.write_text("not json at all", encoding="utf-8")
        session = TokenSession(cache_path=self.cache_path)
        with patch("core.auth.msal.PublicClientApplication", return_value=object()) as mock_pca:
            app = session._application()
        self.assertIsNotNone(app)
        self.assertTrue(mock_pca.called)
        self.assertFalse(self.cache_path.exists())

    def test_clear_auth_cache(self) -> None:
        self.assertFalse(clear_auth_cache(self.cache_path))
        self.cache_path.write_text("{}", encoding="utf-8")
        self.assertTrue(clear_auth_cache(self.cache_path))
        self.assertFalse(self.cache_path.exists())

    def test_auth_status_and_logout_endpoints(self) -> None:
        app = create_app(self.db_path)
        app.state.auth_cache_path = self.cache_path
        client = TestClient(app)

        r1 = client.get("/api/auth/status")
        self.assertEqual(r1.status_code, 200)
        self.assertFalse(r1.json()["signed_in"])

        self.cache_path.write_text("{}", encoding="utf-8")
        r2 = client.post("/api/auth/logout")
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.json()["cleared"])
        self.assertFalse(r2.json()["status"]["signed_in"])
        self.assertFalse(self.cache_path.exists())


if __name__ == "__main__":
    unittest.main()
