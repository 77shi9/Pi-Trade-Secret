"""FastAPI application factory and route definitions (M5 API contract)."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.auth import TokenSession
from core.http import RequestError, ScHttpClient
from compliance.engine import (check_zone, compliance_report,
                               compliance_summary, list_findings,
                               update_finding_status)
from compliance.remediate import build_remediation_plan
from compliance.zones import (add_allow_entry, create_zone, delete_zone,
                              import_current_state, list_allowlist, list_zones,
                              allowlist_candidates, remove_allow_entry,
                              update_allow_entry, update_zone, zone_in_baseline)
from query.files import file_access, list_folders, list_sites, search_files
from query.onenote import (
    build_link_grant_plan, build_link_revoke_plan, delete_resolved_link,
    get_link_permissions, get_resolved_link, list_resolved_links,
    save_resolved_link,
)
from remediate.undo import build_undo_plan, undoable_operations
from query.offboarding import principal_grants
from query.tree import build_exception_tree
from remediate.selective import build_selective_plan
from remediate.apply import execute_plan
from query.offboarding import list_site_members, query_grants
from query.snapshot import (create_snapshot, delete_snapshot, describe_snapshot,
                             diff_snapshots, list_snapshots, rename_snapshot)
from remediate.plan import build_plan
from remediate.verify import verify_user
from scan.scanner import run_scan
from store.schema import connect, get_latest_full_runs, init_schema, spgroup_key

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


class ZoneCheckBody(BaseModel):
    mode: str = "baseline"   # 'baseline' | 'live'


class FindingStatusBody(BaseModel):
    finding_ids: list[int]
    status: str


class RemediateBody(BaseModel):
    finding_ids: list[int]


class NoteResolveBody(BaseModel):
    link: str


class NoteGrantBody(BaseModel):
    email: str
    roles: str = "read"
    confirm: bool = False


class NoteRevokeBody(BaseModel):
    items: list[dict]
    confirm: bool = False


class UndoBody(BaseModel):
    operation_id: str
    confirm: bool = False


class SelectiveRemediateBody(BaseModel):
    principal_key: str
    selection: list[dict]


class AllowUpdateBody(BaseModel):
    max_role: str | None = None
    note: str | None = None
    display_name: str | None = None


# registry is per-app instance (no cross-app shared state)


def _site_url_from_conn(conn) -> str:
    row = conn.execute(
        "SELECT site_url FROM scan_runs WHERE scan_mode = 'scope_full' "
        "ORDER BY started_at DESC, rowid DESC LIMIT 1"
    ).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT site_url FROM scan_runs ORDER BY started_at DESC, rowid DESC LIMIT 1"
        ).fetchone()
    return (row["site_url"] if row else "") or ""


def _site_url_from_db(db_path: str) -> str:
    conn = connect(db_path)
    try:
        return _site_url_from_conn(conn)
    finally:
        conn.close()


def _latest_site_id(conn) -> str | None:
    row = conn.execute(
        "SELECT site_id FROM scan_runs WHERE scan_mode = 'scope_full' "
        "ORDER BY started_at DESC, rowid DESC LIMIT 1").fetchone()
    return row["site_id"] if row else None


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
    registry = ScanRegistry()   # per-app instance (test isolation)
    app.state.db_path = db_path
    app.state.default_site_url = site_url
    app.state.scan_client = scan_client
    app.state.apply_client = apply_client

    # Initialize/migrate schema once at app startup instead of every request.
    _init_conn = connect(db_path)
    try:
        init_schema(_init_conn)
    finally:
        _init_conn.close()

    def open_db():
        return connect(db_path)

    def resolve_site_url(explicit: str | None, conn) -> str:
        if explicit:
            return explicit.rstrip("/")
        site = _site_url_from_conn(conn) or app.state.default_site_url or ""
        if not site:
            raise HTTPException(400, "无法确定站点 URL（数据库无扫描记录，请显式提供）")
        return site.rstrip("/")

    # ------------------------------------------------------------- overview --
    def _db_size_bytes() -> int:
        try:
            size = os.path.getsize(db_path)
            wal = db_path + "-wal"
            if os.path.exists(wal):
                size += os.path.getsize(wal)
            return size
        except OSError:
            return 0

    @app.get("/api/members")
    def members(site: str | None = Query(default=None)) -> dict:
        conn = open_db()
        try:
            try:
                return list_site_members(conn, site_id=site or None)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.get("/api/groups")
    def groups(site: str | None = Query(default=None)) -> dict:
        conn = open_db()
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
                latest_runs + latest_runs + (list((site,)) if site else []),).fetchall()
            # group ids repeat across sites (Owners is 3 on many sites):
            # members must be bucketed per (site, group)
            members_by_group: dict[tuple, list] = {}
            for m in conn.execute(
                "SELECT site_id, group_id, member_key, member_email, member_name, "
                "member_login, member_type FROM site_group_members "
                "WHERE last_seen_run_id IN (" + run_ph + ") "
                + ("AND site_id = ? " if site else ""),
                latest_runs + (list((site,)) if site else []),).fetchall():
                members_by_group.setdefault((m["site_id"], m["group_id"]), []).append({
                    "email": m["member_email"], "name": m["member_name"],
                    "login": m["member_login"], "type": m["member_type"],
                })
            groups = []
            total = 0
            for r in rows:
                gid = r["group_id"]
                name = r["group_name"] or ""
                is_system = name.startswith("Limited Access") or name.startswith("SharingLinks.")
                members = members_by_group.get((r["site_id"], gid), [])
                total += len(members)
                groups.append({
                    "site_id": r["site_id"], "group_id": gid, "group_name": name,
                    "description": r["description"],
                    "is_system": is_system,
                    "member_count": r["member_count"],
                    "members": members,
                })
            # v21.5: for system groups (SharingLinks.*), best-effort match a
            # related sharing link via its own role assignment on a scope
            # that also carries a sharing link. GUIDs in the group name use
            # a different id system than Graph link ids, so this is a
            # relational (scope-level) match, not a name match.
            run_ph = ",".join("?" for _ in latest_runs)
            for g in groups:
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
                    + latest_runs + latest_runs).fetchone()
                if row:
                    g["link_url"] = row["web_url"]
                    g["link_id"] = row["link_id"]
                    g["link_scope"] = row["link_scope"]
            return {"groups": groups, "total_members": total}
        finally:
            conn.close()

    @app.get("/api/history")
    def history(limit: int = Query(default=200, le=500),
                site: str | None = Query(default=None)) -> dict:
        conn = open_db()
        try:
            runs = []
            for row in conn.execute(
                "SELECT run_id, scan_mode, status, started_at, completed_at, "
                "stats_json, errors_json FROM scan_runs WHERE scan_mode = 'scope_full' "
                + ("AND site_id = ? " if site else "")
                + "ORDER BY started_at DESC, rowid DESC LIMIT ?",
                ([site] if site else []) + [limit]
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

    @app.get("/api/overview")
    def overview(site: str | None = Query(default=None)) -> dict:
        conn = open_db()
        try:
            status = {
                "schema_version": conn.execute("PRAGMA user_version").fetchone()[0],
            }
            last_run = conn.execute(
                "SELECT run_id, scan_mode, status, started_at, completed_at, "
                "stats_json, errors_json FROM scan_runs WHERE scan_mode = 'scope_full' "
                + ("AND site_id = ? " if site else "")
                + "ORDER BY started_at DESC, rowid DESC LIMIT 1",
                (site,) if site else ()
            ).fetchone()
            # role_assignments / sharing_links have no site_id column — they
            # are scoped via permission_scopes (site-qualified keys since v6)
            site_tables = ("objects", "permission_scopes", "site_groups",
                           "site_group_members")
            scope_tables = ("role_assignments", "sharing_links")
            if site:
                tables = {name: conn.execute(
                    f"SELECT COUNT(*) FROM {name} WHERE site_id = ?",
                    (site,)).fetchone()[0] for name in site_tables}
                tables.update({name: conn.execute(
                    f"SELECT COUNT(*) FROM {name} WHERE scope_id IN "
                    "(SELECT scope_id FROM permission_scopes WHERE site_id = ?)",
                    (site,)).fetchone()[0] for name in scope_tables})
                tables["principals"] = conn.execute(
                    "SELECT COUNT(*) FROM principals WHERE last_seen_run_id IN "
                    "(SELECT run_id FROM scan_runs WHERE site_id = ? "
                    " AND scan_mode = 'scope_full')", (site,)).fetchone()[0]
            else:
                tables = {name: conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                          for name in site_tables + scope_tables + ("principals",)}
            latest_runs = get_latest_full_runs(conn, site or None)
            groups_count = conn.execute(
                "SELECT COUNT(*) FROM site_groups WHERE last_seen_run_id IN ("
                + ",".join("?" for _ in latest_runs) + ")"
                + (" AND site_id = ?" if site else ""),
                latest_runs + ([site] if site else []),).fetchone()[0] if latest_runs else 0
            last_scan_time = last_run["started_at"] if last_run else None
            top_scopes = [
                dict(row) for row in conn.execute(
                    "SELECT scope_type, root_path, inheriting_count "
                    "FROM permission_scopes "
                    + ("WHERE site_id = ? " if site else "")
                    + "ORDER BY inheriting_count DESC LIMIT 5",
                    (site,) if site else ()
                ).fetchall()
            ]
        finally:
            conn.close()

        stats = json.loads(last_run["stats_json"] or "{}") if last_run else {}
        errors = json.loads(last_run["errors_json"] or "[]") if last_run else []
        job = registry.current()
        return {
            "schema_version": status["schema_version"],
            "db_size_bytes": _db_size_bytes(),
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

    # ------------------------------------------------------------- members --
    @app.get("/api/members/{email}/grants")
    def member_grants(email: str, site: str | None = Query(default=None)) -> dict:
        conn = open_db()
        try:
            try:
                return query_grants(conn, email, site_id=site or None)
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
    def snapshots_create(body: SnapshotCreateBody | None = None) -> dict:
        body = body or SnapshotCreateBody()
        conn = open_db()
        try:
            try:
                return create_snapshot(conn, trigger=body.trigger,
                                       name=body.name, notes=body.notes)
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

    @app.put("/api/snapshots/{snapshot_id}")
    def snapshots_rename(snapshot_id: int, body: SnapshotMeta) -> dict:
        conn = open_db()
        try:
            try:
                return rename_snapshot(conn, snapshot_id, body.name, body.notes)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.delete("/api/snapshots/{snapshot_id}")
    def snapshots_delete(snapshot_id: int) -> dict:
        conn = open_db()
        try:
            try:
                return delete_snapshot(conn, snapshot_id)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.get("/api/snapshots/{snapshot_id}")
    def snapshots_detail(snapshot_id: int) -> dict:
        conn = open_db()
        try:
            try:
                return describe_snapshot(conn, snapshot_id)
            except ValueError as error:
                raise HTTPException(404, str(error))
        finally:
            conn.close()

    @app.post("/api/snapshots/from-run")
    def snapshots_from_run(body: FromRunBody) -> dict:
        """Snapshot the CURRENT state; records the given run as provenance."""
        conn = open_db()
        try:
            trigger = f"manual: run {body.run_id}" if body.run_id else "manual"
            try:
                return create_snapshot(conn, trigger=trigger,
                                       name=body.name, notes=body.notes)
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
        conn = open_db()
        try:
            site_url = (body.site_url or plan.get("site_url")
                        or app.state.default_site_url
                        or _site_url_from_conn(conn))
            if not site_url:
                raise HTTPException(400, "无法确定站点 URL")
            client = app.state.apply_client
            if client is None:
                client = ScHttpClient(TokenSession())
            summary = execute_plan(plan, conn, site_url, client=client,
                                   apply_changes=bool(body.confirm))
        except HTTPException:
            raise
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
        try:
            site = (body.site_url or app.state.default_site_url
                    or _site_url_from_conn(conn))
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
            job = registry.start(site)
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
                final_status = stats.get("status", "success")
                # auto snapshot on success BEFORE marking job finished so
                # polling clients see snapshot_id and committed snapshot data
                if final_status == "success":
                    job.set_phase("snapshotting")
                    conn = open_db()
                    try:
                        from datetime import datetime
                        snap = create_snapshot(
                            conn, trigger="auto: scan",
                            name=datetime.now().strftime("%Y-%m-%d %H:%M"))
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

    @app.get("/api/scans")
    def scans_list() -> dict:
        return {"scans": registry.list_jobs()}

    @app.get("/api/scans/{run_id}")
    def scans_detail(run_id: str) -> dict:
        job = registry.get(run_id)
        if job is None:
            raise HTTPException(404, f"扫描任务不存在: {run_id}")
        return job.snapshot_state()

    # ------------------------------------------------------------ timeline --
    @app.get("/api/timeline")
    def timeline(site: str | None = Query(default=None)) -> dict:
        conn = open_db()
        try:
            runs = []
            for row in conn.execute(
                "SELECT run_id, started_at, completed_at, status, stats_json "
                "FROM scan_runs WHERE scan_mode = 'scope_full' "
                + ("AND site_id = ? " if site else "")
                + "ORDER BY started_at, rowid",
                (site,) if site else ()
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
                    "SELECT rm.removed_at, rm.run_id, rm.object_type, rm.path, rm.name "
                    "FROM object_removals rm "
                    "JOIN scan_runs sr ON sr.run_id = rm.run_id "
                    + ("WHERE sr.site_id = ? " if site else "")
                    + "ORDER BY rm.removed_at DESC, rm.path LIMIT 300",
                    (site,) if site else ()
                ).fetchall()
            ]
            return {"runs": runs, "removals": removals,
                    "snapshots": list_snapshots(conn)}
        finally:
            conn.close()

    # ------------------------------------------------------ sites/files --
    @app.get("/api/sites")
    def sites() -> dict:
        conn = open_db()
        try:
            return {"sites": list_sites(conn)}
        finally:
            conn.close()

    @app.get("/api/tree")
    def exception_tree(site: str | None = Query(default=None)) -> dict:
        """Exception permission tree (resource-manager style, v21.0)."""
        conn = open_db()
        try:
            site_id = site or _latest_site_id(conn)
            if not site_id:
                raise HTTPException(400, "无法确定站点（请先扫描或选择站点）")
            try:
                return build_exception_tree(conn, site_id)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    # ---------------------------------------- note link & permissions (v22.7)
    @app.post("/api/note/resolve")
    def note_resolve(body: NoteResolveBody) -> dict:
        """Resolve share link -> save to resolved_links (no overwrite on duplicate)."""
        conn = open_db()
        try:
            return save_resolved_link(conn, body.link)
        except ValueError as error:
            raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.get("/api/note/links")
    def note_links_list() -> dict:
        conn = open_db()
        try:
            return {"links": list_resolved_links(conn)}
        finally:
            conn.close()

    @app.get("/api/note/links/{link_id}")
    def note_link_detail(link_id: int) -> dict:
        conn = open_db()
        try:
            item = get_resolved_link(conn, link_id)
            if item is None:
                raise HTTPException(404, f"未找到链接记录 #{link_id}")
            return item
        finally:
            conn.close()

    @app.delete("/api/note/links/{link_id}")
    def note_link_delete(link_id: int) -> dict:
        conn = open_db()
        try:
            if not delete_resolved_link(conn, link_id):
                raise HTTPException(404, f"未找到链接记录 #{link_id}")
            return {"deleted": True, "link_id": link_id}
        finally:
            conn.close()

    @app.get("/api/note/links/{link_id}/permissions")
    def note_link_permissions(link_id: int,
                              mode: str = Query(default="auto")) -> dict:
        """Inspect permissions of a saved resolved link (baseline or live Graph)."""
        if mode not in ("auto", "baseline", "live"):
            raise HTTPException(400, "mode 仅支持 auto / baseline / live")
        conn = open_db()
        try:
            client = None
            if mode == "live":
                client = app.state.apply_client or ScHttpClient(TokenSession())
            return get_link_permissions(conn, link_id, mode=mode, client=client)
        except KeyError as error:
            raise HTTPException(404, str(error))
        except ValueError as error:
            raise HTTPException(400, str(error))
        except RequestError as error:
            raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
        finally:
            conn.close()

    @app.post("/api/note/links/{link_id}/permissions/grant")
    def note_link_grant(link_id: int, body: NoteGrantBody) -> dict:
        """Grant read/write permission on a resolved SharePoint/OneNote item."""
        conn = open_db()
        try:
            client = app.state.apply_client
            if client is None and body.confirm:
                client = ScHttpClient(TokenSession())
            plan = build_link_grant_plan(conn, link_id, body.email, body.roles,
                                         client=client)
            if body.confirm and client is None:
                client = ScHttpClient(TokenSession())
            summary = execute_plan(plan, conn, plan["site_url"], client=client,
                                   apply_changes=bool(body.confirm))
            return {"plan": plan, "confirm": bool(body.confirm), "summary": summary}
        except KeyError as error:
            raise HTTPException(404, str(error))
        except ValueError as error:
            raise HTTPException(400, str(error))
        except RequestError as error:
            raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
        finally:
            conn.close()

    @app.post("/api/note/links/{link_id}/permissions/revoke")
    def note_link_revoke(link_id: int, body: NoteRevokeBody) -> dict:
        """Revoke selected direct permissions or sharing links on a resolved item."""
        conn = open_db()
        try:
            client = app.state.apply_client
            if client is None and body.confirm:
                client = ScHttpClient(TokenSession())
            plan = build_link_revoke_plan(conn, link_id, body.items,
                                          client=client)
            if body.confirm and client is None:
                client = ScHttpClient(TokenSession())
            summary = execute_plan(plan, conn, plan["site_url"], client=client,
                                   apply_changes=bool(body.confirm))
            return {"plan": plan, "confirm": bool(body.confirm), "summary": summary}
        except KeyError as error:
            raise HTTPException(404, str(error))
        except ValueError as error:
            raise HTTPException(400, str(error))
        except RequestError as error:
            raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
        finally:
            conn.close()

    # ------------------------------------------------------- undo (v22.3) --
    @app.get("/api/undo/operations")
    def undo_operations(limit: int = Query(default=20, le=50)) -> dict:
        conn = open_db()
        try:
            return {"operations": undoable_operations(conn, limit=limit)}
        finally:
            conn.close()

    @app.post("/api/undo")
    def undo_operation(body: UndoBody) -> dict:
        """Reverse one executed cleanup operation (dry-run unless confirm)."""
        conn = open_db()
        try:
            try:
                plan = build_undo_plan(conn, body.operation_id)
            except ValueError as error:
                raise HTTPException(400, str(error))
            site_url = plan.get("site_url") or _site_url_from_conn(conn)
            if not site_url:
                raise HTTPException(400, "无法确定站点 URL")
            client = app.state.apply_client
            if client is None:
                client = ScHttpClient(TokenSession())
            summary = execute_plan(plan, conn, site_url, client=client,
                                   apply_changes=bool(body.confirm))
            return {"plan": plan, "confirm": bool(body.confirm), "summary": summary}
        except RequestError as error:
            raise HTTPException(502, f"SharePoint/Graph 请求失败: {error}")
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(500, str(error))
        finally:
            conn.close()

    # ------------------------------------------------ selective (v21.1) --
    @app.get("/api/principals/{principal_key}/grants")
    def principal_grants_api(principal_key: str,
                             site: str | None = Query(default=None)) -> dict:
        """Unified permission inventory of ANY principal (user / group)."""
        conn = open_db()
        try:
            try:
                return principal_grants(conn, principal_key, site_id=site or None)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.post("/api/grants/remediate")
    def grants_remediate(body: SelectiveRemediateBody) -> dict:
        """Ticked permissions -> cleanup plan (preview; apply needs confirm)."""
        conn = open_db()
        try:
            try:
                return build_selective_plan(conn, body.principal_key,
                                            body.selection)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.get("/api/files/search")
    def files_search(keyword: str, site: str | None = Query(default=None),
                     limit: int = Query(default=50, le=200)) -> dict:
        conn = open_db()
        try:
            return {"files": search_files(conn, keyword, site_id=site or None,
                                          limit=limit)}
        finally:
            conn.close()

    @app.get("/api/files/access")
    def files_access(key: str) -> dict:
        conn = open_db()
        try:
            try:
                return file_access(conn, key)
            except ValueError as error:
                raise HTTPException(404, str(error))
        finally:
            conn.close()

    # ------------------------------------------------- compliance (v20.0) --
    @app.get("/api/compliance/summary")
    def compliance_summary_api(site: str | None = Query(default=None)) -> dict:
        conn = open_db()
        try:
            return compliance_summary(conn, site_id=site or None)
        finally:
            conn.close()

    @app.get("/api/compliance/findings")
    def compliance_findings(site: str | None = Query(default=None),
                            zone_id: int | None = Query(default=None),
                            status: str | None = Query(default="open"),
                            limit: int = Query(default=500, le=1000)) -> dict:
        conn = open_db()
        try:
            findings = list_findings(conn, site_id=site or None,
                                     zone_id=zone_id, status=status or None,
                                     limit=limit)
            return {"findings": findings, "total": len(findings)}
        finally:
            conn.close()

    @app.post("/api/compliance/findings/status")
    def compliance_finding_status(body: FindingStatusBody) -> dict:
        conn = open_db()
        try:
            try:
                updated = update_finding_status(conn, body.finding_ids, body.status)
            except ValueError as error:
                raise HTTPException(400, str(error))
            return {"updated": updated, "status": body.status}
        finally:
            conn.close()

    @app.post("/api/compliance/remediate")
    def compliance_remediate(body: RemediateBody) -> dict:
        conn = open_db()
        try:
            try:
                return build_remediation_plan(conn, body.finding_ids)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.get("/api/compliance/trend")
    def compliance_trend(site: str | None = Query(default=None),
                         zone_id: int | None = Query(default=None),
                         limit: int = Query(default=60, le=200)) -> dict:
        """Check-run history: when violations appeared/disappeared (v22.2)."""
        conn = open_db()
        try:
            clauses, params = [], []
            if site:
                clauses.append("c.site_id = ?"); params.append(site)
            if zone_id:
                clauses.append("c.zone_id = ?"); params.append(zone_id)
            where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
            params.append(limit)
            rows = [dict(r) for r in conn.execute(
                "SELECT c.checked_at, c.check_mode, c.findings_count, c.critical, "
                "c.high, c.medium, c.new_findings, c.resolved_findings, "
                "z.name AS zone_name FROM compliance_check_runs c "
                "LEFT JOIN protected_zones z ON z.zone_id = c.zone_id "
                f"{where} ORDER BY c.checked_at DESC, c.check_run_id DESC LIMIT ?",
                params)]
            return {"trend": rows, "total": len(rows)}
        finally:
            conn.close()

    @app.get("/api/compliance/report")
    def compliance_report_api(site: str | None = Query(default=None)) -> dict:
        conn = open_db()
        try:
            return compliance_report(conn, site_id=site or None)
        finally:
            conn.close()

    @app.get("/api/zones")
    def zones_list(site: str | None = Query(default=None)) -> dict:
        conn = open_db()
        try:
            zones = list_zones(conn, site_id=site or None)
            for z in zones:
                z["in_baseline"] = zone_in_baseline(conn, z)
            return {"zones": zones}
        finally:
            conn.close()

    @app.post("/api/zones")
    def zones_create(body: ZoneBody) -> dict:
        conn = open_db()
        try:
            site_id = body.site or _latest_site_id(conn)
            if not site_id:
                raise HTTPException(400, "无法确定站点（请先扫描站点或显式传入 site）")
            try:
                zone = create_zone(conn, site_id, body.name, body.folder_path,
                                   link_policy=body.link_policy,
                                   max_role=body.max_role,
                                   description=body.description)
            except ValueError as error:
                raise HTTPException(400, str(error))
            zone["in_baseline"] = zone_in_baseline(conn, zone)
            return zone
        finally:
            conn.close()

    @app.put("/api/zones/{zone_id}")
    def zones_update(zone_id: int, body: ZoneUpdateBody) -> dict:
        conn = open_db()
        try:
            try:
                return update_zone(conn, zone_id, name=body.name,
                                   description=body.description,
                                   link_policy=body.link_policy,
                                   max_role=body.max_role,
                                   enabled=body.enabled)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.delete("/api/zones/{zone_id}")
    def zones_delete(zone_id: int) -> dict:
        conn = open_db()
        try:
            try:
                return {"deleted": delete_zone(conn, zone_id)}
            except ValueError as error:
                raise HTTPException(404, str(error))
        finally:
            conn.close()

    @app.get("/api/zones/{zone_id}/allowlist")
    def allowlist_list(zone_id: int) -> dict:
        conn = open_db()
        try:
            try:
                return {"allowlist": list_allowlist(conn, zone_id)}
            except ValueError as error:
                raise HTTPException(404, str(error))
        finally:
            conn.close()

    @app.post("/api/zones/{zone_id}/allowlist")
    def allowlist_add(zone_id: int, body: AllowlistBody) -> dict:
        conn = open_db()
        try:
            try:
                return add_allow_entry(conn, zone_id, body.principal_key,
                                       body.principal_type,
                                       display_name=body.display_name,
                                       email=body.email, max_role=body.max_role,
                                       note=body.note)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.delete("/api/zones/{zone_id}/allowlist/{entry_id}")
    def allowlist_remove(zone_id: int, entry_id: int) -> dict:
        conn = open_db()
        try:
            try:
                return {"deleted": remove_allow_entry(conn, zone_id, entry_id)}
            except ValueError as error:
                raise HTTPException(404, str(error))
        finally:
            conn.close()

    @app.put("/api/zones/{zone_id}/allowlist/{entry_id}")
    def allowlist_update(zone_id: int, entry_id: int,
                         body: AllowUpdateBody) -> dict:
        conn = open_db()
        try:
            try:
                return update_allow_entry(conn, zone_id, entry_id,
                                          max_role=body.max_role,
                                          note=body.note,
                                          display_name=body.display_name)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.get("/api/zones/{zone_id}/candidates")
    def allowlist_picklist(zone_id: int,
                           keyword: str = Query(default=""),
                           limit: int = Query(default=50, le=100)) -> dict:
        """Browse-and-pick allowlist candidates straight from the baseline."""
        conn = open_db()
        try:
            try:
                return allowlist_candidates(conn, zone_id, keyword, limit=limit)
            except ValueError as error:
                raise HTTPException(404, str(error))
        finally:
            conn.close()

    @app.get("/api/folders")
    def folders(keyword: str = Query(default=""),
                site: str | None = Query(default=None),
                limit: int = Query(default=20, le=50)) -> dict:
        conn = open_db()
        try:
            return {"folders": list_folders(conn, keyword=keyword,
                                            site_id=site or None, limit=limit)}
        finally:
            conn.close()

    @app.post("/api/zones/{zone_id}/import-current")
    def zones_import_current(zone_id: int) -> dict:
        conn = open_db()
        try:
            try:
                return import_current_state(conn, zone_id)
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.post("/api/zones/{zone_id}/check")
    def zones_check(zone_id: int, body: ZoneCheckBody | None = None) -> dict:
        body = body or ZoneCheckBody()
        mode = body.mode if body.mode in ("baseline", "live") else "baseline"
        conn = open_db()
        try:
            try:
                if mode == "live":
                    client = app.state.scan_client
                    if client is None:
                        client = ScHttpClient(TokenSession())
                    return check_zone(conn, zone_id, mode="live", client=client)
                return check_zone(conn, zone_id, mode="baseline")
            except ValueError as error:
                raise HTTPException(400, str(error))
        finally:
            conn.close()

    @app.get("/api/audit")
    def audit(limit: int = Query(default=50, ge=1, le=200),
              offset: int = Query(default=0, ge=0),
              result: str | None = Query(default=None),
              action_type: str | None = Query(default=None),
              target: str | None = Query(default=None),
              site: str | None = Query(default=None)) -> dict:
        """Governance operation log (paged + filterable).

        total = number of rows matching the filters (NOT the page size).
        """
        clauses: list[str] = []
        params: list = []
        if result:
            clauses.append("result = ?"); params.append(result)
        if action_type:
            clauses.append("action_type = ?"); params.append(action_type)
        if target:
            escaped_target = (target.replace("\\", "\\\\")
                              .replace("%", "\\%").replace("_", "\\_"))
            clauses.append("target_email LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped_target}%")
        if site:
            clauses.append("site_id = ?"); params.append(site)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        conn = open_db()
        try:
            total = conn.execute(
                f"SELECT COUNT(*) FROM audit_log {where}", params).fetchone()[0]
            rows = [dict(r) for r in conn.execute(
                "SELECT action_id, acted_at, operation_id, target_email, action_type, "
                "dry_run, result, object_path, principal_key, link_id, "
                "http_method, url, response_status, request_json, error "
                f"FROM audit_log {where} "
                "ORDER BY acted_at DESC, action_id DESC LIMIT ? OFFSET ?",
                params + [limit, offset]).fetchall()]
            action_types = sorted(r[0] for r in conn.execute(
                "SELECT DISTINCT action_type FROM audit_log WHERE action_type IS NOT NULL ORDER BY action_type") if r[0])
            return {"entries": rows, "total": total, "limit": limit,
                    "offset": offset, "action_types": action_types}
        finally:
            conn.close()

    # ------------------------------------------------------- static (M6) --
    web_dist = Path(__file__).resolve().parents[1] / "web" / "dist"
    if web_dist.exists():
        app.mount("/", StaticFiles(directory=str(web_dist), html=True), name="web")

    return app
