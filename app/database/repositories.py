"""Repositories: the only place that talks SQL. Each returns detached ORM objects."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import case, delete, func, or_, select

from ..core.rule_validator import RuleSpec, validate_rule
from .connection import Database, DatabaseError
from .models import (
    Activity,
    BackupRecord,
    JournalEntry,
    MonitorConfig,
    Rule,
    ScheduledTask,
    Setting,
    utcnow_local,
)

DEFAULT_SETTINGS: dict[str, str] = {
    "username": "User",
    "theme": "Light (Warm)",
    "font_size": "Medium",
    "notifications": "true",
    "monitor_autostart": "false",
    "organizer_folder": "",
    "backup_destination": "",
    "destination_base": "",
    "groq_model": "",
    "groq_timeout": "30",
    "stable_seconds": "2",
    "backup_verify": "true",
}


class SettingsRepository:
    def __init__(self, db: Database):
        self.db = db

    def get(self, key: str, default: str | None = None) -> str:
        with self.db.session_scope() as s:
            row = s.get(Setting, key)
            if row is not None:
                return row.value
        if default is not None:
            return default
        return DEFAULT_SETTINGS.get(key, "")

    def set(self, key: str, value: Any) -> None:
        if isinstance(value, bool):
            value = "true" if value else "false"
        with self.db.session_scope() as s:
            row = s.get(Setting, key)
            if row is None:
                s.add(Setting(key=key, value=str(value)))
            else:
                row.value = str(value)
        self.db.notify("settings")

    def get_bool(self, key: str) -> bool:
        return self.get(key).strip().lower() in ("1", "true", "yes", "on")

    def get_int(self, key: str, default: int = 0) -> int:
        try:
            return int(float(self.get(key)))
        except ValueError:
            return default

    def all(self) -> dict[str, str]:
        with self.db.session_scope() as s:
            stored = {r.key: r.value for r in s.scalars(select(Setting))}
        return {**DEFAULT_SETTINGS, **stored}


class RuleRepository:
    def __init__(self, db: Database):
        self.db = db

    def create(self, spec: RuleSpec, origin: str = "manual", enabled: bool = True) -> Rule:
        with self.db.session_scope() as s:
            rule = Rule(
                name=spec.name, description=spec.description, trigger=spec.trigger,
                source_folder=spec.source_folder, conditions=[c.model_dump(mode="json") for c in spec.conditions],
                action=spec.action.model_dump(mode="json"), enabled=enabled, origin=origin,
            )
            s.add(rule)
            s.flush()
        self.db.notify("rules")
        return rule

    def update(self, rule_id: int, spec: RuleSpec) -> Rule:
        with self.db.session_scope() as s:
            rule = s.get(Rule, rule_id)
            if rule is None:
                raise DatabaseError("The rule no longer exists.")
            rule.name, rule.description, rule.trigger = spec.name, spec.description, spec.trigger
            rule.source_folder = spec.source_folder
            rule.conditions = [c.model_dump(mode="json") for c in spec.conditions]
            rule.action = spec.action.model_dump(mode="json")
            rule.updated_at = utcnow_local()
        self.db.notify("rules")
        return rule

    def delete(self, rule_id: int) -> None:
        with self.db.session_scope() as s:
            s.execute(delete(Rule).where(Rule.id == rule_id))
        self.db.notify("rules")

    def get(self, rule_id: int) -> Rule | None:
        with self.db.session_scope() as s:
            return s.get(Rule, rule_id)

    def set_enabled(self, rule_id: int, enabled: bool) -> None:
        with self.db.session_scope() as s:
            rule = s.get(Rule, rule_id)
            if rule:
                rule.enabled = enabled
        self.db.notify("rules")

    def set_status(self, rule_id: int, status: str, message: str = "") -> None:
        with self.db.session_scope() as s:
            rule = s.get(Rule, rule_id)
            if rule:
                rule.last_run_at, rule.last_status, rule.last_message = utcnow_local(), status, message[:500]
        self.db.notify("rules")

    def list(self, search: str = "", status: str = "all") -> list[Rule]:
        stmt = select(Rule).order_by(Rule.name.collate("NOCASE"))
        if search.strip():
            like = f"%{search.strip()}%"
            stmt = stmt.where(or_(Rule.name.like(like), Rule.description.like(like)))
        if status == "enabled":
            stmt = stmt.where(Rule.enabled.is_(True))
        elif status == "disabled":
            stmt = stmt.where(Rule.enabled.is_(False))
        elif status == "failed":
            stmt = stmt.where(Rule.last_status == "error")
        with self.db.session_scope() as s:
            return list(s.scalars(stmt))

    def enabled_for_trigger(self, trigger: str) -> list[Rule]:
        with self.db.session_scope() as s:
            stmt = select(Rule).where(Rule.enabled.is_(True), Rule.trigger == trigger).order_by(Rule.id)
            return list(s.scalars(stmt))

    @staticmethod
    def to_spec(rule: Rule) -> RuleSpec:
        spec, errors = validate_rule(
            {
                "name": rule.name, "description": rule.description or "", "trigger": rule.trigger,
                "source_folder": rule.source_folder, "conditions": rule.conditions or [],
                "action": rule.action or {},
            }
        )
        if spec is None:
            raise DatabaseError(f"Stored rule '{rule.name}' is invalid: {'; '.join(errors)}")
        return spec

    def counts(self) -> tuple[int, int]:
        with self.db.session_scope() as s:
            total = s.scalar(select(func.count(Rule.id))) or 0
            enabled = s.scalar(select(func.count(Rule.id)).where(Rule.enabled.is_(True))) or 0
        return total, enabled

    def created_since(self, since: datetime) -> int:
        with self.db.session_scope() as s:
            return s.scalar(select(func.count(Rule.id)).where(Rule.created_at >= since)) or 0


class ActivityRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(
        self, task_name: str, status: str, description: str = "", error: str | None = None,
        source: str = "manual", rule_id: int | None = None, scheduled_task_id: int | None = None,
    ) -> Activity:
        with self.db.session_scope() as s:
            row = Activity(
                task_name=task_name[:160], status=status, description=description, error=error,
                source=source, rule_id=rule_id, scheduled_task_id=scheduled_task_id,
            )
            s.add(row)
            s.flush()
        self.db.notify("activity")
        return row

    def list(
        self, search: str = "", status: str = "all", source: str = "all", limit: int = 500,
        since: datetime | None = None, scheduled_task_id: int | None = None,
    ) -> list[Activity]:
        stmt = select(Activity).order_by(Activity.timestamp.desc(), Activity.id.desc()).limit(limit)
        if search.strip():
            like = f"%{search.strip()}%"
            stmt = stmt.where(or_(Activity.task_name.like(like), Activity.description.like(like), Activity.error.like(like)))
        if status != "all":
            stmt = stmt.where(Activity.status == status)
        if source != "all":
            stmt = stmt.where(Activity.source == source)
        if since:
            stmt = stmt.where(Activity.timestamp >= since)
        if scheduled_task_id is not None:
            stmt = stmt.where(Activity.scheduled_task_id == scheduled_task_id)
        with self.db.session_scope() as s:
            return list(s.scalars(stmt))

    def counts(self) -> dict[str, int]:
        with self.db.session_scope() as s:
            rows = s.execute(select(Activity.status, func.count(Activity.id)).group_by(Activity.status)).all()
        return {status: n for status, n in rows}

    def count_since(self, since: datetime, status: str | None = None) -> int:
        stmt = select(func.count(Activity.id)).where(Activity.timestamp >= since)
        if status:
            stmt = stmt.where(Activity.status == status)
        with self.db.session_scope() as s:
            return s.scalar(stmt) or 0

    def per_day(self, days: int) -> list[tuple[datetime, int]]:
        """Number of activity records for each of the last ``days`` days (oldest first)."""
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        start = today - timedelta(days=days - 1)
        with self.db.session_scope() as s:
            rows = s.execute(
                select(func.date(Activity.timestamp), func.count(Activity.id))
                .where(Activity.timestamp >= start)
                .group_by(func.date(Activity.timestamp))
            ).all()
        by_day = {r[0]: r[1] for r in rows}
        out = []
        for i in range(days):
            day = start + timedelta(days=i)
            out.append((day, by_day.get(day.strftime("%Y-%m-%d"), 0)))
        return out


class MonitorRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(self, path: str, recursive: bool = False, rule_id: int | None = None) -> MonitorConfig:
        with self.db.session_scope() as s:
            cfg = MonitorConfig(path=path, recursive=recursive, rule_id=rule_id)
            s.add(cfg)
            s.flush()
        self.db.notify("monitor")
        return cfg

    def list(self, enabled_only: bool = False) -> list[MonitorConfig]:
        stmt = select(MonitorConfig).order_by(MonitorConfig.id)
        if enabled_only:
            stmt = stmt.where(MonitorConfig.enabled.is_(True))
        with self.db.session_scope() as s:
            return list(s.scalars(stmt))

    def update(self, cfg_id: int, **fields: Any) -> None:
        with self.db.session_scope() as s:
            cfg = s.get(MonitorConfig, cfg_id)
            if cfg:
                for k, v in fields.items():
                    setattr(cfg, k, v)
        self.db.notify("monitor")

    def delete(self, cfg_id: int) -> None:
        with self.db.session_scope() as s:
            s.execute(delete(MonitorConfig).where(MonitorConfig.id == cfg_id))
        self.db.notify("monitor")


class ScheduleRepository:
    def __init__(self, db: Database):
        self.db = db

    def create(self, **fields: Any) -> ScheduledTask:
        with self.db.session_scope() as s:
            task = ScheduledTask(**fields)
            s.add(task)
            s.flush()
        self.db.notify("schedules")
        return task

    def update(self, task_id: int, **fields: Any) -> ScheduledTask:
        with self.db.session_scope() as s:
            task = s.get(ScheduledTask, task_id)
            if task is None:
                raise DatabaseError("The scheduled task no longer exists.")
            for k, v in fields.items():
                setattr(task, k, v)
        self.db.notify("schedules")
        return task

    def delete(self, task_id: int) -> None:
        with self.db.session_scope() as s:
            s.execute(delete(ScheduledTask).where(ScheduledTask.id == task_id))
        self.db.notify("schedules")

    def get(self, task_id: int) -> ScheduledTask | None:
        with self.db.session_scope() as s:
            return s.get(ScheduledTask, task_id)

    def list(self) -> list[ScheduledTask]:
        with self.db.session_scope() as s:
            return list(s.scalars(select(ScheduledTask).order_by(ScheduledTask.name.collate("NOCASE"))))

    def record_run(self, task_id: int, status: str, message: str = "") -> None:
        with self.db.session_scope() as s:
            task = s.get(ScheduledTask, task_id)
            if task:
                task.last_run_at, task.last_status, task.last_message = utcnow_local(), status, message[:500]
        self.db.notify("schedules")


class BackupRepository:
    def __init__(self, db: Database):
        self.db = db

    def start(self, source: str, destination: str) -> BackupRecord:
        with self.db.session_scope() as s:
            rec = BackupRecord(source_path=source, destination_path=destination)
            s.add(rec)
            s.flush()
        self.db.notify("backups")
        return rec

    def finish(self, record_id: int, **fields: Any) -> None:
        with self.db.session_scope() as s:
            rec = s.get(BackupRecord, record_id)
            if rec:
                for k, v in fields.items():
                    setattr(rec, k, v)
                rec.finished_at = utcnow_local()
        self.db.notify("backups")

    def list(self, limit: int = 200) -> list[BackupRecord]:
        with self.db.session_scope() as s:
            return list(s.scalars(select(BackupRecord).order_by(BackupRecord.started_at.desc(), BackupRecord.id.desc()).limit(limit)))


class JournalRepository:
    """Operation journal used for undo."""

    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def new_batch() -> str:
        return uuid.uuid4().hex[:16]

    def add(
        self, batch_id: str, operation: str, source: str, dest: str, label: str = "",
        status: str = "done", undoable: bool | None = None, note: str | None = None,
    ) -> JournalEntry:
        if undoable is None:
            undoable = operation in ("move", "rename")
        with self.db.session_scope() as s:
            entry = JournalEntry(
                batch_id=batch_id, label=label, operation=operation, source_path=str(source),
                dest_path=str(dest), status=status, undoable=undoable, note=note,
            )
            s.add(entry)
            s.flush()
        self.db.notify("journal")
        return entry

    def entries(self, batch_id: str) -> list[JournalEntry]:
        with self.db.session_scope() as s:
            return list(s.scalars(select(JournalEntry).where(JournalEntry.batch_id == batch_id).order_by(JournalEntry.id)))

    def mark(self, entry_id: int, status: str, note: str | None = None) -> None:
        with self.db.session_scope() as s:
            entry = s.get(JournalEntry, entry_id)
            if entry:
                entry.status = status
                entry.note = note
        self.db.notify("journal")

    def batches(self, limit: int = 100) -> list[dict[str, Any]]:
        """Summaries of recent batches (newest first)."""
        with self.db.session_scope() as s:
            rows = s.execute(
                select(
                    JournalEntry.batch_id,
                    func.max(JournalEntry.label),
                    func.min(JournalEntry.timestamp),
                    func.count(JournalEntry.id),
                    func.sum(case((JournalEntry.status == "done", 1), else_=0)),
                    func.sum(case((JournalEntry.status == "undone", 1), else_=0)),
                    func.sum(case((JournalEntry.undoable.is_(True), 1), else_=0)),
                )
                .group_by(JournalEntry.batch_id)
                .order_by(func.max(JournalEntry.id).desc())
                .limit(limit)
            ).all()
        return [
            {"batch_id": r[0], "label": r[1] or "", "timestamp": r[2], "total": r[3],
             "done": int(r[4] or 0), "undone": int(r[5] or 0), "undoable": int(r[6] or 0)}
            for r in rows
        ]

    def latest_batch(self, label_prefix: str = "") -> str | None:
        for b in self.batches(20):
            if b["label"].startswith(label_prefix) and b["done"] > 0 and b["undoable"] > 0:
                return b["batch_id"]
        return None


class Repositories:
    """Bundle of every repository sharing one :class:`Database`."""

    def __init__(self, db: Database):
        self.db = db
        self.settings = SettingsRepository(db)
        self.rules = RuleRepository(db)
        self.activity = ActivityRepository(db)
        self.monitors = MonitorRepository(db)
        self.schedules = ScheduleRepository(db)
        self.backups = BackupRepository(db)
        self.journal = JournalRepository(db)
