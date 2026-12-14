"""Small cancellable background job queue (Qt-free so it can be tested headless)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

log = logging.getLogger(__name__)


class CancelToken:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()


class TaskHandle:
    def __init__(self, name: str, token: CancelToken):
        self.name = name
        self.token = token
        self.future: Future | None = None
        self.state = "queued"  # queued | running | done | failed | cancelled

    def cancel(self) -> None:
        """Cancel a queued task outright or ask a running one to stop."""
        self.token.cancel()
        if self.future is not None and self.future.cancel():
            self.state = "cancelled"


class TaskManager:
    """Runs jobs in a small thread pool. Jobs receive ``(token, progress)`` arguments."""

    def __init__(self, max_workers: int = 2):
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="autopilot-job")
        self._handles: list[TaskHandle] = []
        self._lock = threading.Lock()

    def submit(
        self, name: str, fn: Callable[..., Any],
        progress: Callable[[int, int, str], None] | None = None,
        on_done: Callable[[TaskHandle, Any, BaseException | None], None] | None = None,
    ) -> TaskHandle:
        handle = TaskHandle(name, CancelToken())

        def runner() -> Any:
            if handle.token.cancelled:
                handle.state = "cancelled"
                return None
            handle.state = "running"
            result, error = None, None
            try:
                result = fn(handle.token, progress or (lambda *_: None))
                handle.state = "cancelled" if handle.token.cancelled else "done"
            except BaseException as exc:  # noqa: BLE001 - reported to the caller
                log.exception("Task %s failed", name)
                handle.state = "failed"
                error = exc
            finally:
                with self._lock:
                    if handle in self._handles:
                        self._handles.remove(handle)
            if on_done:
                on_done(handle, result, error)
            if error is not None:
                raise error
            return result

        with self._lock:
            self._handles.append(handle)
        handle.future = self._pool.submit(runner)
        return handle

    def pending(self) -> list[TaskHandle]:
        with self._lock:
            return list(self._handles)

    def cancel_all(self) -> None:
        for h in self.pending():
            h.cancel()

    def shutdown(self, wait: bool = False) -> None:
        self.cancel_all()
        self._pool.shutdown(wait=wait, cancel_futures=True)
