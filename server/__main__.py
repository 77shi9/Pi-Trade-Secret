"""Launch the s3scope web server:  python -m server [--db PATH] [--site URL]"""

from __future__ import annotations

import argparse
import copy
import logging
import os
import socket
import sys
import threading
import time
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

import uvicorn
from uvicorn.config import LOGGING_CONFIG as UVICORN_LOGGING_CONFIG

from core.paths import default_db_path, logs_dir
from server.app import create_app

LOGGER = logging.getLogger("s3scope.server")
MAX_LOG_BYTES = 5 * 1024 * 1024  # 5 MB per file
LOG_BACKUP_COUNT = 5


def is_port_available(host: str, port: int) -> bool:
    """Return True if TCP (host, port) can be bound right now.

    Intentionally does NOT set SO_REUSEADDR because on Windows SO_REUSEADDR
    permits multiple sockets to bind the same port simultaneously.
    """
    bind_host = host or "127.0.0.1"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((bind_host, port))
            return True
        except OSError:
            return False


def pick_available_port(host: str, preferred_port: int, max_tries: int = 11) -> int:
    """Return ``preferred_port`` if free, otherwise probe subsequent ports."""
    for offset in range(max(1, max_tries)):
        candidate = preferred_port + offset
        if candidate > 65535:
            break
        if is_port_available(host, candidate):
            return candidate
    end_port = min(65535, preferred_port + max(1, max_tries) - 1)
    raise RuntimeError(
        f"端口 {preferred_port}–{end_port} 均已被占用，请关闭已运行的 s3scope 窗口或通过 --port 指定其他端口。"
    )


def setup_logging(log_dir: Path | None = None) -> Path:
    """Configure rotating UTF-8 file logging for ``s3scope`` and return log file path."""
    target_dir = Path(log_dir) if log_dir is not None else logs_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    log_file = target_dir / "server.log"

    root_pkg = logging.getLogger("s3scope")
    root_pkg.setLevel(logging.INFO)

    resolved_target = str(log_file.resolve())
    has_file_handler = any(
        isinstance(h, RotatingFileHandler)
        and getattr(h, "baseFilename", None) == resolved_target
        for h in root_pkg.handlers
    )
    if not has_file_handler:
        fh = RotatingFileHandler(
            log_file,
            maxBytes=MAX_LOG_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        fh.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        root_pkg.addHandler(fh)
    return log_file


def build_uvicorn_log_config(log_file: Path) -> dict:
    """Clone uvicorn's logging config and mirror all server logs into ``log_file``."""
    cfg = copy.deepcopy(UVICORN_LOGGING_CONFIG)
    cfg["formatters"]["file"] = {
        "format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        "datefmt": "%Y-%m-%d %H:%M:%S",
    }
    cfg["handlers"]["file"] = {
        "class": "logging.handlers.RotatingFileHandler",
        "formatter": "file",
        "filename": str(log_file),
        "maxBytes": MAX_LOG_BYTES,
        "backupCount": LOG_BACKUP_COUNT,
        "encoding": "utf-8",
    }
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        if name in cfg["loggers"]:
            handlers = list(cfg["loggers"][name].get("handlers", []))
            if "file" not in handlers:
                handlers.append("file")
            cfg["loggers"][name]["handlers"] = handlers
    cfg["loggers"]["s3scope"] = {
        "handlers": ["default", "file"],
        "level": "INFO",
        "propagate": False,
    }
    return cfg


def _open_browser_when_ready(host: str, port: int, timeout_s: float = 15.0) -> None:
    """Wait until the local server accepts TCP connections, then open the web UI."""
    browser_host = "127.0.0.1" if host in ("0.0.0.0", "", "::") else host
    url = f"http://{browser_host}:{port}/"
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((browser_host, port), timeout=0.5):
                webbrowser.open(url)
                return
        except OSError:
            time.sleep(0.25)


def main() -> None:
    parser = argparse.ArgumentParser(description="s3scope SharePoint 权限治理服务")
    parser.add_argument("--db", default=str(default_db_path()), help="SQLite 数据库路径")
    parser.add_argument("--site", default=None, help="默认站点 URL（可选）")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址（默认 127.0.0.1）")
    parser.add_argument("--port", type=int, default=8000, help="首选端口（被占用时自动顺延）")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        default=bool(os.environ.get("S3SCOPE_NO_BROWSER", "").strip()),
        help="启动后不自动打开浏览器",
    )
    args = parser.parse_args()

    log_file = setup_logging()

    try:
        port = pick_available_port(args.host, args.port)
    except RuntimeError as exc:
        LOGGER.error("%s", exc)
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)

    if port != args.port:
        msg = f"端口 {args.port} 已被占用，已自动切换至端口 {port}"
        LOGGER.warning("%s", msg)
        print(f"[INFO] {msg}")

    app = create_app(args.db, args.site)
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "", "::") else args.host
    print(f"s3scope Web UI : http://{display_host}:{port}/")
    print(f"s3scope API Doc: http://{display_host}:{port}/docs")
    print(f"Database       : {args.db}")
    print(f"Server Log     : {log_file}")

    if not args.no_browser:
        threading.Thread(
            target=_open_browser_when_ready,
            args=(args.host, port),
            daemon=True,
        ).start()

    uvicorn.run(
        app,
        host=args.host,
        port=port,
        log_level="info",
        log_config=build_uvicorn_log_config(log_file),
    )


if __name__ == "__main__":
    main()
