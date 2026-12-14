"""Scheduler built on APScheduler. SQLite is the source of truth; jobs are rebuilt from it at start-up."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

from ..core.automation_engine import AutomationEngine
from ..database.models import ScheduledTask
from ..database.repositories import Repositories
from .backup_service import BackupService
from .organizer_service import execute_moves, scan_folder

log = logging.getLogger(__name__)

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_CRON_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
TASK_TYPES = {"rule": "Run a rule on a folder", "organize": "Organize a folder", "backup": "Back up a folder"}


class ScheduleError(ValueError):
    pass


def parse_time(value: str) -> tuple[int, int]:
    try:
        hh, mm = value.split(":")
        h, m = int(hh), int(mm)
        if not (0 <= h < 24 and 0 <= m < 60):
            raise ValueError
        return h, m
    except ValueError:
        raise ScheduleError("Time must look like HH:MM (24 hour clock).") from None


def parse_weekdays(value: str) -> list[int]:
    try:
        days = sorted({int(x) for x in value.split(",") if x.strip() != ""})
    except ValueError:
        raise ScheduleError("Invalid weekday list.") from None
    if not days or any(d < 0 or d > 6 for d in days):
        raise ScheduleError("Choose at least one weekday.")
    return days


def describe_schedule(task: ScheduledTask) -> str:
    if task.schedule_type == "once":
        return "Once, " + (task.run_at.strftime("%b %d, %Y %H:%M") if task.run_at else "?")
    if task.schedule_type == "daily":
        return f"Daily, {task.time_of_day}"
    try:
        days = ", ".join(DAY_NAMES[d] for d in parse_weekdays(task.weekdays))
    except ScheduleError:
        days = "?"
    return f"Weekly, {days} {task.time_of_day}"


def validate_task_fields(f: dict) -> None:
    """Raise :class:`ScheduleError` if a scheduled-task definition is not usable."""
    if not str(f.get("name", "")).strip():
        raise ScheduleError("The task needs a name.")
    ttype = f.get("task_type")
    params = f.get("params") or {}
    if ttype not in TASK_TYPES:
        raise ScheduleError("Unknown task type.")
    if ttype == "rule" and not f.get("rule_id"):
        raise ScheduleError("Choose the rule to run.")
    if ttype in ("rule", "organize") and not params.get("folder"):
        raise ScheduleError("Choose the folder the task works on.")
    if ttype == "backup" and not (params.get("source") and params.get("destination")):
        raise ScheduleError("Choose a backup source and destination.")
    stype = f.get("schedule_type")
    if stype == "once":
        run_at = f.get("run_at")
        if not isinstance(run_at, datetime):
            raise ScheduleError("Choose the date and time.")
        if run_at <= datetime.now():
            raise ScheduleError("The date and time must be in the future.")
    elif stype == "daily":
        parse_time(f.get("time_of_day", ""))
    elif stype == "weekly":
        parse_time(f.get("time_of_day", ""))
        parse_weekdays(f.get("weekdays", ""))
    else:
        raise ScheduleError("Unknown schedule type.")


class SchedulerService:
    def __init__(
        self, repos: Repositories, engine: AutomationEngine,
        on_event: Callable[[str, str], None] | None = None,
    ):
        self.repos, self.engine = repos, engine
        self.backups = BackupService(repos)
        self.on_event = on_event
        self._scheduler: BackgroundScheduler | None = None

    # -- lifecycle -------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return self._scheduler is not None and self._scheduler.running

    def start(self) -> None:
        if self.is_running:
            return
        self._scheduler = BackgroundScheduler(job_defaults={"coalesce": True, "misfire_grace_time": 300, "max_instances": 1})
        self._scheduler.start()
        self.sync_all()

    def shutdown(self) -> None:
        if self._scheduler is not None:
            try:
                self._scheduler.shutdown(wait=False)
            except Exception:
                log.exception("Scheduler shutdown failed")
            self._scheduler = None

    # -- job management --------------------------------------------------
    @staticmethod
    def _job_id(task_id: int) -> str:
        return f"task-{task_id}"

    def _trigger(self, task: ScheduledTask):
        if task.schedule_type == "once":
            return DateTrigger(run_date=task.run_at)
        hour, minute = parse_time(task.time_of_day)
        if task.schedule_type == "daily":
            return CronTrigger(hour=hour, minute=minute)
        days = ",".join(_CRON_DAYS[d] for d in parse_weekdays(task.weekdays))
        return CronTrigger(day_of_week=days, hour=hour, minute=minute)

    def sync_all(self) -> None:
        for task in self.repos.schedules.list():
            self.sync(task)

    def sync(self, task: ScheduledTask) -> None:
        """Make the APScheduler job reflect the database row."""
        if self._scheduler is None:
            return
        job_id = self._job_id(task.id)
        if self._scheduler.get_job(job_id):
            self._scheduler.remove_job(job_id)
        if not task.enabled:
            return
        if task.schedule_type == "once" and task.run_at and task.run_at <= datetime.now() and task.last_run_at is None:
            # The computer was off when it was due: do not run late silently.
            self.repos.schedules.update(task.id, enabled=False, last_status="warning", last_message="Missed: the application was not running at the scheduled time.")
            return
        self._scheduler.add_job(self._run_job, self._trigger(task), args=[task.id], id=job_id, replace_existing=True)

    def add_task(self, **fields) -> ScheduledTask:
        validate_task_fields(fields)
        task = self.repos.schedules.create(**fields)
        self.sync(task)
        return task

    def update_task(self, task_id: int, **fields) -> ScheduledTask:
        existing = self.repos.schedules.get(task_id)
        if existing is None:
            raise ScheduleError("The task no longer exists.")
        merged = {c: getattr(existing, c) for c in ("name", "task_type", "rule_id", "params", "schedule_type", "run_at", "time_of_day", "weekdays")}
        merged.update(fields)
        validate_task_fields(merged)
        task = self.repos.schedules.update(task_id, **fields)
        self.sync(task)
        return task

    def delete_task(self, task_id: int) -> None:
        if self._scheduler and self._scheduler.get_job(self._job_id(task_id)):
            self._scheduler.remove_job(self._job_id(task_id))
        self.repos.schedules.delete(task_id)

    def set_enabled(self, task_id: int, enabled: bool) -> None:
        """Pause (False) or resume (True) a task."""
        task = self.repos.schedules.update(task_id, enabled=enabled)
        if enabled and task.schedule_type == "once" and task.run_at and task.run_at <= datetime.now():
            self.repos.schedules.update(task_id, enabled=False)
            raise ScheduleError("This one-time task is in the past. Edit it and choose a new time.")
        self.sync(task)

    def next_run(self, task_id: int) -> datetime | None:
        if self._scheduler is None:
            return None
        job = self._scheduler.get_job(self._job_id(task_id))
        nrt = getattr(job, "next_run_time", None) if job else None
        return nrt.replace(tzinfo=None) if nrt else None

    def upcoming(self, limit: int = 5) -> list[tuple[ScheduledTask, datetime]]:
        rows = []
        for task in self.repos.schedules.list():
            nxt = self.next_run(task.id)
            if task.enabled and nxt:
                rows.append((task, nxt))
        return sorted(rows, key=lambda r: r[1])[:limit]

    # -- execution ---------------------------------------------------------
    def _run_job(self, task_id: int) -> None:
        self.run_now(task_id)

    def run_now(self, task_id: int) -> str:
        """Execute the task immediately (also used by the APScheduler job). Returns the final status."""
        task = self.repos.schedules.get(task_id)
        if task is None:
            return "error"
        status, message, error = "success", "", None
        try:
            status, message = self._dispatch(task)
        except Exception as exc:
            log.exception("Scheduled task %s failed", task.name)
            status, message, error = "error", f"Task failed: {exc}", str(exc)
        self.repos.schedules.record_run(task.id, status, message)
        self.repos.activity.add(
            f"Scheduled: {task.name}", status, message, error=error, source="scheduler",
            rule_id=task.rule_id, scheduled_task_id=task.id,
        )
        if task.schedule_type == "once":
            self.repos.schedules.update(task.id, enabled=False)
        if self.on_event:
            self.on_event(status, f"{task.name}: {message}")
        return status

    def _dispatch(self, task: ScheduledTask) -> tuple[str, str]:
        params = task.params or {}
        if task.task_type == "rule":
            rule = self.repos.rules.get(task.rule_id) if task.rule_id else None
            if rule is None:
                raise ScheduleError("The rule for this task no longer exists.")
            if not rule.enabled:
                return "warning", f"Rule '{rule.name}' is disabled, nothing was done."
            res = self.engine.run_on_folder(rule, params.get("folder") or rule.source_folder or "", source="scheduler", log_activity=False)
            return ("error" if res.failed else "success"), res.summary
        if task.task_type == "organize":
            moves = scan_folder(
                params["folder"], set(params["categories"]) if params.get("categories") else None,
                params.get("destinations") or {}, params.get("base") or None,
            )
            res = execute_moves(moves, self.repos.journal, label=f"Scheduled: {task.name}")
            msg = f"{res.moved} file(s) organised" + (f", {len(res.failed)} failed" if res.failed else "")
            return ("error" if res.failed else "success"), msg
        if task.task_type == "backup":
            res = self.backups.run(
                params["source"], params["destination"], verify=params.get("verify", True),
                origin="scheduler", scheduled_task_id=task.id, log_activity=False,
            )
            return ("success" if res.status == "success" else res.status), res.summary
        raise ScheduleError(f"Unknown task type {task.task_type}")


def default_folder_hint(path: str) -> str:
    return Path(path).name or path
