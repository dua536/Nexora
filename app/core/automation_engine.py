"""Executes validated rules against files. The only code path that acts on rules."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..database.models import Rule
from ..database.repositories import Repositories
from ..services.file_service import (
    PathSafetyError,
    list_files,
    resolve_destination,
    safe_copy,
    safe_move,
    unique_path,
    validate_directory,
)
from ..services.rename_service import to_strftime
from .rule_validator import RuleSpec
from .task_manager import CancelToken

log = logging.getLogger(__name__)


@dataclass
class PlannedAction:
    source: Path
    destination: Path
    operation: str  # move | copy | rename
    conflict_renamed: bool = False


@dataclass
class FileOutcome:
    status: str  # success | skipped | no_match | error
    message: str = ""
    new_path: Path | None = None


@dataclass
class FolderRunResult:
    matched: int = 0
    succeeded: int = 0
    skipped: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)
    cancelled: bool = False
    batch_id: str = ""

    @property
    def summary(self) -> str:
        parts = [f"{self.succeeded} processed"]
        if self.skipped:
            parts.append(f"{self.skipped} skipped")
        if self.failed:
            parts.append(f"{len(self.failed)} failed")
        return f"{self.matched} matching file(s): " + ", ".join(parts)


def matches(spec: RuleSpec, path: Path) -> bool:
    """All conditions must hold (logical AND). An empty list matches every file."""
    try:
        stat = path.stat()
    except OSError:
        return False
    name = path.name.lower()
    for cond in spec.conditions:
        v = cond.value
        if cond.field == "extension":
            if path.suffix.lower() not in v:  # type: ignore[operator]
                return False
        elif cond.field == "name_contains":
            if str(v).lower() not in name:
                return False
        elif cond.field == "name_starts_with":
            if not name.startswith(str(v).lower()):
                return False
        elif cond.field == "name_ends_with":
            if not path.stem.lower().endswith(str(v).lower()):
                return False
        elif cond.field == "size_greater_mb":
            if not stat.st_size > float(v) * 1024 * 1024:  # type: ignore[arg-type]
                return False
        elif cond.field == "size_less_mb":
            if not stat.st_size < float(v) * 1024 * 1024:  # type: ignore[arg-type]
                return False
        elif cond.field == "older_than_days":
            age_days = (time.time() - stat.st_mtime) / 86400
            if not age_days > float(v):  # type: ignore[arg-type]
                return False
    return True


class AutomationEngine:
    def __init__(self, repos: Repositories):
        self.repos = repos

    # -- helpers --------------------------------------------------------
    def destination_base(self) -> Path:
        configured = self.repos.settings.get("destination_base").strip()
        return Path(configured).expanduser() if configured else Path.home()

    def plan(self, spec: RuleSpec, path: Path, reserved: set[str] | None = None) -> PlannedAction | None:
        """Work out what the rule would do with ``path`` (no file is touched)."""
        action = spec.action
        if action.type in ("move", "copy"):
            dest_dir = resolve_destination(action.destination or "", self.destination_base())
            if path.parent.resolve() == dest_dir:
                return None  # already there
            target = dest_dir / path.name
        else:
            parts = [path.stem]
            if action.add_date:
                parts.append(datetime.now().strftime(to_strftime(action.date_format)))
            target = path.with_name(f"{action.prefix}{'_'.join(parts)}{action.suffix}{path.suffix}")
            if target == path or (action.prefix and path.name.startswith(action.prefix) and not action.add_date and not action.suffix):
                return None  # avoids prefixing the same file again and again
        if target.exists() or (reserved and str(target).casefold() in reserved):
            if action.conflict == "skip":
                raise FileExistsError(f"'{target.name}' already exists (rule says: skip)")
            target = unique_path(target, reserved)
        return PlannedAction(path, target, action.type, conflict_renamed=False)

    def _apply(self, planned: PlannedAction, batch_id: str, label: str) -> None:
        if planned.operation == "copy":
            safe_copy(planned.source, planned.destination)
            self.repos.journal.add(batch_id, "copy", str(planned.source), str(planned.destination), label=label, undoable=False)
        else:
            safe_move(planned.source, planned.destination)
            op = "rename" if planned.operation == "rename" else "move"
            self.repos.journal.add(batch_id, op, str(planned.source), str(planned.destination), label=label)

    # -- single file ----------------------------------------------------
    def process_file(
        self, rule: Rule, path: Path, source: str = "monitor", batch_id: str | None = None,
        log_activity: bool = True,
    ) -> FileOutcome:
        try:
            spec = self.repos.rules.to_spec(rule)
        except Exception as exc:
            return self._finish(rule, path, FileOutcome("error", f"Invalid rule: {exc}"), source, log_activity)
        if not matches(spec, path):
            return FileOutcome("no_match")
        batch_id = batch_id or self.repos.journal.new_batch()
        try:
            planned = self.plan(spec, path)
            if planned is None:
                return FileOutcome("skipped", "Nothing to do (already in place)")
            self._apply(planned, batch_id, f"Rule: {spec.name}")
            verb = {"move": "Moved", "copy": "Copied", "rename": "Renamed"}[planned.operation]
            outcome = FileOutcome("success", f"{verb} {path.name} → {planned.destination}", planned.destination)
        except FileExistsError as exc:
            outcome = FileOutcome("skipped", str(exc))
        except (OSError, PathSafetyError) as exc:
            outcome = FileOutcome("error", str(exc))
        return self._finish(rule, path, outcome, source, log_activity)

    def _finish(self, rule: Rule, path: Path, outcome: FileOutcome, source: str, log_activity: bool) -> FileOutcome:
        status = {"success": "success", "skipped": "warning", "error": "error"}.get(outcome.status)
        if status and log_activity:
            self.repos.activity.add(
                rule.name, status, outcome.message or f"Processed {path.name}",
                error=outcome.message if status == "error" else None, source=source, rule_id=rule.id,
            )
        if outcome.status in ("success", "error"):
            self.repos.rules.set_status(rule.id, outcome.status, outcome.message)
        return outcome

    # -- whole folder ---------------------------------------------------
    def preview_folder(self, rule: Rule, folder: str | Path) -> list[PlannedAction]:
        spec = self.repos.rules.to_spec(rule)
        root = validate_directory(folder, writable=spec.action.type != "copy")
        reserved: set[str] = set()
        planned: list[PlannedAction] = []
        for path in list_files(root):
            if matches(spec, path):
                try:
                    item = self.plan(spec, path, reserved)
                except (FileExistsError, PathSafetyError):
                    continue
                if item:
                    reserved.add(str(item.destination).casefold())
                    planned.append(item)
        return planned

    def run_on_folder(
        self, rule: Rule, folder: str | Path, source: str = "manual",
        token: CancelToken | None = None, progress=None, log_activity: bool = True,
    ) -> FolderRunResult:
        """Apply ``rule`` to every matching file in ``folder`` and log one summary entry."""
        result = FolderRunResult(batch_id=self.repos.journal.new_batch())
        try:
            spec = self.repos.rules.to_spec(rule)
            root = validate_directory(folder, writable=spec.action.type != "copy")
            files = [p for p in list_files(root) if matches(spec, p)]
        except Exception as exc:
            if log_activity:
                self.repos.activity.add(rule.name, "error", "Rule could not run", error=str(exc), source=source, rule_id=rule.id)
            self.repos.rules.set_status(rule.id, "error", str(exc))
            raise
        result.matched = len(files)
        for i, path in enumerate(files, start=1):
            if token and token.cancelled:
                result.cancelled = True
                break
            if progress:
                progress(i - 1, len(files), path.name)
            outcome = self.process_file(rule, path, source=source, batch_id=result.batch_id, log_activity=False)
            if outcome.status == "success":
                result.succeeded += 1
            elif outcome.status == "error":
                result.failed.append((str(path), outcome.message))
            elif outcome.status == "skipped":
                result.skipped += 1
        status = "error" if result.failed else ("warning" if result.cancelled else "success")
        detail = "\n".join(f"{p}: {m}" for p, m in result.failed[:20]) or None
        if log_activity:
            self.repos.activity.add(
                rule.name, status, f"Ran on {root}: {result.summary}" + (" (cancelled)" if result.cancelled else ""),
                error=detail, source=source, rule_id=rule.id,
            )
        self.repos.rules.set_status(rule.id, "error" if result.failed else "success", result.summary)
        return result
