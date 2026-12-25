"""FastAPI application factory assembling domain APIRouter modules."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from server.routers import compliance, onenote, remediate, scan
from server.state import ScanRegistry
from store.schema import connect, init_schema


def create_app(
    db_path: str | Path,
    site_url: str | None = None,
    *,
    scan_client: Any = None,
    apply_client: Any = None,
    verify_session: Any = None,
) -> FastAPI:
    """Build the API app.

    db_path      : governance SQLite path (created if missing)
    site_url     : default site for scan/verify (fallback: latest scan record)
    scan_client  : injectable client for tests (defaults to real ScHttpClient)
    apply_client : injectable client for apply/verify HTTP calls in tests
    """
    db_path = str(db_path)
    app = FastAPI(title="s3scope 治理平台 API", version="M5")
    app.state.db_path = db_path
    app.state.default_site_url = site_url
    app.state.scan_client = scan_client
    app.state.apply_client = apply_client
    app.state.verify_session = verify_session
    app.state.registry = ScanRegistry()

    # Initialize/migrate schema once at app startup instead of every request.
    init_conn = connect(db_path)
    try:
        init_schema(init_conn)
    finally:
        init_conn.close()

    app.include_router(scan.router)
    app.include_router(compliance.router)
    app.include_router(onenote.router)
    app.include_router(remediate.router)

    web_dist = Path(__file__).resolve().parents[1] / "web" / "dist"
    if web_dist.exists():
        app.mount("/", StaticFiles(directory=str(web_dist), html=True), name="web")

    return app
