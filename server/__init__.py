"""FastAPI server layer (M5): JSON API over the existing backend modules.

Architectural contract:
- This package NEVER imports HTTP clients or scanner internals beyond the
  public functions the CLI already uses (run_scan, query_grants, build_plan,
  execute_plan, verify_user, snapshot APIs, store.schema).
- One SQLite connection per request, opened read-mostly; writes only via
  the remediation endpoints that already audit themselves.
- Scan jobs run in a background thread; progress is exposed through an
  injectable ProgressReporter subclass (same class the CLI uses).
"""

from server.app import create_app

__all__ = ["create_app"]
