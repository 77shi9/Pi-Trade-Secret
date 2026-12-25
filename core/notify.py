"""Notification dispatcher for scheduled compliance scans (stdlib only).

Supports Microsoft Teams incoming webhooks and SMTP email notifications for
new or open high-risk (``critical`` / ``high``) compliance findings.

Environment variables:
  - S3SCOPE_TEAMS_WEBHOOK   Teams incoming webhook URL (JSON MessageCard / AdaptiveCard compatible)
  - S3SCOPE_SMTP_HOST       SMTP server hostname
  - S3SCOPE_SMTP_PORT       SMTP port (default: 587)
  - S3SCOPE_SMTP_USER       Optional SMTP username
  - S3SCOPE_SMTP_PASSWORD   Optional SMTP password
  - S3SCOPE_SMTP_FROM       Sender email address (defaults to S3SCOPE_SMTP_USER)
  - S3SCOPE_SMTP_TO         Comma-separated recipient email addresses
  - S3SCOPE_SMTP_TLS        "1"/"true" to use STARTTLS (default: "1")
  - S3SCOPE_SMTP_SSL        "1"/"true" to use implicit SSL/TLS (default: "0")
"""
from __future__ import annotations

from datetime import datetime, timezone
from email.message import EmailMessage
import json
import os
import smtplib
import sqlite3
from typing import Any, Mapping
import urllib.error
import urllib.request


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def load_notify_config(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Read notification settings from environment variables."""
    src = env if env is not None else os.environ
    webhook = str(src.get("S3SCOPE_TEAMS_WEBHOOK") or "").strip()
    smtp_host = str(src.get("S3SCOPE_SMTP_HOST") or "").strip()
    raw_port = str(src.get("S3SCOPE_SMTP_PORT") or "587").strip()
    try:
        smtp_port = int(raw_port)
    except ValueError:
        smtp_port = 587
    smtp_user = str(src.get("S3SCOPE_SMTP_USER") or "").strip()
    smtp_password = str(src.get("S3SCOPE_SMTP_PASSWORD") or "")
    smtp_from = str(src.get("S3SCOPE_SMTP_FROM") or smtp_user or "").strip()
    smtp_to_raw = str(src.get("S3SCOPE_SMTP_TO") or "").strip()
    smtp_to = [addr.strip() for addr in smtp_to_raw.split(",") if addr.strip()]
    use_ssl = _as_bool(src.get("S3SCOPE_SMTP_SSL"), default=False)
    use_tls = _as_bool(src.get("S3SCOPE_SMTP_TLS"), default=(not use_ssl))
    return {
        "teams_webhook": webhook,
        "smtp_host": smtp_host,
        "smtp_port": smtp_port,
        "smtp_user": smtp_user,
        "smtp_password": smtp_password,
        "smtp_from": smtp_from,
        "smtp_to": smtp_to,
        "smtp_tls": use_tls,
        "smtp_ssl": use_ssl,
    }


def get_notify_status(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Return non-sensitive configuration status for UI/API inspection."""
    cfg = load_notify_config(env)
    return {
        "teams_configured": bool(cfg["teams_webhook"]),
        "email_configured": bool(cfg["smtp_host"] and cfg["smtp_from"] and cfg["smtp_to"]),
        "smtp_host": cfg["smtp_host"] or None,
        "smtp_port": cfg["smtp_port"],
        "recipients_count": len(cfg["smtp_to"]),
    }


def collect_high_risk_findings(
    conn: sqlite3.Connection,
    *,
    site_id: str | None = None,
    zone_id: int | None = None,
    severities: tuple[str, ...] = ("critical", "high"),
    only_new: bool = False,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Query open high-risk findings from SQLite."""
    sevs = tuple(s.lower() for s in severities if s)
    if not sevs:
        return []
    placeholders = ",".join("?" for _ in sevs)
    clauses = [
        "status = 'open'",
        f"LOWER(severity) IN ({placeholders})",
    ]
    params: list[Any] = list(sevs)
    if site_id:
        clauses.append("site_id = ?")
        params.append(site_id)
    if zone_id is not None:
        clauses.append("zone_id = ?")
        params.append(int(zone_id))
    if only_new:
        clauses.append("times_seen = 1")

    sql = (
        "SELECT finding_id, zone_id, site_id, check_run_id, check_mode, checked_at, "
        "       finding_type, severity, object_path, principal_name, principal_email, "
        "       principal_key, roles, link_type, link_scope, times_seen "
        "FROM compliance_findings "
        f"WHERE {' AND '.join(clauses)} "
        "ORDER BY CASE LOWER(severity) WHEN 'critical' THEN 0 WHEN 'high' THEN 1 ELSE 2 END, "
        "         checked_at DESC, finding_id DESC "
        "LIMIT ?"
    )
    params.append(max(1, int(limit)))
    rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def format_notification_message(
    findings: list[dict[str, Any]],
    *,
    title: str | None = None,
    site_url: str | None = None,
) -> tuple[str, str]:
    """Build (subject, plain_text_body) for email and Teams webhook alerts."""
    critical_n = sum(1 for f in findings if str(f.get("severity") or "").lower() == "critical")
    high_n = sum(1 for f in findings if str(f.get("severity") or "").lower() == "high")
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    subject = title or f"[s3scope] 高危权限违规告警：{len(findings)} 项（严重 {critical_n} / 高危 {high_n}）"

    lines = [
        subject,
        f"时间：{now_str}",
    ]
    if site_url:
        lines.append(f"站点：{site_url}")
    lines.append(f"汇总：共 {len(findings)} 项 open 高危违规（critical: {critical_n}, high: {high_n}）")
    lines.append("")

    for idx, f in enumerate(findings[:20], start=1):
        sev = str(f.get("severity") or "").upper()
        ftype = f.get("finding_type") or ""
        path = f.get("object_path") or "(未知路径)"
        who = f.get("principal_email") or f.get("principal_name") or f.get("principal_key") or ""
        link_info = f"{f.get('link_type') or ''}/{f.get('link_scope') or ''}".strip("/")
        detail = who or link_info or f.get("roles") or ""
        lines.append(f"{idx}. [{sev}] {ftype} | {path}" + (f" | {detail}" if detail else ""))

    if len(findings) > 20:
        lines.append(f"... 其余 {len(findings) - 20} 项请在 s3scope 合规中心查看。")

    return subject, "\n".join(lines)


def send_teams_webhook(webhook_url: str, title: str, text: str, *, timeout: int = 15) -> dict[str, Any]:
    """Send a notification payload to a Microsoft Teams incoming webhook."""
    payload = {
        "@type": "MessageCard",
        "@context": "https://schema.org/extensions",
        "themeColor": "D93025",
        "summary": title,
        "title": title,
        "text": text.replace("\n", "\n\n"),
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        return {"ok": 200 <= status < 300, "status": status, "channel": "teams"}


def send_smtp_email(cfg: Mapping[str, Any], subject: str, body: str, *, timeout: int = 20) -> dict[str, Any]:
    """Send a plain-text notification email using SMTP (stdlib)."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["smtp_from"]
    msg["To"] = ", ".join(cfg["smtp_to"])
    msg.set_content(body)

    host = cfg["smtp_host"]
    port = int(cfg["smtp_port"])
    if cfg.get("smtp_ssl"):
        with smtplib.SMTP_SSL(host, port, timeout=timeout) as server:
            if cfg.get("smtp_user"):
                server.login(cfg["smtp_user"], cfg.get("smtp_password") or "")
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=timeout) as server:
            if cfg.get("smtp_tls"):
                server.starttls()
            if cfg.get("smtp_user"):
                server.login(cfg["smtp_user"], cfg.get("smtp_password") or "")
            server.send_message(msg)
    return {"ok": True, "channel": "email", "recipients": list(cfg["smtp_to"])}


def notify_high_risk(
    conn: sqlite3.Connection | None,
    *,
    site_id: str | None = None,
    site_url: str | None = None,
    zone_id: int | None = None,
    only_new: bool = False,
    test_mode: bool = False,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Collect high-risk findings and dispatch notifications to configured channels."""
    cfg = load_notify_config(env)
    teams_ready = bool(cfg["teams_webhook"])
    email_ready = bool(cfg["smtp_host"] and cfg["smtp_from"] and cfg["smtp_to"])

    if test_mode:
        findings = [{
            "severity": "high",
            "finding_type": "test_notification",
            "object_path": "/sites/example/Shared Documents",
            "principal_email": "test@example.com",
        }]
        title = "[s3scope] 测试通知：告警通道连通性校验"
    else:
        if conn is None:
            raise ValueError("conn is required when test_mode is False")
        findings = collect_high_risk_findings(
            conn, site_id=site_id, zone_id=zone_id, only_new=only_new
        )
        title = None

    if not findings and not test_mode:
        return {
            "sent": False,
            "reason": "no_high_risk_findings",
            "findings_count": 0,
            "channels": [],
        }

    if not teams_ready and not email_ready:
        return {
            "sent": False,
            "reason": "no_channels_configured",
            "findings_count": len(findings),
            "channels": [],
        }

    subject, body = format_notification_message(findings, title=title, site_url=site_url)
    channel_results: list[dict[str, Any]] = []
    any_ok = False

    if teams_ready:
        try:
            res = send_teams_webhook(cfg["teams_webhook"], subject, body)
            any_ok = any_ok or bool(res.get("ok"))
            channel_results.append(res)
        except Exception as exc:
            channel_results.append({"ok": False, "channel": "teams", "error": str(exc)})

    if email_ready:
        try:
            res = send_smtp_email(cfg, subject, body)
            any_ok = any_ok or bool(res.get("ok"))
            channel_results.append(res)
        except Exception as exc:
            channel_results.append({"ok": False, "channel": "email", "error": str(exc)})

    return {
        "sent": any_ok,
        "findings_count": len(findings),
        "subject": subject,
        "channels": channel_results,
    }
