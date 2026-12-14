"""Low-level, safety-first file helpers shared by every feature.

Rules enforced here:
* paths are validated and resolved before use, ``..`` traversal is rejected;
* system directories are protected;
* files are never overwritten and never deleted;
* every move/rename can be journaled so it can be undone.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

TEMP_SUFFIXES = {".tmp", ".crdownload", ".part", ".partial", ".download", ".opdownload", ".swp", ".lock"}


class PathSafetyError(Exception):
    """A path failed validation (missing, protected, traversal, ...)."""


# ---------------------------------------------------------------------------
# Path validation
# ---------------------------------------------------------------------------
def _protected_roots() -> list[Path]:
    roots: list[Path] = []
    if sys.platform == "win32":
        for var in ("SystemRoot", "windir", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData"):
            value = os.environ.get(var)
            if value:
                roots.append(Path(value))
        roots.append(Path("C:/Windows"))
    else:
        for p in ("/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/proc", "/root", "/run",
                  "/sbin", "/sys", "/usr", "/var", "/System", "/Library", "/private", "/Applications", "/snap"):
            roots.append(Path(p))
    return roots


def _resolve(path: Path) -> Path:
    try:
        return path.expanduser().resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise PathSafetyError(f"The path could not be resolved: {exc}") from exc


def _is_under(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def protection_reason(path: Path | str) -> str | None:
    """Return why ``path`` is protected, or ``None`` if it is fine to modify."""
    p = _resolve(Path(path))
    if p == Path(p.anchor) or p.parent == p:
        return "Drive roots and the filesystem root are protected."
    try:
        if p == _resolve(Path.home()):
            return "Your whole home folder is too broad. Please choose a sub-folder."
    except PathSafetyError:
        pass
    tmp = _resolve(Path(tempfile.gettempdir()))
    for root in _protected_roots():
        r = _resolve(root)
        if _is_under(p, r) and not _is_under(p, tmp):
            return f"'{r}' is a system location and is protected."
    return None


def has_traversal(raw: str | Path) -> bool:
    return any(part == ".." for part in re.split(r"[\\/]+", str(raw)))


def validate_directory(path: str | Path, *, must_exist: bool = True, writable: bool = True) -> Path:
    """Validate a user-supplied directory and return its resolved path."""
    raw = str(path or "").strip().strip('"')
    if not raw:
        raise PathSafetyError("Please choose a folder first.")
    if "\x00" in raw:
        raise PathSafetyError("The path contains invalid characters.")
    if has_traversal(raw):
        raise PathSafetyError("Paths containing '..' are not allowed.")
    p = _resolve(Path(raw))
    if must_exist and not p.exists():
        raise PathSafetyError(f"The folder does not exist:\n{p}")
    if p.exists() and not p.is_dir():
        raise PathSafetyError(f"This is not a folder:\n{p}")
    if writable:
        reason = protection_reason(p)
        if reason:
            raise PathSafetyError(reason)
        if p.exists() and not os.access(p, os.W_OK):
            raise PathSafetyError(f"You do not have permission to modify this folder:\n{p}")
    elif p.exists() and not os.access(p, os.R_OK):
        raise PathSafetyError(f"You do not have permission to read this folder:\n{p}")
    return p


def resolve_destination(destination: str, base: Path) -> Path:
    """Resolve a rule destination. Relative paths are anchored at ``base`` and may not escape it."""
    raw = destination.strip().strip('"')
    if not raw:
        raise PathSafetyError("The destination is empty.")
    if has_traversal(raw):
        raise PathSafetyError("Destinations containing '..' are not allowed.")
    candidate = Path(raw).expanduser()
    if candidate.is_absolute() or re.match(r"^[A-Za-z]:[\\/]", raw):
        result = _resolve(candidate)
    else:
        result = _resolve(base / candidate)
        if not _is_under(result, _resolve(base)):
            raise PathSafetyError("The destination escapes the base folder.")
    reason = protection_reason(result)
    if reason:
        raise PathSafetyError(reason)
    return result


# ---------------------------------------------------------------------------
# File helpers
# ---------------------------------------------------------------------------
def is_temp_file(name: str) -> bool:
    low = name.lower()
    return low.startswith(("~$", ".~lock")) or Path(low).suffix in TEMP_SUFFIXES or low.startswith(".autopilot_tmp_")


def is_hidden(name: str) -> bool:
    return name.startswith(".")


def list_files(folder: Path, recursive: bool = False) -> Iterator[Path]:
    """Yield regular, visible, non-temporary files (symlinks are ignored)."""
    if recursive:
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not is_hidden(d)]
            for name in sorted(files):
                p = Path(root) / name
                if not is_hidden(name) and not is_temp_file(name) and p.is_file() and not p.is_symlink():
                    yield p
    else:
        try:
            entries = sorted(folder.iterdir(), key=lambda e: e.name.lower())
        except OSError:
            return
        for p in entries:
            if p.is_file() and not p.is_symlink() and not is_hidden(p.name) and not is_temp_file(p.name):
                yield p


def unique_path(path: Path, reserved: set[str] | None = None) -> Path:
    """Return ``path`` or ``name (1).ext`` etc. so that nothing is overwritten."""
    reserved = reserved if reserved is not None else set()

    def taken(p: Path) -> bool:
        return p.exists() or str(p).casefold() in reserved

    if not taken(path):
        return path
    stem, suffix = path.stem, path.suffix
    for i in range(1, 10000):
        candidate = path.with_name(f"{stem} ({i}){suffix}")
        if not taken(candidate):
            return candidate
    raise PathSafetyError(f"Could not find a free file name for {path.name}")


def safe_move(src: Path, dst: Path) -> Path:
    """Move without ever overwriting. Raises ``FileExistsError`` if ``dst`` exists."""
    if not src.exists():
        raise FileNotFoundError(f"The file no longer exists: {src}")
    if dst.exists():
        raise FileExistsError(f"Refusing to overwrite: {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    return dst


def safe_copy(src: Path, dst: Path) -> Path:
    if dst.exists():
        raise FileExistsError(f"Refusing to overwrite: {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst


def sha256_of(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def wait_until_stable(path: Path, stable_for: float = 2.0, timeout: float = 60.0, poll: float = 0.25) -> bool:
    """Wait until ``path`` stops changing (size/mtime) and can be opened. False on timeout."""
    deadline = time.monotonic() + timeout
    last_sig, stable_since = None, None
    while time.monotonic() < deadline:
        try:
            st = path.stat()
        except OSError:
            return False
        sig = (st.st_size, st.st_mtime_ns)
        if sig == last_sig:
            if stable_since is not None and time.monotonic() - stable_since >= stable_for:
                try:
                    with open(path, "rb"):
                        pass
                    if sys.platform == "win32":  # writers keep exclusive locks on Windows
                        with open(path, "ab"):
                            pass
                    return True
                except OSError:
                    stable_since = time.monotonic()
        else:
            last_sig, stable_since = sig, time.monotonic()
        time.sleep(poll)
    return False


def human_size(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(num) < 1024 or unit == "TB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
    return f"{num:.1f} TB"


# ---------------------------------------------------------------------------
# Undo
# ---------------------------------------------------------------------------
class UndoResult:
    def __init__(self) -> None:
        self.restored = 0
        self.failed: list[tuple[str, str]] = []

    @property
    def ok(self) -> bool:
        return not self.failed


def undo_batch(batch_id: str, journal) -> UndoResult:
    """Reverse the moves/renames recorded for ``batch_id`` (newest first). Never overwrites, never deletes."""
    result = UndoResult()
    for entry in reversed(journal.entries(batch_id)):
        if entry.status != "done" or not entry.undoable:
            continue
        original, current = Path(entry.source_path), Path(entry.dest_path)
        try:
            if not current.exists():
                raise FileNotFoundError("the file is no longer at its new location")
            if original.exists():
                raise FileExistsError("something already exists at the original location")
            safe_move(current, original)
            journal.mark(entry.id, "undone")
            result.restored += 1
        except Exception as exc:
            journal.mark(entry.id, "done", note=f"Undo failed: {exc}")
            result.failed.append((str(current), str(exc)))
    return result
