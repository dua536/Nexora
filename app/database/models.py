"""SQLAlchemy ORM models for NEXORA (SQLite)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow_local() -> datetime:
    """Naive local timestamp (displayed as-is in the UI)."""
    return datetime.now().replace(microsecond=0)


class Base(DeclarativeBase):
    pass


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class Rule(Base):
    __tablename__ = "rules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(400), default="")
    trigger: Mapped[str] = mapped_column(String(20), default="new_file")
    source_folder: Mapped[str | None] = mapped_column(Text, nullable=True)
    conditions: Mapped[list[Any]] = mapped_column(JSON, default=list)
    action: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    origin: Mapped[str] = mapped_column(String(20), default="manual")  # manual | ai
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_local)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_local)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    last_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    activities: Mapped[list[Activity]] = relationship(back_populates="rule", passive_deletes=True)
    scheduled_tasks: Mapped[list[ScheduledTask]] = relationship(back_populates="rule", passive_deletes=True)
    monitors: Mapped[list[MonitorConfig]] = relationship(back_populates="rule", passive_deletes=True)


class MonitorConfig(Base):
    __tablename__ = "monitor_configs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    path: Mapped[str] = mapped_column(Text)
    recursive: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("rules.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_local)

    rule: Mapped[Rule | None] = relationship(back_populates="monitors")


class ScheduledTask(Base):
    __tablename__ = "scheduled_tasks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    task_type: Mapped[str] = mapped_column(String(20))  # rule | organize | backup
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("rules.id", ondelete="SET NULL"), nullable=True)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    schedule_type: Mapped[str] = mapped_column(String(10))  # once | daily | weekly
    run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # for "once"
    time_of_day: Mapped[str] = mapped_column(String(5), default="09:00")
    weekdays: Mapped[str] = mapped_column(String(20), default="")  # "0,2,4" (Mon=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_local)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    last_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    rule: Mapped[Rule | None] = relationship(back_populates="scheduled_tasks")
    activities: Mapped[list[Activity]] = relationship(back_populates="scheduled_task", passive_deletes=True)


class Activity(Base):
    __tablename__ = "activity"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_name: Mapped[str] = mapped_column(String(160))
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow_local, index=True)
    status: Mapped[str] = mapped_column(String(12), index=True)  # success | error | warning | info
    description: Mapped[str] = mapped_column(Text, default="")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="manual")
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("rules.id", ondelete="SET NULL"), nullable=True)
    scheduled_task_id: Mapped[int | None] = mapped_column(
        ForeignKey("scheduled_tasks.id", ondelete="SET NULL"), nullable=True
    )

    rule: Mapped[Rule | None] = relationship(back_populates="activities")
    scheduled_task: Mapped[ScheduledTask | None] = relationship(back_populates="activities")


class BackupRecord(Base):
    __tablename__ = "backup_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_path: Mapped[str] = mapped_column(Text)
    destination_path: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_local)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="running")  # running|success|error|cancelled|warning
    files_total: Mapped[int] = mapped_column(Integer, default=0)
    files_copied: Mapped[int] = mapped_column(Integer, default=0)
    files_failed: Mapped[int] = mapped_column(Integer, default=0)
    bytes_copied: Mapped[int] = mapped_column(Integer, default=0)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class JournalEntry(Base):
    __tablename__ = "operation_journal"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[str] = mapped_column(String(40), index=True)
    label: Mapped[str] = mapped_column(String(120), default="")
    operation: Mapped[str] = mapped_column(String(12))  # move | rename | copy
    source_path: Mapped[str] = mapped_column(Text)
    dest_path: Mapped[str] = mapped_column(Text)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow_local)
    status: Mapped[str] = mapped_column(String(12), default="done")  # done | undone | failed
    undoable: Mapped[bool] = mapped_column(Boolean, default=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
