"""Tests for portable runtime foundations: unified paths, port fallback, and rotating logs."""

from __future__ import annotations

import logging
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import paths
from server.__main__ import build_uvicorn_log_config, pick_available_port, setup_logging


class PortablePathsTest(unittest.TestCase):
    def test_env_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            custom_db = base / "custom.sqlite3"
            custom_cache = base / "token.bin"
            env = {
                "S3SCOPE_HOME": str(base),
                "S3SCOPE_DB_PATH": str(custom_db),
                "S3SCOPE_CACHE_PATH": str(custom_cache),
            }
            with patch.dict(os.environ, env, clear=False):
                self.assertEqual(paths.data_root(), base)
                self.assertEqual(paths.default_db_path(), custom_db)
                self.assertEqual(paths.default_cache_path(), custom_cache)
                self.assertEqual(paths.logs_dir(), base / "output" / "logs")

    def test_frozen_separates_resources_and_writable_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            bundle_dir = root / "_internal"
            exe_dir = root / "app"
            bundle_dir.mkdir()
            exe_dir.mkdir()
            fake_exe = exe_dir / "s3scope.exe"

            with (
                patch.dict(os.environ, {"S3SCOPE_HOME": "", "S3SCOPE_DB_PATH": "", "S3SCOPE_CACHE_PATH": ""}, clear=False),
                patch.object(sys, "frozen", True, create=True),
                patch.object(sys, "_MEIPASS", str(bundle_dir), create=True),
                patch.object(sys, "executable", str(fake_exe)),
            ):
                self.assertTrue(paths.is_frozen())
                self.assertEqual(paths.resource_root(), bundle_dir)
                self.assertEqual(paths.web_dist_dir(), bundle_dir / "web" / "dist")
                self.assertEqual(paths.data_root(), exe_dir)
                self.assertEqual(paths.default_db_path(), exe_dir / "data" / "governance.sqlite3")
                self.assertEqual(paths.default_cache_path(), exe_dir / ".cache" / "msal_cache.bin")
                self.assertEqual(paths.logs_dir(), exe_dir / "output" / "logs")


class LauncherRuntimeTest(unittest.TestCase):
    def test_pick_available_port_skips_occupied_port(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
            blocker.bind(("127.0.0.1", 0))
            blocker.listen(1)
            occupied_port = blocker.getsockname()[1]

            picked = pick_available_port("127.0.0.1", occupied_port, max_tries=10)
            self.assertNotEqual(picked, occupied_port)
            self.assertGreater(picked, occupied_port)

            with self.assertRaises(RuntimeError):
                pick_available_port("127.0.0.1", occupied_port, max_tries=1)

    def test_setup_logging_and_uvicorn_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp) / "logs"
            log_file = setup_logging(log_dir)
            self.assertEqual(log_file, log_dir / "server.log")

            logger = logging.getLogger("s3scope.test_portable")
            logger.info("便携运行日志测试 OK")

            # Flush and detach our test handler before TemporaryDirectory cleanup on Windows
            pkg_logger = logging.getLogger("s3scope")
            for h in list(pkg_logger.handlers):
                if getattr(h, "baseFilename", None) == str(log_file.resolve()):
                    h.flush()
                    h.close()
                    pkg_logger.removeHandler(h)

            text = log_file.read_text(encoding="utf-8")
            self.assertIn("便携运行日志测试 OK", text)

            cfg = build_uvicorn_log_config(log_file)
            self.assertIn("file", cfg["handlers"])
            self.assertEqual(cfg["handlers"]["file"]["filename"], str(log_file))
            for name in ("uvicorn", "uvicorn.error", "uvicorn.access", "s3scope"):
                self.assertIn("file", cfg["loggers"][name]["handlers"])


if __name__ == "__main__":
    unittest.main()
