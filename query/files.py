"""File-oriented queries (reverse lookup) and site enumeration.

Public interfaces consumed by server/ and cli:
- list_sites(conn)
- search_files(conn, keyword, site_id=None, limit=50)
- file_access(conn, object_key, site_id=None)

Semantics (user-confirmed design):
- unique-permission file -> list its exception grants + links
- inherited file         -> "no exception permissions"; report the nearest
   unique ancestor scope and that scope's grants (derived by walking
   parent_path in the objects table — no schema change needed).
"""

from __future__ import annotations

import json
import sqlite3

from store.schema import get_latest_full_runs, site_scope_id

_HOP_LIMIT = 60


def list_sites(conn: sqlite3.Connection) -> list[dict]:
    """Distinct sites that have been scanned (site_id + url + display title)."""
    seen: dict[str, str] = {}
    for row in conn.execute(
        "SELECT site_id, site_url FROM scan_runs ORDER BY started_at, rowid"
    ).fetchall():
        seen[row["site_id"]] = row["site_url"] or seen.get(row["site_id"], "")
    sites = []
    for site_id, url in seen.items():
        title = url.rstrip("/").split("/")[-1] if url else site_id
        sites.append({"site_id": site_id, "site_url": url, "title": title})
    return sites


def search_files(conn: sqlite3.Connection, keyword: str, *,
                 site_id: str | None = None, limit: int = 50) -> list[dict]:
    """Smart file search.

    Multi-token AND matching (space-separated tokens must all appear in
    path or name), ranked: name-contains before path-only, exact-name
    matches first, unique-permission objects boosted.
    """
    tokens = [tk for tk in keyword.strip().split() if tk]
    if not tokens:
        return []
    clauses = ["(path LIKE ? ESCAPE '\\' OR name LIKE ? ESCAPE '\\')" for _ in tokens]
    params: list = []
    for tk in tokens:
        esc = tk.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        params += [f"%{esc}%", f"%{esc}%"]
    runs = get_latest_full_runs(conn, site_id)
    if runs:
        run_ph = ",".join("?" for _ in runs)
        clauses.append(f"last_seen_run_id IN ({run_ph})")
        params.extend(runs)
    if site_id:
        clauses.append("site_id = ?")
        params.append(site_id)
    candidate_limit = max(int(limit) * 20, 1000)
    params.append(candidate_limit)
    sql = ("SELECT object_key, site_id, object_type, path, name, unique_flag "
           f"FROM objects WHERE {' AND '.join(clauses)} "
           "ORDER BY unique_flag DESC, path LIMIT ?")
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    def score(r: dict) -> tuple:
        name = (r["name"] or "").lower()
        path = (r["path"] or "").lower()
        if name.lower() == keyword.strip().lower():
            rank = 0                      # exact filename
        elif all(tk.lower() in name for tk in tokens):
            rank = 1                      # all tokens in the name
        else:
            rank = 2                      # tokens somewhere in the path
        return (rank, 0 if r["unique_flag"] else 1, path)

    rows.sort(key=score)
    return rows[:limit]


def list_folders(conn: sqlite3.Connection, *, keyword: str = "",
                 site_id: str | None = None, limit: int = 20) -> list[dict]:
    """Folder/library path suggestions for the zone picker (UI autocomplete).

    Searches current-state container objects (site/library/folder) by path
    or name; returns server-relative paths ready to paste into a zone.
    """
    tokens = [tk for tk in keyword.strip().split() if tk]
    runs = get_latest_full_runs(conn, site_id)
    if not runs:
        return []
    run_ph = ",".join("?" for _ in runs)
    where = ["object_type IN ('site', 'library', 'folder')",
             f"last_seen_run_id IN ({run_ph})"]
    params: list = list(runs)
    for tk in tokens:
        esc = tk.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("(path LIKE ? ESCAPE '\\' OR name LIKE ? ESCAPE '\\')")
        params += [f"%{esc}%", f"%{esc}%"]
    if site_id:
        where.append("site_id = ?")
        params.append(site_id)
    params.append(limit)
    return [dict(r) for r in conn.execute(
        "SELECT object_key, object_type, path, name FROM objects "
        f"WHERE {' AND '.join(where)} ORDER BY path LIMIT ?", params)]


def _nearest_unique_scope(conn: sqlite3.Connection, site_id: str,
                          parent_path: str | None,
                          runs: list[str] | None = None) -> tuple[str | None, str | None]:
    """Walk up parent_path until a unique-permission object is found.

    Returns (scope_object_key, scope_path) or (None, None) when the chain
    tops out without hitting one (falls back to the web scope upstream).
    """
    current = parent_path
    run_clause = (f" AND last_seen_run_id IN ({','.join('?' for _ in runs)})"
                  if runs else "")
    run_params = list(runs) if runs else []
    for _ in range(_HOP_LIMIT):
        if not current:
            return None, None
        row = conn.execute(
            "SELECT object_key, unique_flag, parent_path, object_type, path "
            f"FROM objects WHERE site_id = ? AND path = ?{run_clause}",
            [site_id, current, *run_params],
        ).fetchone()
        if row is None:
            return None, None
        if row["unique_flag"]:
            return row["object_key"], row["path"]
        current = row["parent_path"]
    return None, None


def file_access(conn: sqlite3.Connection, object_key: str) -> dict:
    """Who/what can access this file (reverse query, governance semantics).

    - unique object      -> mode 'unique': its own grants + links
    - inherited object   -> mode 'inherited': 'no exception permissions';
       reports the nearest unique ancestor scope and that scope's grants.
    """
    obj = conn.execute(
        "SELECT object_key, site_id, object_type, path, name, parent_path, "
        "unique_flag, scope_id FROM objects WHERE object_key = ?",
        (object_key,),
    ).fetchone()
    if obj is None:
        raise ValueError(f"对象不存在: {object_key}")

    runs = get_latest_full_runs(conn, obj["site_id"])   # per-site current state
    if not runs:
        raise ValueError(f"站点 {obj['site_id']} 尚无成功扫描")
    run_placeholders = ",".join("?" for _ in runs)
    run_params: list = list(runs)

    if obj["unique_flag"]:
        scope_key = obj["object_key"]
        mode = "unique"
        inherited_note = None
    else:
        scope_key, scope_path = _nearest_unique_scope(
            conn, obj["site_id"], obj["parent_path"], runs=runs)
        mode = "inherited"
        inherited_note = scope_path
        if scope_key is None:
            scope_key = site_scope_id(obj["site_id"])   # inherits from the site root

    grants = [
        dict(r) for r in conn.execute(
            "SELECT ra.principal_key, ra.roles, p.principal_type, "
            "p.email, p.display_name "
            "FROM role_assignments ra "
            "LEFT JOIN principals p ON p.principal_key = ra.principal_key "
            "WHERE ra.scope_id = ? AND ra.last_seen_run_id IN ("
            + run_placeholders + ") "
            "ORDER BY p.email, ra.principal_key",
            [scope_key] + run_params,
        ).fetchall()
    ]
    links = [
        {"link_type": r["link_type"], "link_scope": r["link_scope"],
         "web_url": r["web_url"], "recipient_count": r["recipient_count"],
         "recipients": json.loads(r["recipients_json"] or "[]")}
        for r in conn.execute(
            "SELECT link_type, link_scope, web_url, recipients_json, recipient_count "
            "FROM sharing_links WHERE scope_id = ? AND last_seen_run_id IN ("
            + run_placeholders + ")",
            (scope_key,) + tuple(run_params),
        ).fetchall()
    ]

    return {
        "file": {"object_key": obj["object_key"], "path": obj["path"],
                 "name": obj["name"], "object_type": obj["object_type"],
                 "site_id": obj["site_id"]},
        "mode": mode,
        "scope": {"scope_id": scope_key,
                  "scope_path": (obj["path"] if mode == "unique"
                                 else inherited_note or "站点"),
                  "scope_type": obj["object_type"] if mode == "unique" else None},
        "inherited_note": ("无例外权限，继承自上级作用域" if mode == "inherited"
                           else "该对象拥有独立（例外）权限"),
        "grants": grants,
        "links": links,
        "summary": {"grant_principals": len(grants), "links": len(links)},
    }

