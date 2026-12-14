"""Small formatting helpers for the UI."""

from __future__ import annotations

from datetime import datetime


def rel_time(dt: datetime | None, now: datetime | None = None) -> str:
    if dt is None:
        return "never"
    now = now or datetime.now()
    secs = int((now - dt).total_seconds())
    if secs < 45:
        return "just now"
    if secs < 3600:
        m = max(1, secs // 60)
        return f"{m} min ago"
    if secs < 86400:
        h = secs // 3600
        return f"{h} hour{'s' if h != 1 else ''} ago"
    if secs < 7 * 86400:
        d = secs // 86400
        return f"{d} day{'s' if d != 1 else ''} ago"
    return dt.strftime("%b %d, %Y")


def when_text(dt: datetime, now: datetime | None = None) -> str:
    now = now or datetime.now()
    clock = dt.strftime("%I:%M %p").lstrip("0")
    days = (dt.date() - now.date()).days
    if days == 0:
        return f"Today, {clock}"
    if days == 1:
        return f"Tomorrow, {clock}"
    if 1 < days < 7:
        return f"{dt.strftime('%a')}, {clock}"
    return f"{dt.strftime('%b %d')}, {clock}"


def full_time(dt: datetime | None) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else "—"


def elide_path(path: str, limit: int = 60) -> str:
    return path if len(path) <= limit else path[: limit // 2 - 1] + "…" + path[-(limit // 2) :]
