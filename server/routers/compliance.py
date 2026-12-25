"""Compliance findings, protected zones, allowlist, and notification routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from compliance.engine import (
    check_zone,
    compliance_report,
    compliance_summary,
    list_findings,
    update_finding_status,
)
from compliance.remediate import build_remediation_plan
from compliance.zones import (
    add_allow_entry,
    allowlist_candidates,
    create_zone,
    delete_zone,
    import_current_state,
    list_allowlist,
    list_zones,
    remove_allow_entry,
    update_allow_entry,
    update_zone,
    zone_in_baseline,
)
from core.auth import TokenSession
from core.http import ScHttpClient
from core.notify import get_notify_status, notify_high_risk
from server.routers.deps import latest_site_id, open_db, site_url_from_conn

router = APIRouter()


class ZoneBody(BaseModel):
    site: str | None = None
    name: str
    folder_path: str
    description: str | None = None
    link_policy: str = "people"
    max_role: str = "write"


class ZoneUpdateBody(BaseModel):
    name: str | None = None
    description: str | None = None
    link_policy: str | None = None
    max_role: str | None = None
    enabled: bool | None = None


class AllowlistBody(BaseModel):
    principal_key: str
    principal_type: str = "user"
    display_name: str | None = None
    email: str | None = None
    max_role: str | None = None
    note: str | None = None


class AllowUpdateBody(BaseModel):
    max_role: str | None = None
    note: str | None = None
    display_name: str | None = None


class ZoneCheckBody(BaseModel):
    mode: str = "baseline"   # 'baseline' | 'live'


class FindingStatusBody(BaseModel):
    finding_ids: list[int]
    status: str


class RemediateBody(BaseModel):
    finding_ids: list[int]


@router.get("/api/compliance/summary")
def compliance_summary_api(
    request: Request, site: str | None = Query(default=None)
) -> dict:
    conn = open_db(request)
    try:
        return compliance_summary(conn, site_id=site or None)
    finally:
        conn.close()


@router.get("/api/compliance/findings")
def compliance_findings(
    request: Request,
    site: str | None = Query(default=None),
    zone_id: int | None = Query(default=None),
    status: str | None = Query(default="open"),
    limit: int = Query(default=500, le=1000),
) -> dict:
    conn = open_db(request)
    try:
        findings = list_findings(
            conn,
            site_id=site or None,
            zone_id=zone_id,
            status=status or None,
            limit=limit,
        )
        return {"findings": findings, "total": len(findings)}
    finally:
        conn.close()


@router.post("/api/compliance/findings/status")
def compliance_finding_status(request: Request, body: FindingStatusBody) -> dict:
    conn = open_db(request)
    try:
        try:
            updated = update_finding_status(conn, body.finding_ids, body.status)
        except ValueError as error:
            raise HTTPException(400, str(error))
        return {"updated": updated, "status": body.status}
    finally:
        conn.close()


@router.post("/api/compliance/remediate")
def compliance_remediate(request: Request, body: RemediateBody) -> dict:
    conn = open_db(request)
    try:
        try:
            return build_remediation_plan(conn, body.finding_ids)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.get("/api/compliance/trend")
def compliance_trend(
    request: Request,
    site: str | None = Query(default=None),
    zone_id: int | None = Query(default=None),
    limit: int = Query(default=60, le=200),
) -> dict:
    """Check-run history: when violations appeared/disappeared (v22.2)."""
    conn = open_db(request)
    try:
        clauses, params = [], []
        if site:
            clauses.append("c.site_id = ?")
            params.append(site)
        if zone_id:
            clauses.append("c.zone_id = ?")
            params.append(zone_id)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(limit)
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT c.checked_at, c.check_mode, c.findings_count, c.critical, "
                "c.high, c.medium, c.new_findings, c.resolved_findings, "
                "z.name AS zone_name FROM compliance_check_runs c "
                "LEFT JOIN protected_zones z ON z.zone_id = c.zone_id "
                f"{where} ORDER BY c.checked_at DESC, c.check_run_id DESC LIMIT ?",
                params,
            )
        ]
        return {"trend": rows, "total": len(rows)}
    finally:
        conn.close()


@router.get("/api/compliance/report")
def compliance_report_api(
    request: Request, site: str | None = Query(default=None)
) -> dict:
    conn = open_db(request)
    try:
        return compliance_report(conn, site_id=site or None)
    finally:
        conn.close()


@router.get("/api/compliance/notify/status")
def compliance_notify_status() -> dict:
    return get_notify_status()


@router.post("/api/compliance/notify/test")
def compliance_notify_test(request: Request) -> dict:
    conn = open_db(request)
    try:
        site_url = request.app.state.default_site_url or site_url_from_conn(conn) or None
    finally:
        conn.close()
    return notify_high_risk(None, site_url=site_url, test_mode=True)


@router.get("/api/zones")
def zones_list(request: Request, site: str | None = Query(default=None)) -> dict:
    conn = open_db(request)
    try:
        zones = list_zones(conn, site_id=site or None)
        for z in zones:
            z["in_baseline"] = zone_in_baseline(conn, z)
        return {"zones": zones}
    finally:
        conn.close()


@router.post("/api/zones")
def zones_create(request: Request, body: ZoneBody) -> dict:
    conn = open_db(request)
    try:
        site_id = body.site or latest_site_id(conn)
        if not site_id:
            raise HTTPException(400, "无法确定站点（请先扫描站点或显式传入 site）")
        try:
            zone = create_zone(
                conn,
                site_id,
                body.name,
                body.folder_path,
                link_policy=body.link_policy,
                max_role=body.max_role,
                description=body.description,
            )
        except ValueError as error:
            raise HTTPException(400, str(error))
        zone["in_baseline"] = zone_in_baseline(conn, zone)
        return zone
    finally:
        conn.close()


@router.put("/api/zones/{zone_id}")
def zones_update(request: Request, zone_id: int, body: ZoneUpdateBody) -> dict:
    conn = open_db(request)
    try:
        try:
            return update_zone(
                conn,
                zone_id,
                name=body.name,
                description=body.description,
                link_policy=body.link_policy,
                max_role=body.max_role,
                enabled=body.enabled,
            )
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.delete("/api/zones/{zone_id}")
def zones_delete(request: Request, zone_id: int) -> dict:
    conn = open_db(request)
    try:
        try:
            return {"deleted": delete_zone(conn, zone_id)}
        except ValueError as error:
            raise HTTPException(404, str(error))
    finally:
        conn.close()


@router.get("/api/zones/{zone_id}/allowlist")
def allowlist_list(request: Request, zone_id: int) -> dict:
    conn = open_db(request)
    try:
        try:
            return {"allowlist": list_allowlist(conn, zone_id)}
        except ValueError as error:
            raise HTTPException(404, str(error))
    finally:
        conn.close()


@router.post("/api/zones/{zone_id}/allowlist")
def allowlist_add(request: Request, zone_id: int, body: AllowlistBody) -> dict:
    conn = open_db(request)
    try:
        try:
            return add_allow_entry(
                conn,
                zone_id,
                body.principal_key,
                body.principal_type,
                display_name=body.display_name,
                email=body.email,
                max_role=body.max_role,
                note=body.note,
            )
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.delete("/api/zones/{zone_id}/allowlist/{entry_id}")
def allowlist_remove(request: Request, zone_id: int, entry_id: int) -> dict:
    conn = open_db(request)
    try:
        try:
            return {"deleted": remove_allow_entry(conn, zone_id, entry_id)}
        except ValueError as error:
            raise HTTPException(404, str(error))
    finally:
        conn.close()


@router.put("/api/zones/{zone_id}/allowlist/{entry_id}")
def allowlist_update(
    request: Request, zone_id: int, entry_id: int, body: AllowUpdateBody
) -> dict:
    conn = open_db(request)
    try:
        try:
            return update_allow_entry(
                conn,
                zone_id,
                entry_id,
                max_role=body.max_role,
                note=body.note,
                display_name=body.display_name,
            )
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.get("/api/zones/{zone_id}/candidates")
def allowlist_picklist(
    request: Request,
    zone_id: int,
    keyword: str = Query(default=""),
    limit: int = Query(default=50, le=100),
) -> dict:
    """Browse-and-pick allowlist candidates straight from the baseline."""
    conn = open_db(request)
    try:
        try:
            return allowlist_candidates(conn, zone_id, keyword, limit=limit)
        except ValueError as error:
            raise HTTPException(404, str(error))
    finally:
        conn.close()


@router.post("/api/zones/{zone_id}/import-current")
def zones_import_current(request: Request, zone_id: int) -> dict:
    conn = open_db(request)
    try:
        try:
            return import_current_state(conn, zone_id)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.post("/api/zones/{zone_id}/check")
def zones_check(
    request: Request, zone_id: int, body: ZoneCheckBody | None = None
) -> dict:
    body = body or ZoneCheckBody()
    mode = body.mode if body.mode in ("baseline", "live") else "baseline"
    conn = open_db(request)
    try:
        try:
            if mode == "live":
                client = request.app.state.scan_client
                if client is None:
                    client = ScHttpClient(TokenSession())
                return check_zone(conn, zone_id, mode="live", client=client)
            return check_zone(conn, zone_id, mode="baseline")
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()
