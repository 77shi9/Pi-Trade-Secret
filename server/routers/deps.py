"""Shared database and app-state helpers for API routers."""

from __future__ import annotations

import os
import sqlite3
from typing import Any

from fastapi import Request

from store.schema import connect


def open_db(request: Request) -> sqlite3.Connection:
    return connect(request.app.state.db_path)


def site_url_from_conn(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT site_url FROM scan_runs WHERE scan_mode = 'scope_full' "
        "ORDER BY started_at DESC, rowid DESC LIMIT 1"
    ).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT site_url FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1"
        ).fetchone()
    return (row["site_url"] if row else "") or ""


def site_url_from_db(db_path: str) -> str:
    conn = connect(db_path)
    try:
        return site_url_from_conn(conn)
    finally:
        conn.close()


def latest_site_id(conn: sqlite3.Connection) -> str | None:
    row = conn.execute(
        "SELECT site_id FROM scan_runs WHERE scan_mode = 'scope_full' "
        "ORDER BY started_at DESC, rowid DESC LIMIT 1"
    ).fetchone()
    return row["site_id"] if row else None


def db_size_bytes(db_path: str) -> int:
    try:
        size = os.path.getsize(db_path)
        wal = db_path + "-wal"
        if os.path.exists(wal):
            size += os.path.getsize(wal)
        return size
    except OSError:
        return 0


def get_app_registry(request: Request) -> Any:
    return request.app.state.registry
