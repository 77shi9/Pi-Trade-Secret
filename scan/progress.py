"""Lightweight scan progress reporting.

Design goals (user requirement): show scanned-item counts, permission
progress, and elapsed time while scanning — without extra API requests or
measurable overhead. Progress lines are emitted at page/item boundaries
(naturally throttled: one line per ~1000 enumerated items, one per unique
permission read), never per file.
"""

from __future__ import annotations

import logging
import threading
import time


class ProgressReporter:
    """Collects counters and emits throttled progress log lines."""

    def __init__(self, logger: logging.Logger | None = None,
                 *, delta_log_interval_seconds: float = 10.0) -> None:
        self.logger = logger or logging.getLogger("s3scope.progress")
        self._lock = threading.Lock()
        self.started = time.perf_counter()
        self.items = 0
        self.unique_total = 0
        self.unique_done = 0
        self.delta_pages = 0
        self.delta_last_log = time.perf_counter()
        self.delta_log_interval = delta_log_interval_seconds

    # -- helpers --------------------------------------------------------------

    def elapsed(self) -> str:
        seconds = time.perf_counter() - self.started
        minutes, secs = divmod(int(seconds), 60)
        return f"{minutes}m{secs:02d}s" if minutes else f"{secs}s"

    def _log(self, message: str) -> None:
        self.logger.info("[进度 %s] %s", self.elapsed(), message)

    # -- phase checkpoints ------------------------------------------------------

    def phase(self, message: str) -> None:
        self._log(message)

    def libraries_found(self, count: int) -> None:
        self._log(f"发现文档库 {count} 个，开始枚举文件")

    def item_page(self, library_title: str, page_items: int,
                  library_items_so_far: int) -> None:
        """One enumeration page (= up to 1000 items) — one log line."""
        self.items += page_items
        self._log(f"[{library_title}] 已枚举 {library_items_so_far} 项 "
                  f"(本页 +{page_items}，全站累计 {self.items})")

    def items_done(self, library_title: str, total: int,
                   unique_count: int) -> None:
        self._log(f"[{library_title}] 枚举完成 {total} 项，"
                  f"其中独立权限对象 {unique_count} 个")

    def delta_page(self, entries_in_page: int) -> None:
        """Throttled: delta can span hundreds of pages at scale."""
        self.delta_pages += 1
        now = time.perf_counter()
        if now - self.delta_last_log >= self.delta_log_interval:
            self.delta_last_log = now
            self._log(f"id 映射: 已处理 {self.delta_pages} 页")

    def permissions_start(self, library_title: str, total_unique: int) -> None:
        self.unique_total += total_unique
        if total_unique:
            self._log(f"[{library_title}] 开始读取 {total_unique} 个"
                      f"独立作用域的权限")

    def permission_done(self, library_title: str, path: str) -> None:
        with self._lock:
            self.unique_done += 1
            done, total = self.unique_done, self.unique_total
        self._log(f"[{library_title}] 权限读取 {done}/{total}: {path}")

    def done(self, total_objects: int, total_unique: int,
             request_total: int) -> None:
        self._log(f"扫描完成: {total_objects} 对象 / {total_unique} 独立作用域 / "
                  f"{request_total} 次请求 / 总用时 {self.elapsed()}")
