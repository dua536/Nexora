"""File Organizer: scan a folder, propose moves by file type, execute after confirmation."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..core.task_manager import CancelToken
from .file_service import (
    PathSafetyError,
    list_files,
    resolve_destination,
    safe_move,
    unique_path,
    validate_directory,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Category:
    name: str
    extensions: tuple[str, ...]
    default_folder: str
    icon: str


CATEGORIES: list[Category] = [
    Category("Documents", (".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt", ".md", ".ppt", ".pptx"), "Documents", "file-text"),
    Category("Images", (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg", ".heic", ".tiff"), "Images", "image"),
    Category("Videos", (".mp4", ".mov", ".avi", ".mkv", ".wmv", ".webm", ".flv"), "Videos", "video"),
    Category("Audio", (".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a"), "Audio", "music"),
    Category("Spreadsheets", (".xlsx", ".xls", ".csv", ".ods"), "Spreadsheets", "grid"),
    Category("Archives", (".zip", ".7z", ".rar", ".tar", ".gz", ".bz2"), "Archives", "archive"),
    Category("Others", (), "Others", "file"),
]
CATEGORY_BY_NAME = {c.name: c for c in CATEGORIES}


def category_for(path: Path, enabled: set[str] | None = None) -> Category | None:
    ext = path.suffix.lower()
    for cat in CATEGORIES:
        if cat.name != "Others" and ext in cat.extensions:
            return cat if enabled is None or cat.name in enabled else None
    others = CATEGORY_BY_NAME["Others"]
    return others if enabled is None or "Others" in enabled else None


@dataclass
class ProposedMove:
    source: Path
    destination: Path
    category: str
    size: int = 0
    renamed_to_avoid_overwrite: bool = False
    include: bool = True


@dataclass
class OrganizeResult:
    moved: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)
    skipped: int = 0
    cancelled: bool = False
    batch_id: str = ""


def scan_folder(
    folder: str | Path,
    enabled_categories: set[str] | None = None,
    destinations: dict[str, str] | None = None,
    base_folder: str | Path | None = None,
    recursive: bool = False,
) -> list[ProposedMove]:
    """Build the list of proposed moves. Nothing is changed on disk."""
    source = validate_directory(folder)
    base = validate_directory(base_folder, must_exist=False) if base_folder else source
    destinations = destinations or {}
    reserved: set[str] = set()
    moves: list[ProposedMove] = []
    for path in list_files(source, recursive=recursive):
        cat = category_for(path, enabled_categories)
        if cat is None:
            continue
        dest_dir = resolve_destination(destinations.get(cat.name) or cat.default_folder, base)
        if path.parent.resolve() == dest_dir:
            continue  # already organised
        target = dest_dir / path.name
        final = unique_path(target, reserved)
        reserved.add(str(final).casefold())
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        moves.append(ProposedMove(path, final, cat.name, size, renamed_to_avoid_overwrite=final != target))
    return moves


def execute_moves(
    moves: list[ProposedMove],
    journal=None,
    token: CancelToken | None = None,
    progress: Callable[[int, int, str], None] | None = None,
    label: str = "File Organizer",
) -> OrganizeResult:
    """Perform the confirmed moves. Failures are collected per file; nothing is ever overwritten."""
    result = OrganizeResult(batch_id=journal.new_batch() if journal else "")
    selected = [m for m in moves if m.include]
    total = len(selected)
    for i, move in enumerate(selected, start=1):
        if token and token.cancelled:
            result.cancelled = True
            break
        if progress:
            progress(i - 1, total, move.source.name)
        try:
            if not move.source.exists():
                raise FileNotFoundError("the file no longer exists")
            dst = move.destination
            if dst.exists():  # something appeared since the preview
                dst = unique_path(dst)
            safe_move(move.source, dst)
            result.moved += 1
            if journal:
                journal.add(result.batch_id, "move", str(move.source), str(dst), label=label)
        except (OSError, PathSafetyError) as exc:
            log.warning("Could not move %s: %s", move.source, exc)
            result.failed.append((str(move.source), str(exc)))
    if progress:
        progress(total, total, "")
    result.skipped = len([m for m in moves if not m.include])
    return result
