"""Background backup job."""

from __future__ import annotations

from .file_worker import QtJob


def backup_job(ctx, source: str, destination: str, verify: bool = True) -> QtJob:
    return QtJob(
        ctx.tasks, "backup",
        lambda token, progress: ctx.backups.run(source, destination, verify=verify, token=token, progress=progress),
    )
