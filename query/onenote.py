"""v21.6 — share-link resolver: paste a OneNote/SharePoint share link, get the
actual SharePoint storage address.

Pure string work — no API calls, no permissions, no baseline. Supported forms:

  1. Native SharePoint share link  (the common "share" dialog output):
       https://<host>/:o:/r/sites/<site>/<library>/<name...>?d=<guid>&...
     (also /:b:/ view-only, /:u:/, with or without the /r/ hop)
     -> site / library / object name / server-relative path are all IN the
        link; we only normalize and re-encode.

  2. Direct storage URL (already an address):
       https://<host>/sites/<site>/<library>/<name...>
     -> normalized, returned as-is.

  3. OneNote client links (sourcedoc={GUID} / onenote.com resid=) are NOT
     supported: the path is not in the URL and resolving them needs the
     Graph shares API. Rejected with a clear message telling the user to
     copy the /:o:/ link instead.

The constructed link opens the storage location (folder view) in
SharePoint; normal SharePoint permissions still apply.
"""

from __future__ import annotations

import re
import urllib.parse

_SHAREPOINT_HOST = ".sharepoint.com"


def _quote_path(path: str) -> str:
    """Re-encode a decoded server-relative path for use in a URL."""
    return urllib.parse.quote(path, safe="/")


def resolve_share_link(link: str) -> dict:
    """Parse a share link -> storage address. Raises ValueError when the
    form is unsupported (message is user-facing)."""
    link = str(link or "").strip()
    if not link:
        raise ValueError("请输入分享链接")
    if "://" not in link:
        link = "https://" + link
    parsed = urllib.parse.urlsplit(link)
    host = (parsed.hostname or "").lower()
    if not host.endswith(_SHAREPOINT_HOST):
        raise ValueError(f"不是 SharePoint 链接（域名 {host or '空'} 不在 *.sharepoint.com）")

    query = urllib.parse.parse_qs(parsed.query)
    d_guid = (query.get("d") or [None])[0]

    # ---- form 1: native share link /:x:/r/ (also /g/, /s/, /t/, /p/, /u/) ---
    marker = re.search(r"/:([a-z]):/(?:[a-z]/)?", parsed.path)
    if marker:
        tail = parsed.path[marker.end():].lstrip("/")          # sites/<site>/<lib>/<name>
        tail_decoded = urllib.parse.unquote(tail)
        segments = [s for s in tail_decoded.split("/") if s]
        if len(segments) < 3:
            raise ValueError("链接里没有足够的位置信息（至少需要 站点/文档库/对象名）——"
                             "请从 SharePoint 网页地址栏复制完整链接")
        scope, site_name = segments[0], segments[1]
        library = segments[2]
        object_name = "/".join(segments[3:]) or None
        server_relative = "/" + tail_decoded
        site_url = f"https://{host}/{scope}/{site_name}"
        # 存储位置 = 包含该对象的父文件夹（Notebook 本身在浏览器里会被
        # SharePoint 打开成 OneNote 网页版，不是"存放位置"）
        parent_segments = segments[:3] if object_name is None else segments[:-1]
        library_url = f"https://{host}/{_quote_path('/'.join(segments[:3]))}"
        storage_url = f"https://{host}/{_quote_path('/'.join(parent_segments))}"
        return {
            "form": "native_share",
            "host": host,
            "site_url": site_url,
            "site_name": site_name,
            "library": library,
            "library_url": library_url,
            "object_name": object_name,
            "server_relative_path": server_relative,
            "parent_path": "/" + "/".join(parent_segments),
            "storage_url": storage_url,
            "item_guid": d_guid,
            "notes": "存储链接指向包含该对象的父文件夹（SharePoint 文件夹视图）；"
                     "Notebook 本身的链接会被 SharePoint 打开成 OneNote 网页版。"
                     "正常权限校验仍然生效",
        }

    # ---- form 3: already a direct storage URL ----------------------------
    direct = re.match(r"^/(?:sites|teams|personal)/[^/]+/", parsed.path)
    if direct and "/_layouts/" not in parsed.path:
        tail_decoded = urllib.parse.unquote(parsed.path)
        segments = [s for s in tail_decoded.split("/") if s]
        server_relative = "/" + "/".join(segments)
        object_name = "/".join(segments[3:]) or None
        parent_segments = segments[:3] if object_name is None else segments[:-1]
        return {
            "form": "direct_url",
            "host": host,
            "site_url": f"https://{host}/{segments[0]}/{segments[1]}",
            "site_name": segments[1],
            "library": segments[2] if len(segments) > 2 else None,
            "library_url": f"https://{host}/{_quote_path('/'.join(segments[:3]))}" if len(segments) > 2 else None,
            "object_name": object_name,
            "server_relative_path": server_relative,
            "parent_path": "/" + "/".join(parent_segments),
            "storage_url": f"https://{host}/{_quote_path('/'.join(parent_segments))}",
            "item_guid": d_guid,
            "notes": "输入的已经是存储地址，已做规范化处理；存储链接指向其父文件夹",
        }

    # ---- form 2: OneNote client link — not resolvable without API --------
    if "sourcedoc=" in parsed.query or "resid=" in parsed.query:
        raise ValueError(
            "这是 OneNote 客户端链接（sourcedoc/resid 形态），路径不在 URL 里，"
            "无法直接提取。请改用以下任一方式获取 /:o:/ 形态链接：\n"
            "1. 在 SharePoint 网页里打开该笔记本，从浏览器地址栏复制；\n"
            "2. 右键笔记本 →『复制链接』时选择『具有编辑权限的链接』后复制网页链接。")
    if "_layouts/15/Doc.aspx" in parsed.path:
        raise ValueError("这是 Office 文档打开链接——请改从 SharePoint 文档库"
                         "地址栏或『复制链接』获取分享链接。")

    raise ValueError("无法识别的链接形态。支持：/:o:/ 等原生分享链接、"
                     "或直接粘贴 SharePoint 存储地址。")
