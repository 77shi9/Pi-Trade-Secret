"""Remediation plan, apply, verify, undo, audit, and auth routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from core.auth import (
    TokenSession,
    WRITE_GRAPH_SCOPES,
    clear_auth_cache,
    current_auth_status,
)
from core.http import RequestError, ScHttpClient
from query.offboarding import principal_grants
from remediate.apply import execute_plan
from remediate.plan import build_plan
from remediate.selective import build_selective_plan
from remediate.undo import build_undo_plan, undoable_operations
from remediate.verify import verify_user
from server.routers.deps import open_db, site_url_from_conn

router = APIRouter()


class ApplyBody(BaseModel):
    plan: dict
    confirm: bool = False
    site_url: str | None = None


class VerifyBody(BaseModel):
    email: str
    site_url: str | None = None


class UndoBody(BaseModel):
    operation_id: str
    confirm: bool = False


class SelectiveRemediateBody(BaseModel):
    principal_key: str
    selection: list[dict]


@router.get("/api/auth/status")
def auth_status(request: Request) -> dict:
    cache_path = getattr(request.app.state, "auth_cache_path", None)
    return current_auth_status(cache_path)


@router.post("/api/auth/logout")
def auth_logout(request: Request) -> dict:
    cache_path = getattr(request.app.state, "auth_cache_path", None)
    cleared = clear_auth_cache(cache_path)
    return {"cleared": cleared, "status": current_auth_status(cache_path)}


@router.post("/api/plans")
def plans_create(request: Request, body: dict) -> dict:
    email = str(body.get("email") or "").strip()
    if not email:
        raise HTTPException(400, "缺少 email")
    conn = open_db(request)
    try:
        try:
            return build_plan(conn, email)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.post("/api/apply")
def apply_plan(request: Request, body: ApplyBody) -> dict:
    plan = body.plan
    if not plan.get("operations"):
        raise HTTPException(400, "方案中没有操作")
    conn = open_db(request)
    try:
        site_url = (
            body.site_url
            or plan.get("site_url")
            or request.app.state.default_site_url
            or site_url_from_conn(conn)
        )
        if not site_url:
            raise HTTPException(400, "无法确定站点 URL")
        client = request.app.state.apply_client
        if client is None:
            client = ScHttpClient(TokenSession(graph_scopes=WRITE_GRAPH_SCOPES))
        summary = execute_plan(
            plan, conn, site_url, client=client, apply_changes=bool(body.confirm)
        )
    except HTTPException:
        raise
    except RequestError as error:
        raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
    except Exception as error:
        raise HTTPException(500, str(error))
    finally:
        conn.close()
    return {"apply_changes": body.confirm, "summary": summary}


@router.post("/api/verify")
def verify(request: Request, body: VerifyBody) -> dict:
    conn = open_db(request)
    try:
        site = (
            body.site_url
            or request.app.state.default_site_url
            or site_url_from_conn(conn)
        )
    finally:
        conn.close()
    if not site:
        raise HTTPException(400, "无法确定站点 URL")
    session = None if request.app.state.scan_client else TokenSession()
    client = request.app.state.scan_client
    try:
        return verify_user(
            site, request.app.state.db_path, body.email, session=session, client=client
        )
    except RequestError as error:
        raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")


@router.get("/api/undo/operations")
def undo_operations(
    request: Request, limit: int = Query(default=20, le=50)
) -> dict:
    conn = open_db(request)
    try:
        return {"operations": undoable_operations(conn, limit=limit)}
    finally:
        conn.close()


@router.post("/api/undo")
def undo_operation(request: Request, body: UndoBody) -> dict:
    """Reverse one executed cleanup operation (dry-run unless confirm)."""
    conn = open_db(request)
    try:
        try:
            plan = build_undo_plan(conn, body.operation_id)
        except ValueError as error:
            raise HTTPException(400, str(error))
        site_url = plan.get("site_url") or site_url_from_conn(conn)
        if not site_url:
            raise HTTPException(400, "无法确定站点 URL")
        client = request.app.state.apply_client
        if client is None:
            client = ScHttpClient(TokenSession(graph_scopes=WRITE_GRAPH_SCOPES))
        summary = execute_plan(
            plan, conn, site_url, client=client, apply_changes=bool(body.confirm)
        )
        return {"plan": plan, "confirm": bool(body.confirm), "summary": summary}
    except RequestError as error:
        raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(500, str(error))
    finally:
        conn.close()


@router.get("/api/principals/{principal_key}/grants")
def principal_grants_api(
    request: Request,
    principal_key: str,
    site: str | None = Query(default=None),
) -> dict:
    """Unified permission inventory of ANY principal (user / group)."""
    conn = open_db(request)
    try:
        try:
            return principal_grants(conn, principal_key, site_id=site or None)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.post("/api/grants/remediate")
def grants_remediate(request: Request, body: SelectiveRemediateBody) -> dict:
    """Ticked permissions -> cleanup plan (preview; apply needs confirm)."""
    conn = open_db(request)
    try:
        try:
            return build_selective_plan(conn, body.principal_key, body.selection)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.get("/api/audit")
def audit(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    result: str | None = Query(default=None),
    action_type: str | None = Query(default=None),
    target: str | None = Query(default=None),
    site: str | None = Query(default=None),
) -> dict:
    """Governance operation log (paged + filterable)."""
    clauses: list[str] = []
    params: list = []
    if result:
        clauses.append("result = ?")
        params.append(result)
    if action_type:
        clauses.append("action_type = ?")
        params.append(action_type)
    if target:
        escaped_target = (
            target.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        clauses.append("target_email LIKE ? ESCAPE '\\'")
        params.append(f"%{escaped_target}%")
    if site:
        clauses.append("site_id = ?")
        params.append(site)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = open_db(request)
    try:
        total = conn.execute(
            f"SELECT COUNT(*) FROM audit_log {where}", params
        ).fetchone()[0]
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT action_id, acted_at, operation_id, target_email, action_type, "
                "dry_run, result, object_path, principal_key, link_id, "
                "http_method, url, response_status, request_json, error "
                f"FROM audit_log {where} "
                "ORDER BY acted_at DESC, action_id DESC LIMIT ? OFFSET ?",
                params + [limit, offset],
            ).fetchall()
        ]
        action_types = sorted(
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT action_type FROM audit_log "
                "WHERE action_type IS NOT NULL ORDER BY action_type"
            )
            if r[0]
        )
        return {
            "entries": rows,
            "total": total,
            "limit": limit,
            "offset": offset,
            "action_types": action_types,
        }
    finally:
        conn.close()
