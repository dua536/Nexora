"""Qt bridge for background jobs so the GUI never blocks.

``QtJob`` runs a function in the shared :class:`TaskManager` and re-emits progress/finish
signals; receivers must be bound methods of QObjects so Qt delivers them in the GUI thread.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal

from ..core.task_manager import CancelToken, TaskHandle, TaskManager


class QtJob(QObject):
    progress = Signal(int, int, str)
    finished = Signal(object)   # result
    failed = Signal(str)
    cancelled = Signal(object)  # partial result (may be None)

    def __init__(self, tasks: TaskManager, name: str, fn: Callable[[CancelToken, Callable[[int, int, str], None]], Any]):
        super().__init__()
        self._tasks, self._name, self._fn = tasks, name, fn
        self.handle: TaskHandle | None = None

    def start(self) -> QtJob:
        self.handle = self._tasks.submit(self._name, self._fn, progress=self.progress.emit, on_done=self._done)
        return self

    def cancel(self) -> None:
        if self.handle:
            self.handle.cancel()

    def _done(self, handle: TaskHandle, result: Any, error: BaseException | None) -> None:
        if error is not None:
            self.failed.emit(str(error) or error.__class__.__name__)
        elif handle.state == "cancelled":
            self.cancelled.emit(result)
        else:
            self.finished.emit(result)


def organize_job(ctx, moves) -> QtJob:
    from ..services.organizer_service import execute_moves
    return QtJob(ctx.tasks, "organize", lambda token, progress: execute_moves(moves, ctx.repos.journal, token, progress))


def rename_job(ctx, plans) -> QtJob:
    from ..services.rename_service import apply_renames
    return QtJob(ctx.tasks, "rename", lambda token, progress: apply_renames(plans, ctx.repos.journal, token, progress))


def rule_job(ctx, rule, folder: str) -> QtJob:
    return QtJob(ctx.tasks, f"rule:{rule.name}", lambda token, progress: ctx.engine.run_on_folder(rule, folder, "manual", token, progress))
