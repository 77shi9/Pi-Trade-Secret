"""Background scan job registry with thread-safe progress capture."""

from __future__ import annotations

import threading
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any

from scan.progress import ProgressReporter


class ScanJob:
    """Thread-safe state for one background scan."""

    def __init__(self, run_id: str, site_url: str) -> None:
        self.run_id = run_id
        self.site_url = site_url
        self.status = "running"
        self.started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.finished_at: str | None = None
        self.stats: dict | None = None
        self.error: str | None = None
        self.progress: dict[str, Any] = {
            "phase": "starting",
            "items": 0,
            "permissions_done": 0,
            "permissions_total": 0,
            "elapsed": "0s",
        }
        self.lines: deque[str] = deque(maxlen=80)
        self._lock = threading.Lock()

    def snapshot_state(self) -> dict:
        with self._lock:
            return {
                "run_id": self.run_id,
                "site_url": self.site_url,
                "status": self.status,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
                "stats": self.stats,
                "error": self.error,
                "progress": dict(self.progress),
                "lines": list(self.lines),
            }

    def update_progress(self, **fields) -> None:
        with self._lock:
            self.progress.update(fields)

    def push_line(self, elapsed: str, message: str) -> None:
        with self._lock:
            self.lines.append(f"[{elapsed}] {message}")
            self.progress["elapsed"] = elapsed

    def set_phase(self, phase: str) -> None:
        with self._lock:
            self.progress["phase"] = phase

    def set_error(self, error: str) -> None:
        with self._lock:
            self.error = error
            self.status = "failed"
            self.finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def finish(self, status: str, stats: dict | None) -> None:
        with self._lock:
            self.status = status
            self.stats = stats
            self.finished_at = datetime.now(timezone.utc).isoformat(timespec="seconds")


class ServerProgressReporter(ProgressReporter):
    """ProgressReporter that mirrors every event into a ScanJob.

    Reuses the base class throttling/counters; adds thread-safe job updates.
    Safe to call from multiple threads (progress workers).
    """

    def __init__(self, job: ScanJob, **kwargs) -> None:
        super().__init__(**kwargs)
        self._job = job

    def _log(self, message: str) -> None:
        super()._log(message)
        self._job.push_line(self.elapsed(), message)

    def phase(self, message: str) -> None:
        self._job.set_phase(message)
        super().phase(message)

    def item_page(self, library_title: str, page_items: int,
                  library_items_so_far: int) -> None:
        super().item_page(library_title, page_items, library_items_so_far)
        self._job.update_progress(phase="enumerating",
                                  items=self.items,
                                  current_library=library_title)

    def permissions_start(self, library_title: str, total_unique: int) -> None:
        super().permissions_start(library_title, total_unique)
        self._job.update_progress(phase="reading_permissions",
                                  current_library=library_title)

    def permission_done(self, library_title: str, path: str) -> None:
        super().permission_done(library_title, path)
        self._job.update_progress(permissions_done=self.unique_done,
                                  permissions_total=self.unique_total,
                                  current_path=path)

    def done(self, total_objects: int, total_unique: int,
             request_total: int) -> None:
        super().done(total_objects, total_unique, request_total)
        self._job.update_progress(phase="persisting")


class ScanRegistry:
    """In-memory registry of scan jobs (single-process server)."""

    def __init__(self, max_jobs: int = 20) -> None:
        self._jobs: dict[str, ScanJob] = {}
        self._max_jobs = max(1, int(max_jobs))
        self._lock = threading.Lock()
        self._current: ScanJob | None = None

    def start(self, site_url: str) -> ScanJob:
        with self._lock:
            if self._current is not None and self._current.status == "running":
                raise RuntimeError("已有扫描在运行中（先等待完成）")
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
            run_id = f"{stamp}_{uuid.uuid4().hex[:6]}_api"
            job = ScanJob(run_id, site_url)
            self._jobs[run_id] = job
            self._current = job
            self._prune_locked()
            return job

    def _prune_locked(self) -> None:
        """Keep at most _max_jobs entries in memory, never evicting the active job."""
        if len(self._jobs) <= self._max_jobs:
            return
        active_id = self._current.run_id if self._current is not None else None
        evictable = [
            rid for rid in self._jobs
            if rid != active_id and self._jobs[rid].status != "running"
        ]
        overflow = len(self._jobs) - self._max_jobs
        for rid in evictable[:overflow]:
            self._jobs.pop(rid, None)

    def get(self, run_id: str) -> ScanJob | None:
        with self._lock:
            return self._jobs.get(run_id)

    def current(self) -> ScanJob | None:
        with self._lock:
            return self._current

    def list_jobs(self) -> list[dict]:
        with self._lock:
            jobs = list(self._jobs.values())
        items = []
        for j in jobs:
            snap = j.snapshot_state()
            items.append({
                "run_id": snap["run_id"], "site_url": snap["site_url"],
                "status": snap["status"], "started_at": snap["started_at"],
                "finished_at": snap["finished_at"],
            })
        return sorted(items, key=lambda x: x["started_at"], reverse=True)
