"""Unified path resolution for source, Embeddable Python, and frozen builds.

Separates read-only bundled resources (such as ``web/dist``) from writable
runtime data (``data/``, ``.cache/``, ``output/logs/``) so the application works
consistently across:
  - Normal source checkout (``python -m server`` / ``python cli.py``)
  - Portable Embeddable Python directory
  - Frozen single-directory builds (PyInstaller ``--onedir``)

Environment overrides:
  - ``S3SCOPE_HOME``: overrides the writable data root directory
  - ``S3SCOPE_DB_PATH``: overrides the default SQLite database file path
  - ``S3SCOPE_CACHE_PATH``: overrides the default MSAL token cache path
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    """Return True when running inside a frozen executable (e.g. PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """Directory holding read-only bundled assets (e.g. ``web/dist``)."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def data_root() -> Path:
    """Directory holding writable runtime files (DB, cache, logs, backups)."""
    env_home = os.environ.get("S3SCOPE_HOME", "").strip()
    if env_home:
        return Path(env_home).expanduser().resolve()
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def default_db_path() -> Path:
    """Default path to the SQLite governance database."""
    env_db = os.environ.get("S3SCOPE_DB_PATH", "").strip()
    if env_db:
        return Path(env_db).expanduser().resolve()
    return data_root() / "data" / "governance.sqlite3"


def default_cache_path() -> Path:
    """Default path to the MSAL token cache file."""
    env_cache = os.environ.get("S3SCOPE_CACHE_PATH", "").strip()
    if env_cache:
        return Path(env_cache).expanduser().resolve()
    return data_root() / ".cache" / "msal_cache.bin"


def web_dist_dir() -> Path:
    """Directory containing the built Vue SPA (``index.html`` + assets)."""
    return resource_root() / "web" / "dist"


def logs_dir() -> Path:
    """Directory for rotating server log files."""
    return data_root() / "output" / "logs"
