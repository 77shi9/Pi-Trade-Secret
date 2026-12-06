"""FastAPI application factory and route definitions (M5 API contract)."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.auth import TokenSession
from core.http import RequestError, ScHttpClient
from query.offboarding import query_grants
from query.snapshot import create_snapshot, diff_snapshots, list_snapshots
from remediate.apply import execute_plan
from remediate.plan import build_plan
from remediate.verify import verify_user
from scan.scanner import run_scan
from store.schema import connect, get_latest_full_run, init_schema

from server.state import ScanRegistry, ServerProgressReporter


class ApplyBody(BaseModel):
    plan: dict
    confirm: bool = False
    site_url: str | None = None


class VerifyBody(BaseModel):
    email: str
    site_url: str | None = None


class ScanBody(BaseModel):
    site_url: str | None = None


_registry = ScanRegistry()
_scan_thread: threading.Thread | None = None


def _site_url_from_db(db_path: str) -> str:
    conn = connect(db_path)
    try:
        row = conn.execute(
            "SELECT site_url FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1"
        ).fetchone()
        return (row["site_url"] if row else "") or ""
    finally:
        conn.close()


def create_app(db_path: str | Path, site_url: str | None = None, *,
               scan_client: Any = None,
               apply_client: Any = None,
               verify_session: Any = None) -> FastAPI:
    """Build the API app.

    db_path    : governance SQLite path (created if missing)
    site_url   : default site for scan/verify (fallback: latest scan record)
    scan_client: injectable client for tests (defaults to real ScHttpClient)
    apply_client: injectable client for apply/verify HTTP calls in tests
    """
    db_path = str(db_path)
    app = FastAPI(title="s3scope 治理平台 API", version="M5")
    app.state.db_path = db_path
    app.state.default_site_url = site_url
    app.state.scan_client = scan_client
    app.state.apply_client = apply_client

    def open_db():
        conn = connect(db_path)
        init_schema(conn)
        return conn

    def resolve_site_url(explicit: str | None, conn) -> str:
        if explicit:
            return explicit.rstrip("/")
        row = conn.execute(
            "SELECT site_url FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1"
        ).fetchone()
        site = (row["site_url"] if row else "") or app.state.default_site_url or ""
        if not site:
            raise HTTPException(400, "无法确定站点 URL（数据库无扫描记录，请显式提供）")
        return site.rstrip("/")

    # ------------------------------------------------------------- overview --
    @app.get("/api/overview")
    def overview() -> dict:
        conn = open_db()
        try:
            status = {
                "schema_version": conn.execute("PRAGMA user_version").fetchone()[0],
            }
            last_run = conn.execute(
                "SELECT run_id, scan_mode, status, started_at, completed_at, "
                "stats_json, errors_json FROM scan_runs "
                "ORDER BY started_at DESC, rowid DESC LIMIT 1"
            ).fetchone()
            tables = {
                name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                for name in ("objects", "permission_scopes", "role_assignments",
                             "sharing_links", "site_groups", "site_group_members",
                             "principals")
            }
            top_scopes = [
                dict(row) for row in conn.execute(
                    "SELECT scope_type, root_path, inheriting_count "
                    "FROM permission_scopes ORDER BY inheriting_count DESC LIMIT 10"
                ).fetchall()
            ]
        finally:
            conn.close()

        stats = json.loads(last_run["stats_json"] or "{}") if last_run else {}
        errors = json.loads(last_run["errors_json"] or "[]") if last_run else []
        job = _registry.current()
        return {
            "schema_version": status["schema_version"],
            "tables": tables,
            "last_run": {
                "run_id": last_run["run_id"],
                "status": last_run["status"],
                "started_at": last_run["started_at"],
                "completed_at": last_run["completed_at"],
                "objects": stats.get("objects"),
                "unique_scopes": stats.get("unique_scopes"),
                "inheritance_rate": stats.get("inheritance_rate"),
                "requests": stats.get("requests"),
                "stage_seconds": stats.get("stage_seconds"),
                "error_count": len(errors),
            } if last_run else None,
            "top_scopes": top_scopes,
            "scan_running": bool(job and job.status == "running"),
        }

    # ------------------------------------------------------------- members --
    @app.get("/api/members/{email}/grants")
    def member_grants(email: str) -> dict:
        conn = open_db()
        try:
            try:
                return query_grants(conn, email)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    # ----------------------------------------------------------- snapshots --
    @app.get("/api/snapshots")
    def snapshots_list() -> dict:
        conn = open_db()
        try:
            return {"snapshots": list_snapshots(conn)}
        finally:
            conn.close()

    @app.post("/api/snapshots")
    def snapshots_create(body: dict | None = None) -> dict:
        trigger = (body or {}).get("trigger", "api")
        conn = open_db()
        try:
            try:
                return create_snapshot(conn, trigger=str(trigger))
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.get("/api/snapshots/diff")
    def snapshots_diff(a: int | None = Query(default=None),
                       b: int | None = Query(default=None),
                       email: str | None = Query(default=None)) -> dict:
        conn = open_db()
        try:
            try:
                return diff_snapshots(conn, a, b, email=email)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    # --------------------------------------------------------------- plans --
    @app.post("/api/plans")
    def plans_create(body: dict) -> dict:
        email = str(body.get("email") or "").strip()
        if not email:
            raise HTTPException(400, "缺少 email")
        conn = open_db()
        init_schema(conn)
        try:
            try:
                return build_plan(conn, email)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.post("/api/apply")
    def apply_plan(body: ApplyBody) -> dict:
        plan = body.plan
        if not plan.get("operations"):
            raise HTTPException(400, "方案中没有操作")
        site_url = (body.site_url or plan.get("site_url")
                    or app.state.default_site_url or "")
        if not site_url:
            conn = open_db()
            try:
                site_url = _site_url_from_db(app.state.db_path)
            finally:
                conn.close()
        if not site_url:
            raise HTTPException(400, "无法确定站点 URL")

        conn = open_db()
        init_schema(conn)
        try:
            client = app.state.apply_client
            if client is None:
                from remediate.apply import _get_digest  # noqa: F401  (availability)
                client = ScHttpClient(TokenSession())
            summary = execute_plan(plan, conn, site_url, client=client,
                                   apply_changes=bool(body.confirm))
        except RequestError as error:
            raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
        except Exception as error:
            raise HTTPException(500, str(error))
        finally:
            conn.close()
        return {"apply_changes": body.confirm, "summary": summary}

    # -------------------------------------------------------------- verify --
    @app.post("/api/verify")
    def verify(body: VerifyBody) -> dict:
        conn = open_db()
        init_schema(conn)
        try:
            site = (body.site_url or app.state.default_site_url
                    or _site_url_from_db(app.state.db_path))
        finally:
            conn.close()
        if not site:
            raise HTTPException(400, "无法确定站点 URL")
        # verify performs a full rescan: it needs a GET-capable client
        session = None if app.state.scan_client else TokenSession()
        client = app.state.scan_client
        try:
            return verify_user(site, app.state.db_path, body.email,
                               session=session, client=client)
        except RequestError as error:
            raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")

    # ---------------------------------------------------------------- scan --
    @app.post("/api/scan")
    def scan_start(body: ScanBody | None = None) -> dict:
        site = ((body.site_url if body else None) or app.state.default_site_url
                or _site_url_from_db(app.state.db_path))
        if not site:
            raise HTTPException(400, "无法确定站点 URL")
        try:
            job = _registry.start(site)
        except RuntimeError as error:
            raise HTTPException(409, str(error))

        def worker():
            session = None if app.state.scan_client else TokenSession()
            client = app.state.scan_client
            reporter = ServerProgressReporter(job)
            try:
                stats = run_scan(site, app.state.db_path,
                                 session=session, client=client,
                                 progress=reporter)
                job.finish(stats.get("status", "success"), stats)
            except Exception as error:
                job.set_error(str(error))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return {"run_id": job.run_id, "status": job.status, "site_url": site}

    @app.get("/api/scans")
    def scans_list() -> dict:
        return {"scans": _registry.list_jobs()}

    @app.get("/api/scans/{run_id}")
    def scans_detail(run_id: str) -> dict:
        job = _registry.get(run_id)
        if job is None:
            raise HTTPException(404, f"扫描任务不存在: {run_id}")
        return job.snapshot_state()

    # ------------------------------------------------------------ timeline --
    @app.get("/api/timeline")
    def timeline() -> dict:
        conn = open_db()
        try:
            runs = []
            for row in conn.execute(
                "SELECT run_id, started_at, completed_at, status, stats_json "
                "FROM scan_runs WHERE scan_mode = 'scope_full' "
                "ORDER BY started_at, rowid"
            ).fetchall():
                stats = json.loads(row["stats_json"] or "{}")
                runs.append({
                    "run_id": row["run_id"],
                    "started_at": row["started_at"],
                    "status": row["status"],
                    "objects": (stats.get("objects") or {}).get("total"),
                    "unique_scopes": (stats.get("unique_scopes") or {}).get("total"),
                    "inheritance_rate": stats.get("inheritance_rate"),
                })
            removals = [
                dict(row) for row in conn.execute(
                    "SELECT removed_at, object_type, path, name FROM object_removals "
                    "ORDER BY removed_at DESC, path LIMIT 300"
                ).fetchall()
            ]
            return {"runs": runs, "removals": removals,
                    "snapshots": list_snapshots(conn)}
        finally:
            conn.close()

    # ------------------------------------------------------- static (M6) --
    web_dist = Path(__file__).resolve().parents[1] / "web" / "dist"
    if web_dist.exists():
        app.mount("/", StaticFiles(directory=str(web_dist), html=True), name="web")

    return app
