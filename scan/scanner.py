"""M1 scanner orchestration: Phase 1 discovery + Phase 2 expansion -> SQLite.

Run flow (all endpoints proven by m0/m0b):

    Phase 1  Graph site -> drives -> list GUIDs -> REST items (flags only)
             + REST web/site-list flags + site groups & members
    Phase 2  Graph delta (path->id map, one per library)
             + Graph permissions ONLY for unique scopes (site/library/item)
             - entries without inheritedFrom -> direct grants of that scope
             - entries with    inheritedFrom -> site ('web:{siteId}') scope grants
             - link entries     -> sharing_links (full recipient list kept)

The scanner never reads permissions for inherited objects — that is the
whole point of the permission-scope model. API requests are counted per
category for the M4 research comparison.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.auth import TokenSession
from core.http import ScHttpClient
from scan import discovery, expansion
from scan.progress import ProgressReporter
from scan.persist import RunWriter
from store.schema import connect, init_schema

LOGGER = logging.getLogger("s3scope.scanner")

# Below this many unique scopes, resolving Graph ids lazily (one path lookup
# per scope) beats building a full delta map (one page per 200 objects).
# Production evidence: BPHE site, 101 scopes needed 101 lookups while the
# delta equivalent cost ~1014 requests (202k objects / 200 per page).
LAZY_ID_THRESHOLD = 300
MAX_WORKERS = 4   # parallel path lookups / group member fetches

STAGE_LABELS = {
    "graph_site": "graph_site",
    "graph_drives": "graph_drives",
    "graph_drive_root": "graph_drive_root",
    "graph_delta": "id_map",
    "graph_path_lookup": "id_map",
    "graph_permissions": "permissions",
    "graph_batch": "permissions",
    "sp_web": "site_info",
    "sp_list": "libraries",
    "sp_items": "file_enumeration",
    "sp_groups": "groups",
    "sp_group_users": "groups",
}


def _classify(url: str) -> str:
    if "/root/delta" in url:
        return "graph_delta"
    if "/permissions" in url:
        return "graph_permissions"
    if "/$batch" in url:
        return "graph_batch"
    if "/root:/" in url:
        return "graph_path_lookup"
    if "/sitegroups(" in url:
        return "sp_group_users"
    if "/sitegroups" in url:
        return "sp_groups"
    if "/items?" in url:
        return "sp_items"
    if "/lists('" in url:
        return "sp_list"
    if "/_api/web" in url:
        return "sp_web"
    if "/root?" in url:
        return "graph_drive_root"
    if "/drives" in url:
        return "graph_drives"
    if "graph.microsoft.com" in url and "/sites/" in url:
        return "graph_site"
    return "other"


class CountingClient:
    """Wraps ScHttpClient (or any client) and counts requests per category,
    accumulating wall-clock time per category (persisted to scan stats so
    stage costs are comparable across runs — e.g. before/after v9.0)."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self._lock = threading.Lock()
        self.counts: Counter[str] = Counter()
        self.elapsed: Counter[str] = Counter()

    def _timed(self, category: str, call):
        started = time.perf_counter()
        result = call()
        with self._lock:
            self.counts[category] += 1
            self.elapsed[category] += time.perf_counter() - started
        return result

    def get_json(self, url: str, **kwargs: Any) -> Any:
        return self._timed(_classify(url), lambda: self._inner.get_json(url, **kwargs))

    @property
    def supports_batch(self) -> bool:
        return hasattr(self._inner, "batch_json")

    def batch_json(self, requests: list[dict]) -> list[dict]:
        return self._timed("graph_batch", lambda: self._inner.batch_json(requests))

    def pages(self, url: str, **kwargs: Any):
        import time as _time
        category = _classify(url)
        generator = self._inner.pages(url, **kwargs)
        while True:
            started = _time.perf_counter()
            try:
                page = next(generator)
            except StopIteration:
                with self._lock:
                    self.elapsed[category] += _time.perf_counter() - started
                return
            with self._lock:
                self.elapsed[category] += _time.perf_counter() - started
                self.counts[category] += 1
            yield page

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def run_scan(site_url: str, db_path: str | Path, *,
             session: TokenSession | None = None,
             client: Any | None = None,
             progress: ProgressReporter | None = None) -> dict:
    """Run a full two-phase scan and persist the governance baseline."""
    started = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:6]

    session = session or TokenSession()
    inner_client = client or ScHttpClient(session)
    counting = CountingClient(inner_client)
    progress = progress or ProgressReporter()
    executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)

    conn = connect(db_path)
    writer: RunWriter | None = None
    try:
        init_schema(conn)
        site_url = site_url.rstrip("/")
        result = discovery.discover(counting, site_url, progress=progress,
                                    executor=executor)

        writer = RunWriter(conn, run_id, "scope_full", result["site_id"],
                           site_url, result["graph_site_id"])
        writer.start(started_at)
        writer.write_site({
            "Title": result["site_title"],
            "ServerRelativeUrl": result["site_path"],
            "unique": result["site_unique"],
        })
        for library in result["libraries"]:
            writer.write_library(library)
            writer.write_items(library["list_guid"], result["items"].get(library["list_guid"], []))
        writer.write_groups(result["groups"])

        # ---- Phase 2: expansion of unique scopes only -------------------------
        errors: list[dict] = list(result["errors"])
        total_unique_scopes = sum(
            1 for library in result["libraries"]
            for item in result["items"].get(library["list_guid"], [])
            if item["unique_flag"]
        )
        if total_unique_scopes <= LAZY_ID_THRESHOLD:
            # lazy: resolve Graph ids per unique scope via path lookup —
            # total_unique requests instead of one delta page per 200 objects
            drive_maps = {lib["drive_id"]: {} for lib in result["libraries"]}
            LOGGER.info("[SCAN] lazy id resolution for %d unique scopes "
                        "(delta skipped)", total_unique_scopes)
            if progress is not None:
                progress.phase(f"惰性 id 解析：{total_unique_scopes} 个独立作用域")
        else:
            drive_maps = expansion.build_drive_maps(counting, result["libraries"],
                                                    progress=progress)
            LOGGER.info("[SCAN] delta id map for %d unique scopes "
                        "(above lazy threshold %d)", total_unique_scopes,
                        LAZY_ID_THRESHOLD)
        site_grants: dict[tuple, dict] = {}
        site_links: dict[tuple, dict] = {}
        link_rows = 0
        grant_rows = 0
        logical_permission_reads = 0
        scope_graph_updates: list[tuple[str, str | None, str | None]] = []

        def bucket_site(parsed: dict) -> None:
            """Inherited entries observed at library roots belong to the site scope."""
            if parsed.get("link"):
                key = ("link", parsed["permission_id"])
                site_links[key] = parsed
            else:
                principal = parsed.get("principal") or {}
                key = ("grant", principal.get("key") or parsed["permission_id"],
                       parsed.get("roles"))
                site_grants[key] = parsed

        for library in result["libraries"]:
            scope_id = f"list:{library['list_guid']}"
            try:
                root_permissions = expansion.expand_library_root(counting, library["drive_id"])
                logical_permission_reads += 1
            except Exception as error:
                errors.append({"stage": "phase2", "target": library["title"],
                               "error": str(error)})
                LOGGER.error("[SCAN] root permissions of '%s' failed: %s",
                             library["title"], error)
                root_permissions = []
            for parsed in root_permissions:
                if library["unique_flag"] and not parsed["inherited"]:
                    # direct grant / link on the library scope itself
                    if parsed.get("link"):
                        writer.write_link(scope_id, parsed["link"], library["drive_id"],
                                          None, parsed)
                        link_rows += 1
                    else:
                        writer.write_grant(scope_id, parsed)
                        grant_rows += 1
                else:
                    # inherited entries — or every entry of a non-unique library,
                    # which inherits from the site — belong to the site scope
                    bucket_site(parsed)

            items = result["items"].get(library["list_guid"], [])
            unique_items = [i for i in items if i["unique_flag"]]
            if progress is not None:
                progress.permissions_start(library["title"], len(unique_items))
            resolved = expansion.resolve_graph_ids(
                counting, library, unique_items,
                drive_maps.get(library["drive_id"], {}), errors,
                progress=progress, executor=executor
            )
            unique_results = expansion.expand_permissions_batch(
                counting, library, resolved, errors, progress=progress
            )
            for item, permissions, graph_id in unique_results:
                item_scope = f"item:{library['list_guid']}:{item['item_id']}"
                logical_permission_reads += 1
                scope_graph_updates.append((item_scope, library["drive_id"], graph_id))
                for parsed in permissions:
                    if parsed["inherited"]:
                        continue  # covered by the ancestor scope's own expansion
                    if parsed.get("link"):
                        writer.write_link(item_scope, parsed["link"],
                                          library["drive_id"], graph_id, parsed)
                        link_rows += 1
                    else:
                        writer.write_grant(item_scope, parsed)
                        grant_rows += 1

            # library scope graph identity: drive id + root address (no item id)
            if library["unique_flag"]:
                scope_graph_updates.append(
                    (f"list:{library['list_guid']}", library["drive_id"], None)
                )

        for parsed in site_grants.values():
            writer.write_grant(writer.site_scope, parsed)
            grant_rows += 1
        for parsed in site_links.values():
            writer.write_link(writer.site_scope, parsed["link"], None, None, parsed)
            link_rows += 1
        writer.set_scope_graph_ids(scope_graph_updates)

        # ---- stats ---------------------------------------------------------------
        objects_counts = {"site": 0, "library": 0, "folder": 0, "file": 0}
        unique_counts = {"site": 0, "library": 0, "folder": 0, "file": 0}
        objects_counts["site"] = 1
        if result["site_unique"]:
            unique_counts["site"] = 1
        for library in result["libraries"]:
            objects_counts["library"] += 1
            if library["unique_flag"]:
                unique_counts["library"] += 1
            for item in result["items"].get(library["list_guid"], []):
                objects_counts[item["object_type"]] += 1
                if item["unique_flag"]:
                    unique_counts[item["object_type"]] += 1
        total_objects = sum(objects_counts.values())
        total_unique = sum(unique_counts.values())
        stats = {
            "site_title": result["site_title"],
            "site_unique": result["site_unique"],
            "objects": {**objects_counts, "total": total_objects},
            "unique_scopes": {**unique_counts, "total": total_unique},
            "inherited_objects": total_objects - total_unique,
            "inheritance_rate": round((total_objects - total_unique) / total_objects * 100, 2)
                                if total_objects else 0.0,
            "permission_reads": logical_permission_reads,
            "permission_requests": (counting.counts.get("graph_permissions", 0)
                                    + counting.counts.get("graph_batch", 0)),
            "requests": {**dict(counting.counts), "total": counting.total},
            "stage_seconds": {
                "file_enumeration": round(counting.elapsed.get("sp_items", 0), 2),
                "permissions": round(counting.elapsed.get("graph_permissions", 0)
                                     + counting.elapsed.get("graph_batch", 0), 2),
                "id_map": round(counting.elapsed.get("graph_delta", 0)
                                + counting.elapsed.get("graph_path_lookup", 0), 2),
                "groups": round(counting.elapsed.get("sp_groups", 0)
                                + counting.elapsed.get("sp_group_users", 0), 2),
                "other": round(sum(secs for cat, secs in counting.elapsed.items()
                                   if cat not in STAGE_LABELS), 2),
            },
            "grants": {
                "role_assignment_rows": grant_rows,
                "sharing_link_rows": link_rows,
                "site_groups": len(result["groups"]),
                "group_members": sum(len(g["members"]) for g in result["groups"]),
            },
            "errors": len(errors),
            "duration_seconds": round(time.monotonic() - started, 1),
        }
        status = "partial" if errors else "success"
        completed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        writer.finalize(stats, errors, status=status, completed_at=completed_at)
        progress.done(total_objects, total_unique, counting.total)
        if status == "success":
            # prune ONLY after a complete scan: a partial scan has not seen
            # every object, so stale rows may still exist on the site —
            # deleting them here would silently wipe valid inventory
            try:
                from store.maintenance import prune_stale
                prune_result = prune_stale(conn, run_id=run_id)
                if prune_result["total"]:
                    LOGGER.info("[SCAN] pruned %d stale rows (deleted from site)",
                                prune_result["total"])
            except Exception as prune_error:
                LOGGER.warning("[SCAN] stale prune skipped: %s", prune_error)
        else:
            LOGGER.warning("[SCAN] partial scan: stale rows kept "
                           "(prune requires a complete enumeration)")
        stats["run_id"] = run_id
        stats["status"] = status
        stats["db_path"] = str(db_path)
        LOGGER.info("[SCAN] done run=%s status=%s objects=%d unique=%d requests=%d",
                    run_id, status, total_objects, total_unique, counting.total)
        return stats
    except BaseException as exc:
        if writer is not None:
            try:
                completed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
                conn.execute(
                    "UPDATE scan_runs SET status = 'failed', completed_at = ?, "
                    "errors_json = ? WHERE run_id = ? AND status = 'running'",
                    (completed_at,
                     json.dumps([{"stage": "fatal", "target": site_url, "error": str(exc)}],
                                ensure_ascii=False),
                     run_id),
                )
                conn.commit()
            except Exception:
                pass
        raise
    finally:
        executor.shutdown(wait=True)
        conn.close()
