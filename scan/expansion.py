"""Phase 2 — expand ONLY unique permission scopes (Graph permissions).

Proven endpoints (m0 T5d / m0b A8, A10):
- Graph /drives/{id}/root/delta               -> path -> graph item id map (A10)
- Graph /drives/{id}/root/permissions         -> library scope + site-inherited grants
- Graph /drives/{id}/items/{graphId}/permissions -> direct grants + sharing links

REST roleassignments is NOT used: it returns 403 with Sites.Read.All tokens
(m0b A5/A6) even for site owners. Graph permissions returns the same
information (roles, principals incl. principalId, inheritedFrom markers).
"""

from __future__ import annotations

import logging
from typing import Any

from core.http import next_link
from core.parse import entries, entity, parse_permission, server_relative_path
from urllib.parse import quote

LOGGER = logging.getLogger("s3scope.expansion")
GRAPH_BASE = "https://graph.microsoft.com/v1.0"
DELTA_PAGE_SIZE = 200


def build_drive_maps(client: Any, libraries: list[dict], progress=None) -> dict[str, dict[str, str]]:
    """Path -> Graph item id map per drive (one paged delta per library)."""
    maps: dict[str, dict[str, str]] = {}
    for lib in libraries:
        drive_id = lib["drive_id"]
        path_to_id: dict[str, str] = {}
        delta_url = (
            f"{GRAPH_BASE}/drives/{drive_id}/root/delta"
            f"?$select=id,name,webUrl&$top={DELTA_PAGE_SIZE}"
        )
        try:
            for page in client.pages(delta_url):
                if progress is not None:
                    progress.delta_page(len(entries(page)))
                for entry in entries(page):
                    if not isinstance(entry, dict):
                        continue
                    web_url = entry.get("webUrl")
                    item_id = entry.get("id")
                    if web_url and item_id:
                        path_to_id[server_relative_path(web_url)] = str(item_id)
        except Exception as error:
            LOGGER.error("[SCAN] delta for '%s' failed: %s", lib["title"], error)
        maps[drive_id] = path_to_id
        LOGGER.info("[SCAN] delta map '%s': %d entries", lib["title"], len(path_to_id))
    return maps


def _paged_permissions(client: Any, url: str) -> list[dict]:
    """Fetch all pages of a Graph /permissions endpoint."""
    if hasattr(client, "pages"):
        out: list[dict] = []
        for page in client.pages(url):
            out.extend(parse_permission(e) for e in entries(page) if isinstance(e, dict))
        return out
    body = client.get_json(url)
    return [parse_permission(e) for e in entries(body) if isinstance(e, dict)]


def expand_library_root(client: Any, drive_id: str) -> list[dict]:
    """Permissions of a drive root = library-level permission set.

    Entries WITHOUT inheritedFrom are direct grants on the library scope;
    entries WITH inheritedFrom belong to ancestor (site) scopes.
    """
    return _paged_permissions(client, f"{GRAPH_BASE}/drives/{drive_id}/root/permissions")


def expand_item(client: Any, drive_id: str, graph_item_id: str) -> list[dict]:
    """Permissions of one item (queried only for unique-permission objects)."""
    return _paged_permissions(
        client, f"{GRAPH_BASE}/drives/{drive_id}/items/{graph_item_id}/permissions"
    )


def _path_lookup(client: Any, drive_id: str, root_path: str, path: str) -> str | None:
    """Resolve a Graph item id by server-relative path (A8-proven endpoint).

    Used as a fallback when the delta map misses a unique item (delta may omit
    drafts or newly-created items; the path lookup resolves any addressable item).
    """
    root_norm = root_path.rstrip("/") if root_path else ""
    if root_norm and (path == root_norm or path.startswith(root_norm + "/")):
        rel = path[len(root_norm):].lstrip("/")
    else:
        rel = path.lstrip("/")
    if not rel:
        return None
    url = f"{GRAPH_BASE}/drives/{drive_id}/root:/{quote(rel, safe='/')}:?$select=id"
    try:
        return entity(client.get_json(url)).get("id")
    except Exception as error:
        LOGGER.warning("[SCAN] path lookup failed for %s: %s", path, error)
        return None


def resolve_graph_ids(client: Any, library: dict, unique_items: list[dict],
                      path_to_id: dict[str, str], errors: list[dict],
                      progress=None, executor=None) -> list[tuple[dict, str]]:
    """Resolve Graph ids for unique items (lazy-first, optionally parallel).

    Order of resolution: pre-built map (delta) -> path lookup endpoint
    (A8-proven). Returns [(item, graph_id)]; unresolvable items land in
    errors and are skipped.
    """
    drive_id = library["drive_id"]
    root_path = library.get("root_path") or ""

    def resolve(item: dict) -> tuple[dict, str | None]:
        graph_id = path_to_id.get(item["path"])
        if graph_id:
            return item, graph_id
        return item, _path_lookup(client, drive_id, root_path, item["path"])

    if executor is not None and len(unique_items) > 1:
        resolved = list(executor.map(resolve, unique_items))
    else:
        resolved = [resolve(item) for item in unique_items]

    results: list[tuple[dict, str]] = []
    for item, graph_id in resolved:
        if not graph_id:
            message = (f"no Graph id for unique item path={item['path']!r} "
                       f"(map size={len(path_to_id)})")
            errors.append({"stage": "phase2", "target": item["path"], "error": message})
            LOGGER.warning("[SCAN] %s", message)
            continue
        results.append((item, str(graph_id)))
    return results


def expand_permissions_batch(client: Any, library: dict,
                             resolved: list[tuple[dict, str]],
                             errors: list[dict],
                             progress=None) -> list[tuple[dict, list[dict], str]]:
    """Fetch permissions for resolved items using Graph $batch (20 per POST).

    Falls back to sequential expand_item when the client has no batch_json.
    Sub-404 responses mean the Graph id is stale -> path-lookup re-resolve
    for that item (delta maps can go stale on move/rename).
    """
    results: list[tuple[dict, list[dict], str]] = []
    drive_id = library["drive_id"]
    use_batch = getattr(client, "supports_batch", hasattr(client, "batch_json"))

    def sequential(item: dict, graph_id: str):
        try:
            return expand_item(client, drive_id, graph_id)
        except Exception as error:
            errors.append({"stage": "phase2", "target": item["path"],
                           "error": str(error)})
            LOGGER.error("[SCAN] permissions for %s failed: %s", item["path"], error)
            return None

    if use_batch:
        pending = list(resolved)
        retried_paths: set[str] = set()
        while pending:
            chunk = pending[:20]
            pending = pending[20:]
            sub_requests = [
                {"id": str(index + 1), "method": "GET",
                 "url": f"/drives/{drive_id}/items/{graph_id}/permissions"}
                for index, (_item, graph_id) in enumerate(chunk)
            ]
            responses = client.batch_json(sub_requests)
            for response in responses:
                index = int(response["id"]) - 1
                item, graph_id = chunk[index]
                status = int(response.get("status") or 0)
                body = response.get("body") or {}
                if status == 200 and isinstance(body, dict):
                    permissions = [parse_permission(e) for e in body.get("value", [])
                                   if isinstance(e, dict)]
                    more_url = next_link(body)
                    if more_url:
                        try:
                            permissions.extend(_paged_permissions(client, more_url))
                        except Exception as page_err:
                            errors.append({"stage": "phase2", "target": item["path"],
                                           "error": f"permissions nextLink failed: {page_err}"})
                    if progress is not None:
                        progress.permission_done(library["title"], item["path"])
                    results.append((item, permissions, graph_id))
                elif status == 404 and item["path"] not in retried_paths and drive_id:
                    # stale id from the delta map: re-resolve by path once per item
                    retried_paths.add(item["path"])
                    fresh = _path_lookup(client, drive_id,
                                         library.get("root_path") or "",
                                         item["path"])
                    if fresh and fresh != graph_id:
                        pending.append((item, str(fresh)))
                        continue
                    errors.append({"stage": "phase2", "target": item["path"],
                                   "error": f"Graph id stale (404) and path "
                                            f"lookup found nothing: {item['path']!r}"})
                else:
                    errors.append({"stage": "phase2", "target": item["path"],
                                   "error": f"HTTP {status} for permissions of "
                                            f"{item['path']!r}: {body}"})
        return results

    for item, graph_id in resolved:
        permissions = sequential(item, graph_id)
        if permissions is None:
            continue
        if progress is not None:
            progress.permission_done(library["title"], item["path"])
        results.append((item, permissions, graph_id))
    return results


def expand_unique_items(client: Any, library: dict, items: list[dict],
                        path_to_id: dict[str, str],
                        errors: list[dict], progress=None
                        ) -> list[tuple[dict, list[dict], str]]:
    """Fetch permissions for each unique item of one library.

    Returns [(item, parsed_permissions, graph_item_id)] plus errors for
    unresolvable ids. Delta misses fall back to the path lookup endpoint.
    """
    results: list[tuple[dict, list[dict], str]] = []
    drive_id = library["drive_id"]
    root_path = library.get("root_path") or ""
    unique_items = [item for item in items if item["unique_flag"]]
    if progress is not None:
        progress.permissions_start(library["title"], len(unique_items))
    for item in unique_items:
        graph_id = path_to_id.get(item["path"])
        if not graph_id:
            # delta missed this item; fall back to the path lookup endpoint
            graph_id = _path_lookup(client, drive_id, root_path, item["path"])
        if not graph_id:
            message = (f"no Graph id for unique item path={item['path']!r} "
                       f"(delta map size={len(path_to_id)})")
            errors.append({"stage": "phase2", "target": item["path"], "error": message})
            LOGGER.warning("[SCAN] %s", message)
            continue
        try:
            permissions = expand_item(client, drive_id, str(graph_id))
        except Exception as error:
            errors.append({"stage": "phase2", "target": item["path"], "error": str(error)})
            LOGGER.error("[SCAN] permissions for %s failed: %s", item["path"], error)
            continue
        if progress is not None:
            progress.permission_done(library["title"], item["path"])
        results.append((item, permissions, str(graph_id)))
    return results
