"""Bulk Renamer: build a preview, detect duplicates/conflicts, rename safely and journal it."""

from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from ..core.task_manager import CancelToken
from .file_service import safe_move

_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_WIN = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def to_strftime(fmt: str) -> str:
    """Convert friendly tokens (YYYY-MM-DD HH.mm.ss) to strftime."""
    out = fmt
    for token, code in (("YYYY", "%Y"), ("YY", "%y"), ("MM", "%m"), ("DD", "%d"), ("HH", "%H"), ("mm", "%M"), ("ss", "%S")):
        out = out.replace(token, code)
    return out


@dataclass
class RenameOptions:
    prefix: str = ""
    suffix: str = ""
    find: str = ""
    replace: str = ""
    case_sensitive: bool = True
    keep_name: bool = True
    numbering: bool = False
    start: int = 1
    step: int = 1
    padding: int = 3
    date: bool = False
    date_format: str = "YYYY-MM-DD"
    date_source: str = "today"  # today | modified


@dataclass
class RenamePlan:
    source: Path
    new_name: str
    status: str = "ok"  # ok | unchanged | duplicate | exists | invalid
    message: str = ""
    include: bool = True

    @property
    def target(self) -> Path:
        return self.source.with_name(self.new_name)

    @property
    def can_apply(self) -> bool:
        return self.status == "ok" and self.include


@dataclass
class RenameResult:
    renamed: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)
    cancelled: bool = False
    batch_id: str = ""


def _new_name(path: Path, opts: RenameOptions, index: int, now: datetime) -> str:
    stem = path.stem
    if opts.find:
        flags = 0 if opts.case_sensitive else re.IGNORECASE
        stem = re.sub(re.escape(opts.find), lambda _m: opts.replace, stem, flags=flags)
    tokens: list[str] = []
    if opts.keep_name and stem:
        tokens.append(stem)
    if opts.numbering:
        tokens.append(f"{opts.start + index * opts.step:0{max(opts.padding, 1)}d}")
    if opts.date:
        when = now
        if opts.date_source == "modified":
            try:
                when = datetime.fromtimestamp(path.stat().st_mtime)
            except OSError:
                when = now
        tokens.append(when.strftime(to_strftime(opts.date_format)))
    return f"{opts.prefix}{'_'.join(tokens)}{opts.suffix}{path.suffix}"


def build_preview(files: list[Path], opts: RenameOptions, now: datetime | None = None) -> list[RenamePlan]:
    """Compute the before/after list and flag problems. Touches nothing on disk."""
    now = now or datetime.now()
    plans = [RenamePlan(p, _new_name(p, opts, i, now)) for i, p in enumerate(files)]
    sources = {str(p.source).casefold() for p in plans}
    seen: dict[str, RenamePlan] = {}
    for plan in plans:
        name = plan.new_name
        ext = plan.source.suffix
        stem = name[: len(name) - len(ext)] if ext and name.endswith(ext) else Path(name).stem
        if name == plan.source.name:
            plan.status, plan.message = "unchanged", "Name does not change"
        elif not stem.strip() or _ILLEGAL.search(name) or name.endswith((" ", ".")) or stem.lower() in _RESERVED_WIN:
            plan.status, plan.message = "invalid", "Not a valid file name"
        elif len(name) > 255:
            plan.status, plan.message = "invalid", "Name is too long"
        else:
            key = str(plan.target).casefold()
            if key in seen:
                plan.status, plan.message = "duplicate", f"Same name as {seen[key].source.name}"
                if seen[key].status == "ok":
                    seen[key].status, seen[key].message = "duplicate", f"Same name as {plan.source.name}"
            elif plan.target.exists() and key not in sources:
                plan.status, plan.message = "exists", "A file with this name already exists"
            else:
                seen[key] = plan
    return plans


def apply_renames(
    plans: list[RenamePlan], journal=None, token: CancelToken | None = None,
    progress: Callable[[int, int, str], None] | None = None, label: str = "Bulk Renamer",
) -> RenameResult:
    """Rename every plan that is OK. Uses temporary names when targets overlap with sources."""
    todo = [p for p in plans if p.can_apply]
    result = RenameResult(batch_id=journal.new_batch() if journal else "")
    sources = {str(p.source).casefold() for p in todo}
    overlap = any(str(p.target).casefold() in sources for p in todo)
    total = len(todo)

    staged: list[tuple[RenamePlan, Path]] = []
    if overlap:  # phase 1: move everything out of the way
        for i, plan in enumerate(todo):
            if token and token.cancelled:
                break
            tmp = plan.source.with_name(f".autopilot_tmp_{uuid.uuid4().hex[:8]}_{i}")
            try:
                safe_move(plan.source, tmp)
                staged.append((plan, tmp))
            except OSError as exc:
                result.failed.append((str(plan.source), str(exc)))
        if token and token.cancelled:  # cancelled while staging: put everything back
            for plan, tmp in staged:
                try:
                    safe_move(tmp, plan.source)
                except OSError as exc:
                    result.failed.append((str(tmp), f"could not restore original name: {exc}"))
            result.cancelled = True
            return result
        pairs = staged
    else:
        pairs = [(p, p.source) for p in todo]

    for i, (plan, current) in enumerate(pairs, start=1):
        if token and token.cancelled and not overlap:
            result.cancelled = True
            break
        if progress:
            progress(i - 1, total, plan.source.name)
        try:
            safe_move(current, plan.target)
            result.renamed += 1
            if journal:
                journal.add(result.batch_id, "rename", str(plan.source), str(plan.target), label=label)
        except OSError as exc:
            result.failed.append((str(plan.source), str(exc)))
            if overlap and current != plan.source and current.exists() and not plan.source.exists():
                try:  # put the file back under its original name
                    safe_move(current, plan.source)
                except OSError:
                    result.failed.append((str(current), "could not restore original name"))
    if token and token.cancelled:
        result.cancelled = True
    if progress:
        progress(total, total, "")
    return result
