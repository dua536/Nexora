"""Application context: wires the database, services and the Qt signal bus together."""

from __future__ import annotations

import logging
import logging.handlers
import os

from PySide6.QtCore import QObject, Signal

from .ai.groq_client import GroqClient
from .ai.key_store import get_api_key
from .config import DEFAULT_GROQ_MODEL, AppPaths
from .core.automation_engine import AutomationEngine
from .core.task_manager import TaskManager
from .database.connection import Database
from .database.repositories import Repositories
from .services.backup_service import BackupService
from .services.monitor_service import FolderMonitorService, MonitorEvent
from .services.scheduler_service import SchedulerService


class AppBus(QObject):
    """Signals emitted (possibly from worker threads) and consumed by UI widgets."""

    data_changed = Signal(str)          # "rules" | "activity" | "schedules" | "backups" | "settings" | ...
    monitor_event = Signal(object)      # MonitorEvent
    notify = Signal(str, str, str)      # title, message, kind (success|error|info)
    theme_changed = Signal()


def setup_logging(paths: AppPaths) -> None:
    root = logging.getLogger()
    if any(isinstance(h, logging.handlers.RotatingFileHandler) for h in root.handlers):
        return
    handler = logging.handlers.RotatingFileHandler(paths.log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.INFO)


class AppContext:
    def __init__(self, paths: AppPaths, db: Database | None = None, monitor_stable_seconds: float | None = None):
        self.paths = paths
        self.db = db or Database(paths.db_file)
        self.db.initialize()
        self.repos = Repositories(self.db)
        self.bus = AppBus()
        self.db.subscribe(self.bus.data_changed.emit)
        self.engine = AutomationEngine(self.repos)
        self.tasks = TaskManager(max_workers=2)
        self.backups = BackupService(self.repos)
        self.monitor = FolderMonitorService(self.repos, self.engine, on_event=self._on_monitor_event,
                                            stable_seconds=monitor_stable_seconds)
        self.scheduler = SchedulerService(self.repos, self.engine, on_event=self._on_schedule_event)
        self.startup_notes: list[str] = []

    # -- events from background threads --------------------------------------
    def _on_monitor_event(self, event: MonitorEvent) -> None:
        self.bus.monitor_event.emit(event)
        if event.kind in ("processed", "error"):
            self.bus.notify.emit("Folder Monitor", event.message, "success" if event.kind == "processed" else "error")

    def _on_schedule_event(self, status: str, message: str) -> None:
        self.bus.notify.emit("Scheduled task", message, "error" if status == "error" else "success")

    # -- lifecycle -------------------------------------------------------------
    def start(self) -> None:
        try:
            self.scheduler.start()
        except Exception as exc:
            logging.getLogger(__name__).exception("Scheduler failed to start")
            self.startup_notes.append(f"The scheduler could not start: {exc}")
        if self.repos.settings.get_bool("monitor_autostart"):
            self.startup_notes.extend(self.monitor.start())

    def shutdown(self) -> None:
        self.monitor.stop()
        self.scheduler.shutdown()
        self.tasks.shutdown()
        self.db.dispose()

    # -- AI ------------------------------------------------------------------------
    def groq_model(self) -> str:
        return self.repos.settings.get("groq_model").strip() or os.environ.get("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL

    def groq_client(self) -> GroqClient:
        try:
            timeout = max(5.0, float(self.repos.settings.get("groq_timeout")))
        except ValueError:
            timeout = 30.0
        return GroqClient(get_api_key, model=self.groq_model(), timeout=timeout)
