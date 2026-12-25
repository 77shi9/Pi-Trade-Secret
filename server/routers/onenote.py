"""OneNote / SharePoint resolved link and item permission routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from core.auth import TokenSession, WRITE_GRAPH_SCOPES
from core.http import RequestError, ScHttpClient
from query.onenote import (
    build_link_grant_plan,
    build_link_remove_recipient_plan,
    build_link_revoke_plan,
    delete_resolved_link,
    get_link_permissions,
    get_resolved_link,
    list_resolved_links,
    save_resolved_link,
    save_resolved_links_batch,
)
from remediate.apply import execute_plan
from server.routers.deps import open_db

router = APIRouter()


class NoteResolveBody(BaseModel):
    link: str


class NoteResolveBatchBody(BaseModel):
    links: list[str]


class NoteGrantBody(BaseModel):
    email: str
    roles: str = "read"
    confirm: bool = False


class NoteRevokeBody(BaseModel):
    items: list[dict]
    confirm: bool = False


class NoteRemoveRecipientBody(BaseModel):
    sharing_link_id: str
    remove_email: str
    current_recipients: list[dict]
    link_type: str | None = None
    link_scope: str | None = None
    confirm: bool = False


@router.post("/api/note/resolve")
def note_resolve(request: Request, body: NoteResolveBody) -> dict:
    """Resolve share link -> save to resolved_links (no overwrite on duplicate)."""
    conn = open_db(request)
    try:
        return save_resolved_link(conn, body.link)
    except ValueError as error:
        raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.post("/api/note/resolve/batch")
def note_resolve_batch(request: Request, body: NoteResolveBatchBody) -> dict:
    """Resolve and import multiple share links without overwriting duplicates."""
    conn = open_db(request)
    try:
        return save_resolved_links_batch(conn, body.links)
    finally:
        conn.close()


@router.get("/api/note/links")
def note_links_list(request: Request) -> dict:
    conn = open_db(request)
    try:
        return {"links": list_resolved_links(conn)}
    finally:
        conn.close()


@router.get("/api/note/links/{link_id}")
def note_link_detail(request: Request, link_id: int) -> dict:
    conn = open_db(request)
    try:
        item = get_resolved_link(conn, link_id)
        if item is None:
            raise HTTPException(404, f"未找到链接记录 #{link_id}")
        return item
    finally:
        conn.close()


@router.delete("/api/note/links/{link_id}")
def note_link_delete(request: Request, link_id: int) -> dict:
    conn = open_db(request)
    try:
        if not delete_resolved_link(conn, link_id):
            raise HTTPException(404, f"未找到链接记录 #{link_id}")
        return {"deleted": True, "link_id": link_id}
    finally:
        conn.close()


@router.get("/api/note/links/{link_id}/permissions")
def note_link_permissions(
    request: Request,
    link_id: int,
    mode: str = Query(default="auto"),
) -> dict:
    """Inspect permissions of a saved resolved link (baseline or live Graph)."""
    if mode not in ("auto", "baseline", "live"):
        raise HTTPException(400, "mode 仅支持 auto / baseline / live")
    conn = open_db(request)
    try:
        client = None
        if mode == "live":
            client = request.app.state.apply_client or ScHttpClient(TokenSession())
        return get_link_permissions(conn, link_id, mode=mode, client=client)
    except KeyError as error:
        raise HTTPException(404, str(error))
    except ValueError as error:
        raise HTTPException(400, str(error))
    except RequestError as error:
        raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
    finally:
        conn.close()


@router.post("/api/note/links/{link_id}/permissions/grant")
def note_link_grant(
    request: Request, link_id: int, body: NoteGrantBody
) -> dict:
    """Grant read/write permission on a resolved SharePoint/OneNote item."""
    conn = open_db(request)
    try:
        client = request.app.state.apply_client
        if client is None and body.confirm:
            client = ScHttpClient(TokenSession(graph_scopes=WRITE_GRAPH_SCOPES))
        plan = build_link_grant_plan(
            conn, link_id, body.email, body.roles, client=client
        )
        if body.confirm and client is None:
            client = ScHttpClient(TokenSession(graph_scopes=WRITE_GRAPH_SCOPES))
        summary = execute_plan(
            plan, conn, plan["site_url"], client=client, apply_changes=bool(body.confirm)
        )
        return {"plan": plan, "confirm": bool(body.confirm), "summary": summary}
    except KeyError as error:
        raise HTTPException(404, str(error))
    except ValueError as error:
        raise HTTPException(400, str(error))
    except RequestError as error:
        raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
    finally:
        conn.close()


@router.post("/api/note/links/{link_id}/permissions/revoke")
def note_link_revoke(
    request: Request, link_id: int, body: NoteRevokeBody
) -> dict:
    """Revoke selected direct permissions or sharing links on a resolved item."""
    conn = open_db(request)
    try:
        client = request.app.state.apply_client
        if client is None and body.confirm:
            client = ScHttpClient(TokenSession(graph_scopes=WRITE_GRAPH_SCOPES))
        plan = build_link_revoke_plan(conn, link_id, body.items, client=client)
        if body.confirm and client is None:
            client = ScHttpClient(TokenSession(graph_scopes=WRITE_GRAPH_SCOPES))
        summary = execute_plan(
            plan, conn, plan["site_url"], client=client, apply_changes=bool(body.confirm)
        )
        return {"plan": plan, "confirm": bool(body.confirm), "summary": summary}
    except KeyError as error:
        raise HTTPException(404, str(error))
    except ValueError as error:
        raise HTTPException(400, str(error))
    except RequestError as error:
        raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
    finally:
        conn.close()


@router.post("/api/note/links/{link_id}/permissions/remove-recipient")
def note_link_remove_recipient(
    request: Request, link_id: int, body: NoteRemoveRecipientBody
) -> dict:
    """Remove a single recipient from a multi-person sharing link."""
    conn = open_db(request)
    try:
        client = request.app.state.apply_client
        if client is None and body.confirm:
            client = ScHttpClient(TokenSession(graph_scopes=WRITE_GRAPH_SCOPES))
        plan = build_link_remove_recipient_plan(
            conn,
            link_id,
            body.sharing_link_id,
            body.remove_email,
            body.current_recipients,
            link_type=body.link_type,
            link_scope=body.link_scope,
            client=client,
        )
        if body.confirm and client is None:
            client = ScHttpClient(TokenSession(graph_scopes=WRITE_GRAPH_SCOPES))
        summary = execute_plan(
            plan, conn, plan["site_url"], client=client, apply_changes=bool(body.confirm)
        )
        return {"plan": plan, "confirm": bool(body.confirm), "summary": summary}
    except KeyError as error:
        raise HTTPException(404, str(error))
    except ValueError as error:
        raise HTTPException(400, str(error))
    except RequestError as error:
        raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
    finally:
        conn.close()
