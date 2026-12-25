"""Unit tests for core.notify (Teams Webhook & SMTP email alerts)."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.notify import (
    collect_high_risk_findings,
    format_notification_message,
    get_notify_status,
    load_notify_config,
    notify_high_risk,
)
from store.schema import connect, init_schema


class TestNotify(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test.db"
        self.conn = connect(self.db_path)
        init_schema(self.conn)

    def tearDown(self) -> None:
        self.conn.close()
        self.tmpdir.cleanup()

    def _insert_finding(
        self,
        *,
        severity: str,
        status: str = "open",
        times_seen: int = 1,
        path: str = "/sites/demo/Shared Documents/Secret",
        email: str = "alice@example.com",
    ) -> None:
        self.conn.execute(
            "INSERT INTO compliance_findings("
            "zone_id, site_id, check_run_id, check_mode, checked_at, "
            "finding_type, severity, object_path, principal_email, status, times_seen"
            ") VALUES (1, 'site-1', 'run-1', 'baseline', '2026-12-25T00:00:00Z', "
            "'extra_principal', ?, ?, ?, ?, ?)",
            (severity, path, email, status, times_seen),
        )
        self.conn.commit()

    def test_config_and_status(self) -> None:
        env = {
            "S3SCOPE_TEAMS_WEBHOOK": "https://example.invalid/webhook",
            "S3SCOPE_SMTP_HOST": "smtp.example.com",
            "S3SCOPE_SMTP_PORT": "587",
            "S3SCOPE_SMTP_FROM": "noreply@example.com",
            "S3SCOPE_SMTP_TO": "sec1@example.com, sec2@example.com",
        }
        cfg = load_notify_config(env)
        self.assertEqual(cfg["smtp_port"], 587)
        self.assertEqual(cfg["smtp_to"], ["sec1@example.com", "sec2@example.com"])
        status = get_notify_status(env)
        self.assertTrue(status["teams_configured"])
        self.assertTrue(status["email_configured"])
        self.assertEqual(status["recipients_count"], 2)

    def test_collect_high_risk_findings_and_only_new(self) -> None:
        self._insert_finding(severity="critical", times_seen=1)
        self._insert_finding(severity="high", times_seen=3)
        self._insert_finding(severity="medium", times_seen=1)
        self._insert_finding(severity="critical", status="resolved", times_seen=1)

        all_hr = collect_high_risk_findings(self.conn)
        self.assertEqual(len(all_hr), 2)
        self.assertEqual(all_hr[0]["severity"], "critical")

        only_new = collect_high_risk_findings(self.conn, only_new=True)
        self.assertEqual(len(only_new), 1)
        self.assertEqual(only_new[0]["severity"], "critical")

    def test_notify_skips_when_no_findings_or_channels(self) -> None:
        res_empty = notify_high_risk(
            self.conn, env={"S3SCOPE_TEAMS_WEBHOOK": "https://example.invalid/hook"}
        )
        self.assertFalse(res_empty["sent"])
        self.assertEqual(res_empty["reason"], "no_high_risk_findings")

        self._insert_finding(severity="high")
        res_no_ch = notify_high_risk(self.conn, env={})
        self.assertFalse(res_no_ch["sent"])
        self.assertEqual(res_no_ch["reason"], "no_channels_configured")

    def test_notify_dispatches_to_teams_and_email(self) -> None:
        self._insert_finding(severity="critical")
        env = {
            "S3SCOPE_TEAMS_WEBHOOK": "https://example.invalid/hook",
            "S3SCOPE_SMTP_HOST": "smtp.example.com",
            "S3SCOPE_SMTP_FROM": "noreply@example.com",
            "S3SCOPE_SMTP_TO": "sec@example.com",
        }
        with mock.patch("core.notify.send_teams_webhook") as mock_teams, mock.patch(
            "core.notify.send_smtp_email"
        ) as mock_email:
            mock_teams.return_value = {"ok": True, "status": 200, "channel": "teams"}
            mock_email.return_value = {
                "ok": True,
                "channel": "email",
                "recipients": ["sec@example.com"],
            }
            res = notify_high_risk(self.conn, env=env)

        self.assertTrue(res["sent"])
        self.assertEqual(res["findings_count"], 1)
        self.assertEqual(len(res["channels"]), 2)
        mock_teams.assert_called_once()
        mock_email.assert_called_once()

    def test_format_message_truncates_over_20(self) -> None:
        findings = [
            {
                "severity": "high",
                "finding_type": "extra_principal",
                "object_path": f"/sites/demo/doc-{i}",
                "principal_email": f"u{i}@example.com",
            }
            for i in range(25)
        ]
        subject, body = format_notification_message(findings)
        self.assertIn("25 项", subject)
        self.assertIn("其余 5 项", body)


if __name__ == "__main__":
    unittest.main()
