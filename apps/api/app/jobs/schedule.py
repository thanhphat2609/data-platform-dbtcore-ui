"""Cron schedules: validation and next fire time, in the job's time zone."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import croniter


def check_cron(expr: str) -> str:
    """A standard 5-field cron expression (minute hour day month weekday)."""
    expr = " ".join(expr.split())
    if len(expr.split(" ")) != 5 or not croniter.is_valid(expr):
        raise ValueError("Schedule must be a 5-field cron expression, e.g. '0 6 * * 1-5'")
    return expr


def check_timezone(name: str) -> str:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"Unknown time zone '{name}'") from None
    return name


def as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; everything here is stored in UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def next_fire(expr: str, timezone: str, after: datetime) -> datetime:
    """The first time strictly after `after` that matches `expr` in `timezone`, in UTC."""
    local = as_utc(after).astimezone(ZoneInfo(timezone))
    return croniter(expr, local).get_next(datetime).astimezone(UTC)
