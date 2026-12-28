"""FastAPI backend for the SharePoint governance web console.

Routes are split by domain under ``server/routers/``:
  - ``scan``: site overview, scans, snapshots, diff, timeline, tree, groups, members, files
  - ``compliance``: protected whitelist zones, findings, check/summary/history
  - ``onenote``: OneNote / SharePoint sharing link archive, live permissions, batch resolve
  - ``remediate``: plan / apply / undo / audit log

Run locally with:
    python -m server --db output/governance.db --port 8000
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from store.schema import init_schema, open_db

from .routers import compliance, onenote, remediate, scan
from .state import ScanRegistry


def create_app(db_path: Path | str = Path("output/governance.db")) -> FastAPI:
    db = Path(db_path)
    # Run schema init / migration once at startup instead of on every request
    conn = open_db(db)
    try:
        init_schema(conn)
    finally:
        conn.close()

    app = FastAPI(title="SharePoint Permission Governance", version="0.1.0")
    app.state.db_path = db
    app.state.registry = ScanRegistry(db)

    app.include_router(scan.router)
    app.include_router(compliance.router)
    app.include_router(onenote.router)
    app.include_router(remediate.router)

    # Serve built Vue SPA if present (with History-mode fallback, excluding /api/*)
    web_dist = (Path(__file__).resolve().parents[1] / "web" / "dist").resolve()
    index_file = web_dist / "index.html"
    if web_dist.exists() and index_file.is_file():
        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str):
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            if full_path:
                candidate = (web_dist / full_path).resolve()
                if candidate.is_relative_to(web_dist) and candidate.is_file():
                    return FileResponse(candidate)
            return FileResponse(index_file)

    return app


app = create_app()
