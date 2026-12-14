"""Folder Monitor built on Watchdog.

* new files (created or moved-in) are detected;
* half-written files are ignored until their size has been stable;
* every file is processed at most once per (path, size, mtime);
* matching *enabled, saved* rules decide what happens - nothing else.
"""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from ..core.automation_engine import AutomationEngine
from ..database.models import MonitorConfig
from ..database.repositories import Repositories
from .file_service import PathSafetyError, is_hidden, is_temp_file, validate_directory, wait_until_stable

log = logging.getLogger(__name__)


@dataclass
class MonitorEvent:
    kind: str  # started | stopped | detected | processed | skipped | incomplete | error
    message: str
    path: str = ""
    time: datetime = field(default_factory=lambda: datetime.now().replace(microsecond=0))


class _Handler(FileSystemEventHandler):
    def __init__(self, service: FolderMonitorService, config: MonitorConfig):
        self.service, self.config = service, config

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.service.submit(str(event.src_path), self.config)

    def on_moved(self, event: FileSystemEvent) -> None:  # browsers rename "x.crdownload" -> "x.pdf"
        if not event.is_directory:
            self.service.submit(str(event.dest_path), self.config)


class FolderMonitorService:
    def __init__(
        self, repos: Repositories, engine: AutomationEngine,
        on_event: Callable[[MonitorEvent], None] | None = None,
        stable_seconds: float | None = None, max_workers: int = 2,
    ):
        self.repos, self.engine, self.on_event = repos, engine, on_event
        self._stable_override = stable_seconds
        self._observer: Observer | None = None
        self._pool: ThreadPoolExecutor | None = None
        self._max_workers = max_workers
        self._lock = threading.Lock()
        self._inflight: set[str] = set()
        self._seen: OrderedDict[str, tuple[int, int]] = OrderedDict()
        self._watched: list[str] = []
        self.events_processed = 0

    # -- state -----------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return self._observer is not None and self._observer.is_alive()

    @property
    def watched(self) -> list[str]:
        return list(self._watched)

    def stable_seconds(self) -> float:
        if self._stable_override is not None:
            return self._stable_override
        try:
            return max(0.2, float(self.repos.settings.get("stable_seconds")))
        except ValueError:
            return 2.0

    def _emit(self, kind: str, message: str, path: str = "") -> None:
        if self.on_event:
            try:
                self.on_event(MonitorEvent(kind, message, path))
            except Exception:
                log.exception("Monitor event callback failed")

    # -- lifecycle -------------------------------------------------------
    def start(self) -> list[str]:
        """Start watching every enabled folder. Returns a list of problems (never raises for bad folders)."""
        if self.is_running:
            return []
        problems: list[str] = []
        self._observer = Observer()
        self._pool = ThreadPoolExecutor(max_workers=self._max_workers, thread_name_prefix="autopilot-monitor")
        self._watched = []
        for cfg in self.repos.monitors.list(enabled_only=True):
            try:
                folder = validate_directory(cfg.path)
                self._observer.schedule(_Handler(self, cfg), str(folder), recursive=cfg.recursive)
                self._watched.append(str(folder))
            except (PathSafetyError, OSError) as exc:
                msg = f"Cannot watch {cfg.path}: {exc}"
                problems.append(msg)
                self._emit("error", msg, cfg.path)
        if not self._watched:
            self._observer = None
            self._pool.shutdown(wait=False)
            self._pool = None
            problems.append("There are no valid enabled folders to monitor.")
            return problems
        self._observer.start()
        self._emit("started", f"Monitoring {len(self._watched)} folder(s)")
        self.repos.activity.add("Folder Monitor", "info", f"Monitoring started ({len(self._watched)} folder(s))", source="monitor")
        return problems

    def stop(self) -> None:
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=5)
            except RuntimeError:
                pass
            self._observer = None
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None
        if self._watched:
            self.repos.activity.add("Folder Monitor", "info", "Monitoring stopped", source="monitor")
            self._emit("stopped", "Monitoring stopped")
        self._watched = []

    def restart(self) -> list[str]:
        self.stop()
        return self.start()

    # -- event processing -------------------------------------------------
    def submit(self, path: str, config: MonitorConfig) -> None:
        name = Path(path).name
        if is_hidden(name) or is_temp_file(name):
            return
        pool = self._pool
        if pool is None:
            return
        with self._lock:
            if path in self._inflight:
                return  # duplicate event for a file that is already being handled
            self._inflight.add(path)
        self._emit("detected", f"New file detected: {name}", path)
        try:
            pool.submit(self._process, path, config)
        except RuntimeError:  # pool shut down meanwhile
            with self._lock:
                self._inflight.discard(path)

    def _remember(self, path: Path) -> None:
        try:
            st = path.stat()
        except OSError:
            return
        with self._lock:
            self._seen[str(path)] = (st.st_mtime_ns, st.st_size)
            self._seen.move_to_end(str(path))
            while len(self._seen) > 5000:
                self._seen.popitem(last=False)

    def _already_seen(self, path: Path) -> bool:
        try:
            st = path.stat()
        except OSError:
            return False
        with self._lock:
            return self._seen.get(str(path)) == (st.st_mtime_ns, st.st_size)

    def _process(self, raw_path: str, config: MonitorConfig) -> None:
        path = Path(raw_path)
        try:
            if not wait_until_stable(path, stable_for=self.stable_seconds(), timeout=120, poll=0.1):
                if path.exists():
                    self._emit("incomplete", f"Skipped (still being written): {path.name}", raw_path)
                return
            if self._already_seen(path):
                self._emit("skipped", f"Already processed: {path.name}", raw_path)
                return
            self._remember(path)
            rules = self._rules_for(config, path)
            if not rules:
                self._emit("skipped", f"No enabled rule applies to {path.name}", raw_path)
                return
            current = path
            handled = False
            for rule in rules:
                if not current.exists():
                    break
                outcome = self.engine.process_file(rule, current, source="monitor")
                if outcome.status == "no_match":
                    continue
                handled = True
                kind = "processed" if outcome.status == "success" else ("error" if outcome.status == "error" else "skipped")
                self._emit(kind, f"[{rule.name}] {outcome.message}", raw_path)
                self.events_processed += 1
                if outcome.new_path is not None:
                    self._remember(outcome.new_path)
                    if outcome.status == "success" and not current.exists():
                        break
                    current = outcome.new_path
            if not handled:
                self._emit("skipped", f"No rule matched {path.name}", raw_path)
        except Exception as exc:
            log.exception("Monitor failed on %s", path)
            self._emit("error", f"{path.name}: {exc}", raw_path)
            self.repos.activity.add("Folder Monitor", "error", f"Could not process {path.name}", error=str(exc), source="monitor")
        finally:
            with self._lock:
                self._inflight.discard(raw_path)

    def _rules_for(self, config: MonitorConfig, path: Path):
        if config.rule_id:
            rule = self.repos.rules.get(config.rule_id)
            return [rule] if rule and rule.enabled else []
        rules = []
        for rule in self.repos.rules.enabled_for_trigger("new_file"):
            folder = rule.source_folder
            if folder:
                try:
                    if Path(folder).expanduser().resolve() != path.parent.resolve() and not config.recursive:
                        continue
                except OSError:
                    continue
            rules.append(rule)
        return rules
