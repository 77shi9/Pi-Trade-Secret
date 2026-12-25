"""Scan, overview, members, groups, snapshots, timeline, and file query routes."""

from __future__ import annotations

from datetime import datetime
import json
import threading

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from core.auth import TokenSession
from query.files import file_access, list_folders, list_sites, search_files
from query.offboarding import list_site_members, query_grants
from query.snapshot import (
    create_snapshot,
    delete_snapshot,
    describe_snapshot,
    diff_snapshots,
    list_snapshots,
    rename_snapshot,
)
from query.tree import build_exception_tree
from scan.scanner import run_scan
from server.routers.deps import (
    db_size_bytes,
    latest_site_id,
    open_db,
    site_url_from_db,
)
from server.state import ServerProgressReporter
from store.schema import get_latest_full_runs, spgroup_key

router = APIRouter()


class ScanBody(BaseModel):
    site_url: str | None = None


class SnapshotCreateBody(BaseModel):
    trigger: str = "api"
    name: str | None = None
    notes: str | None = None


class SnapshotMeta(BaseModel):
    name: str | None = None
    notes: str | None = None


class FromRunBody(BaseModel):
    run_id: str | None = None
    name: str | None = None
    notes: str | None = None


@router.get("/api/members")
def members(request: Request, site: str | None = Query(default=None)) -> dict:
    conn = open_db(request)
    try:
        try:
            return list_site_members(conn, site_id=site or None)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.get("/api/groups")
def groups(request: Request, site: str | None = Query(default=None)) -> dict:
    conn = open_db(request)
    try:
        latest_runs = get_latest_full_runs(conn, site or None)
        if not latest_runs:
            return {"groups": [], "total_members": 0}
        run_ph = ",".join("?" for _ in latest_runs)
        rows = conn.execute(
            "SELECT g.site_id, g.group_id, g.group_name, g.description, "
            "(SELECT COUNT(*) FROM site_group_members m "
            " WHERE m.site_id = g.site_id AND m.group_id = g.group_id "
            "   AND m.last_seen_run_id IN (" + run_ph + ")) AS member_count "
            "FROM site_groups g WHERE g.last_seen_run_id IN (" + run_ph + ") "
            + ("AND g.site_id = ? " if site else "") +
            "ORDER BY g.group_id",
            latest_runs + latest_runs + (list((site,)) if site else []),
        ).fetchall()
        members_by_group: dict[tuple, list] = {}
        for m in conn.execute(
            "SELECT site_id, group_id, member_key, member_email, member_name, "
            "member_login, member_type FROM site_group_members "
            "WHERE last_seen_run_id IN (" + run_ph + ") "
            + ("AND site_id = ? " if site else ""),
            latest_runs + (list((site,)) if site else []),
        ).fetchall():
            members_by_group.setdefault((m["site_id"], m["group_id"]), []).append({
                "email": m["member_email"],
                "name": m["member_name"],
                "login": m["member_login"],
                "type": m["member_type"],
            })
        groups_out = []
        total = 0
        for r in rows:
            gid = r["group_id"]
            name = r["group_name"] or ""
            is_system = name.startswith("Limited Access") or name.startswith("SharingLinks.")
            gmembers = members_by_group.get((r["site_id"], gid), [])
            total += len(gmembers)
            groups_out.append({
                "site_id": r["site_id"],
                "group_id": gid,
                "group_name": name,
                "description": r["description"],
                "is_system": is_system,
                "member_count": r["member_count"],
                "members": gmembers,
            })
        run_ph = ",".join("?" for _ in latest_runs)
        for g in groups_out:
            if not g["is_system"]:
                continue
            row = conn.execute(
                "SELECT sl.web_url, sl.link_id, sl.link_type, sl.link_scope "
                "FROM role_assignments ra "
                "JOIN sharing_links sl ON sl.scope_id = ra.scope_id "
                f"WHERE ra.principal_key = ? "
                f"AND ra.last_seen_run_id IN ({run_ph}) "
                f"AND sl.last_seen_run_id IN ({run_ph}) LIMIT 1",
                [spgroup_key(g["site_id"], g["group_id"])]
                + latest_runs + latest_runs,
            ).fetchone()
            if row:
                g["link_url"] = row["web_url"]
                g["link_id"] = row["link_id"]
                g["link_scope"] = row["link_scope"]
        return {"groups": groups_out, "total_members": total}
    finally:
        conn.close()


@router.get("/api/history")
def history(
    request: Request,
    limit: int = Query(default=200, le=500),
    site: str | None = Query(default=None),
) -> dict:
    conn = open_db(request)
    try:
        runs = []
        for row in conn.execute(
            "SELECT run_id, scan_mode, status, started_at, completed_at, "
            "stats_json, errors_json FROM scan_runs WHERE scan_mode = 'scope_full' "
            + ("AND site_id = ? " if site else "")
            + "ORDER BY started_at DESC, rowid DESC LIMIT ?",
            ([site] if site else []) + [limit],
        ).fetchall():
            stats = json.loads(row["stats_json"] or "{}")
            errors = json.loads(row["errors_json"] or "[]")
            runs.append({
                "run_id": row["run_id"],
                "scan_mode": row["scan_mode"],
                "status": row["status"],
                "started_at": row["started_at"],
                "completed_at": row["completed_at"],
                "objects": (stats.get("objects") or {}).get("total"),
                "unique_scopes": (stats.get("unique_scopes") or {}).get("total"),
                "requests": (stats.get("requests") or {}).get("total"),
                "permission_reads": stats.get("permission_reads"),
                "duration_seconds": stats.get("duration_seconds"),
                "error_count": len(errors),
                "errors": errors[:3],
            })
        return {"runs": runs}
    finally:
        conn.close()


@router.get("/api/overview")
def overview(request: Request, site: str | None = Query(default=None)) -> dict:
    conn = open_db(request)
    try:
        status = {
            "schema_version": conn.execute("PRAGMA user_version").fetchone()[0],
        }
        last_run = conn.execute(
            "SELECT run_id, scan_mode, status, started_at, completed_at, "
            "stats_json, errors_json FROM scan_runs WHERE scan_mode = 'scope_full' "
            + ("AND site_id = ? " if site else "")
            + "ORDER BY started_at DESC, rowid DESC LIMIT 1",
            (site,) if site else (),
        ).fetchone()
        site_tables = ("objects", "permission_scopes", "site_groups", "site_group_members")
        scope_tables = ("role_assignments", "sharing_links")
        if site:
            tables = {
                name: conn.execute(
                    f"SELECT COUNT(*) FROM {name} WHERE site_id = ?", (site,)
                ).fetchone()[0]
                for name in site_tables
            }
            tables.update({
                name: conn.execute(
                    f"SELECT COUNT(*) FROM {name} WHERE scope_id IN "
                    "(SELECT scope_id FROM permission_scopes WHERE site_id = ?)",
                    (site,),
                ).fetchone()[0]
                for name in scope_tables
            })
            tables["principals"] = conn.execute(
                "SELECT COUNT(*) FROM principals WHERE last_seen_run_id IN "
                "(SELECT run_id FROM scan_runs WHERE site_id = ? "
                " AND scan_mode = 'scope_full')",
                (site,),
            ).fetchone()[0]
        else:
            tables = {
                name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                for name in site_tables + scope_tables + ("principals",)
            }
        latest_runs = get_latest_full_runs(conn, site or None)
        groups_count = conn.execute(
            "SELECT COUNT(*) FROM site_groups WHERE last_seen_run_id IN ("
            + ",".join("?" for _ in latest_runs) + ")"
            + (" AND site_id = ?" if site else ""),
            latest_runs + ([site] if site else []),
        ).fetchone()[0] if latest_runs else 0
        last_scan_time = last_run["started_at"] if last_run else None
        top_scopes = [
            dict(row)
            for row in conn.execute(
                "SELECT scope_type, root_path, inheriting_count "
                "FROM permission_scopes "
                + ("WHERE site_id = ? " if site else "")
                + "ORDER BY inheriting_count DESC LIMIT 5",
                (site,) if site else (),
            ).fetchall()
        ]
    finally:
        conn.close()

    stats = json.loads(last_run["stats_json"] or "{}") if last_run else {}
    errors = json.loads(last_run["errors_json"] or "[]") if last_run else []
    job = request.app.state.registry.current()
    return {
        "schema_version": status["schema_version"],
        "db_size_bytes": db_size_bytes(request.app.state.db_path),
        "groups_count": groups_count,
        "last_scan_time": last_scan_time,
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


@router.get("/api/members/{email}/grants")
def member_grants(
    request: Request, email: str, site: str | None = Query(default=None)
) -> dict:
    conn = open_db(request)
    try:
        try:
            return query_grants(conn, email, site_id=site or None)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.get("/api/snapshots")
def snapshots_list(request: Request) -> dict:
    conn = open_db(request)
    try:
        return {"snapshots": list_snapshots(conn)}
    finally:
        conn.close()


@router.post("/api/snapshots")
def snapshots_create(
    request: Request, body: SnapshotCreateBody | None = None
) -> dict:
    body = body or SnapshotCreateBody()
    conn = open_db(request)
    try:
        try:
            return create_snapshot(
                conn, trigger=body.trigger, name=body.name, notes=body.notes
            )
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.get("/api/snapshots/diff")
def snapshots_diff(
    request: Request,
    a: int | None = Query(default=None),
    b: int | None = Query(default=None),
    email: str | None = Query(default=None),
) -> dict:
    conn = open_db(request)
    try:
        try:
            return diff_snapshots(conn, a, b, email=email)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.put("/api/snapshots/{snapshot_id}")
def snapshots_rename(
    request: Request, snapshot_id: int, body: SnapshotMeta
) -> dict:
    conn = open_db(request)
    try:
        try:
            return rename_snapshot(conn, snapshot_id, body.name, body.notes)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.delete("/api/snapshots/{snapshot_id}")
def snapshots_delete(request: Request, snapshot_id: int) -> dict:
    conn = open_db(request)
    try:
        try:
            return delete_snapshot(conn, snapshot_id)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.get("/api/snapshots/{snapshot_id}")
def snapshots_detail(request: Request, snapshot_id: int) -> dict:
    conn = open_db(request)
    try:
        try:
            return describe_snapshot(conn, snapshot_id)
        except ValueError as error:
            raise HTTPException(404, str(error))
    finally:
        conn.close()


@router.post("/api/snapshots/from-run")
def snapshots_from_run(request: Request, body: FromRunBody) -> dict:
    """Snapshot the CURRENT state; records the given run as provenance."""
    conn = open_db(request)
    try:
        trigger = f"manual: run {body.run_id}" if body.run_id else "manual"
        try:
            return create_snapshot(
                conn, trigger=trigger, name=body.name, notes=body.notes
            )
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.post("/api/scan")
def scan_start(request: Request, body: ScanBody | None = None) -> dict:
    app_state = request.app.state
    site = (
        (body.site_url if body else None)
        or app_state.default_site_url
        or site_url_from_db(app_state.db_path)
    )
    if not site:
        raise HTTPException(400, "无法确定站点 URL")
    try:
        job = app_state.registry.start(site)
    except RuntimeError as error:
        raise HTTPException(409, str(error))

    def worker():
        session = None if app_state.scan_client else TokenSession()
        client = app_state.scan_client
        reporter = ServerProgressReporter(job)
        try:
            stats = run_scan(
                site,
                app_state.db_path,
                session=session,
                client=client,
                progress=reporter,
            )
            final_status = stats.get("status", "success")
            if final_status == "success":
                job.set_phase("snapshotting")
                from store.schema import connect as _connect

                conn = _connect(app_state.db_path)
                try:
                    snap = create_snapshot(
                        conn,
                        trigger="auto: scan",
                        name=datetime.now().strftime("%Y-%m-%d %H:%M"),
                    )
                    job.update_progress(snapshot_id=snap["snapshot_id"])
                except Exception as snap_error:
                    job.update_progress(snapshot_error=str(snap_error))
                finally:
                    conn.close()
            job.finish(final_status, stats)
        except Exception as error:
            job.set_error(str(error))

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    return {"run_id": job.run_id, "status": job.status, "site_url": site}


@router.get("/api/scans")
def scans_list(request: Request) -> dict:
    return {"scans": request.app.state.registry.list_jobs()}


@router.get("/api/scans/{run_id}")
def scans_detail(request: Request, run_id: str) -> dict:
    job = request.app.state.registry.get(run_id)
    if job is None:
        raise HTTPException(404, f"扫描任务不存在: {run_id}")
    return job.snapshot_state()


@router.get("/api/timeline")
def timeline(request: Request, site: str | None = Query(default=None)) -> dict:
    conn = open_db(request)
    try:
        runs = []
        for row in conn.execute(
            "SELECT run_id, started_at, completed_at, status, stats_json "
            "FROM scan_runs WHERE scan_mode = 'scope_full' "
            + ("AND site_id = ? " if site else "")
            + "ORDER BY started_at, rowid",
            (site,) if site else (),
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
            dict(row)
            for row in conn.execute(
                "SELECT rm.removed_at, rm.run_id, rm.object_type, rm.path, rm.name "
                "FROM object_removals rm "
                "JOIN scan_runs sr ON sr.run_id = rm.run_id "
                + ("WHERE sr.site_id = ? " if site else "")
                + "ORDER BY rm.removed_at DESC, rm.path LIMIT 300",
                (site,) if site else (),
            ).fetchall()
        ]
        return {"runs": runs, "removals": removals, "snapshots": list_snapshots(conn)}
    finally:
        conn.close()


@router.get("/api/sites")
def sites(request: Request) -> dict:
    conn = open_db(request)
    try:
        return {"sites": list_sites(conn)}
    finally:
        conn.close()


@router.get("/api/tree")
def exception_tree(request: Request, site: str | None = Query(default=None)) -> dict:
    """Exception permission tree (resource-manager style, v21.0)."""
    conn = open_db(request)
    try:
        site_id = site or latest_site_id(conn)
        if not site_id:
            raise HTTPException(400, "无法确定站点（请先扫描或选择站点）")
        try:
            return build_exception_tree(conn, site_id)
        except ValueError as error:
            raise HTTPException(400, str(error))
    finally:
        conn.close()


@router.get("/api/files/search")
def files_search(
    request: Request,
    keyword: str,
    site: str | None = Query(default=None),
    limit: int = Query(default=50, le=200),
) -> dict:
    conn = open_db(request)
    try:
        return {
            "files": search_files(conn, keyword, site_id=site or None, limit=limit)
        }
    finally:
        conn.close()


@router.get("/api/files/access")
def files_access(request: Request, key: str) -> dict:
    conn = open_db(request)
    try:
        try:
            return file_access(conn, key)
        except ValueError as error:
            raise HTTPException(404, str(error))
    finally:
        conn.close()


@router.get("/api/folders")
def folders(
    request: Request,
    keyword: str = Query(default=""),
    site: str | None = Query(default=None),
    limit: int = Query(default=20, le=50),
) -> dict:
    conn = open_db(request)
    try:
        return {
            "folders": list_folders(
                conn, keyword=keyword, site_id=site or None, limit=limit
            )
        }
    finally:
        conn.close()
