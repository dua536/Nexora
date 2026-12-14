"""Backup Manager: copy a folder into a timestamped destination and verify every file."""

from __future__ import annotations

import logging
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..core.task_manager import CancelToken
from .file_service import PathSafetyError, human_size, sha256_of, validate_directory

log = logging.getLogger(__name__)


@dataclass
class BackupResult:
    destination: Path | None = None
    total: int = 0
    copied: int = 0
    bytes_copied: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)
    verified: bool = False
    cancelled: bool = False
    record_id: int | None = None

    @property
    def status(self) -> str:
        if self.cancelled:
            return "cancelled"
        if self.failed and self.copied == 0 and self.total > 0:
            return "error"
        return "warning" if self.failed else "success"

    @property
    def summary(self) -> str:
        text = f"{self.copied}/{self.total} files copied ({human_size(self.bytes_copied)})"
        if self.failed:
            text += f", {len(self.failed)} failed"
        if self.cancelled:
            text += ", cancelled"
        elif self.verified and not self.failed:
            text += ", all verified"
        return text


def validate_backup_paths(source: str | Path, destination: str | Path) -> tuple[Path, Path]:
    src = validate_directory(source, writable=False)
    dst = validate_directory(destination, must_exist=False)
    if dst == src or src in dst.parents:
        raise PathSafetyError("The backup destination must not be inside the source folder.")
    if dst in src.parents:
        raise PathSafetyError("The source folder must not be inside the backup destination.")
    return src, dst


def create_backup(
    source: str | Path, destination: str | Path, verify: bool = True,
    token: CancelToken | None = None, progress: Callable[[int, int, str], None] | None = None,
) -> BackupResult:
    """Copy ``source`` into ``destination/<name>_backup_<timestamp>``. Originals are never touched."""
    src, dst_root = validate_backup_paths(source, destination)
    target = dst_root / f"{src.name or 'backup'}_backup_{datetime.now():%Y%m%d_%H%M%S}"
    n = 1
    while target.exists():
        target = dst_root / f"{src.name or 'backup'}_backup_{datetime.now():%Y%m%d_%H%M%S}_{n}"
        n += 1

    files: list[Path] = []
    dirs: list[Path] = []
    for root, dirnames, filenames in os.walk(src, followlinks=False):
        rootp = Path(root)
        dirs.extend(rootp / d for d in dirnames if not (rootp / d).is_symlink())
        files.extend(rootp / f for f in filenames if (rootp / f).is_file() and not (rootp / f).is_symlink())

    result = BackupResult(destination=target, total=len(files))
    target.mkdir(parents=True)
    for d in dirs:
        (target / d.relative_to(src)).mkdir(parents=True, exist_ok=True)

    for i, f in enumerate(files, start=1):
        if token and token.cancelled:
            result.cancelled = True
            break
        if progress:
            progress(i - 1, len(files), f.name)
        out = target / f.relative_to(src)
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, out)
            if verify:
                if out.stat().st_size != f.stat().st_size or sha256_of(out) != sha256_of(f):
                    raise OSError("verification failed: copy differs from the original")
            result.copied += 1
            result.bytes_copied += out.stat().st_size
        except OSError as exc:
            log.warning("Backup of %s failed: %s", f, exc)
            result.failed.append((str(f), str(exc)))
    result.verified = verify and not result.cancelled and not result.failed
    if progress:
        progress(len(files), len(files), "")
    return result


class BackupService:
    """Runs a backup and records the history + activity entries."""

    def __init__(self, repos):
        self.repos = repos

    def run(
        self, source: str | Path, destination: str | Path, verify: bool = True,
        token: CancelToken | None = None, progress=None, origin: str = "manual",
        scheduled_task_id: int | None = None, log_activity: bool = True,
    ) -> BackupResult:
        record = self.repos.backups.start(str(source), str(destination))
        try:
            result = create_backup(source, destination, verify, token, progress)
        except Exception as exc:
            self.repos.backups.finish(record.id, status="error", error=str(exc))
            if log_activity:
                self.repos.activity.add("Backup", "error", f"Backup of {source} failed", error=str(exc),
                                        source=origin, scheduled_task_id=scheduled_task_id)
            raise
        result.record_id = record.id
        detail = "\n".join(f"{p}: {m}" for p, m in result.failed[:50]) or None
        self.repos.backups.finish(
            record.id, status=result.status, destination_path=str(result.destination),
            files_total=result.total, files_copied=result.copied, files_failed=len(result.failed),
            bytes_copied=result.bytes_copied, verified=result.verified, error=detail,
        )
        act_status = {"success": "success", "warning": "warning", "cancelled": "warning", "error": "error"}[result.status]
        if log_activity:
            self.repos.activity.add(
                "Backup", act_status, f"{Path(source).name}: {result.summary}", error=detail,
                source=origin, scheduled_task_id=scheduled_task_id,
            )
        return result
