"""Recurrence helpers — spec 005 FR-4. Build the API's ``recurrence`` objects (spec 003 FR-2).

Calendar kinds fire at wall-clock ``at`` in the schedule's time zone::

    from scheduler_client import recurrence as r
    r.weekly(["mon", "wed"], "09:30")      # Weekly on Mon, Wed at 09:30
    r.monthly_weekday(2, "tue", "08:00")    # 2nd Tuesday of each month
    r.interval("15m")                       # every 15 minutes
    r.cron("0 9 * * 1-5")                   # fallback

Not expressible (by Temporal calendars or cron): every N weeks / months, last weekday of month.
"""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta
from typing import Any, Dict, Iterable, Union

Recurrence = Dict[str, Any]
TimeLike = Union[str, time]
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DURATION = re.compile(r"^(\d+)\s*([smhd])$", re.IGNORECASE)


def weekday(value: str) -> str:
    """'Monday' / 'MON' / 'mon' -> 'mon'. Raises ValueError for anything else."""
    day = str(value).strip().lower()[:3]
    if day not in WEEKDAYS:
        raise ValueError(f"bad weekday {value!r}: use mon … sun")
    return day


def clock(value: TimeLike) -> str:
    """'9' -> '09:00', '9:5' -> '09:05', time(7, 30) -> '07:30', '07:00:15' kept."""
    if isinstance(value, time):
        return value.strftime("%H:%M:%S" if value.second else "%H:%M")
    parts = str(value).strip().split(":")
    if not 1 <= len(parts) <= 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"bad time {value!r}: use HH:MM")
    h, m = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
    s = int(parts[2]) if len(parts) == 3 else None
    if not (0 <= h <= 23 and 0 <= m <= 59 and (s is None or 0 <= s <= 59)):
        raise ValueError(f"bad time {value!r}")
    return f"{h:02d}:{m:02d}" + (f":{s:02d}" if s is not None else "")


def duration(value: Union[str, int, float, timedelta]) -> str:
    """'15m' -> 'PT15M', '2h' -> 'PT2H', '1d' -> 'P1D', 90 (s) / timedelta -> 'PT90S'."""
    if isinstance(value, timedelta):
        secs = int(value.total_seconds())
    elif isinstance(value, (int, float)):
        secs = int(value)
    else:
        m = _DURATION.match(value.strip())
        if not m:
            raise ValueError(f"bad duration {value!r}: use <n>s, <n>m, <n>h or <n>d (e.g. 15m)")
        n, unit = int(m.group(1)), m.group(2).lower()
        if n <= 0:
            raise ValueError("duration must be positive")
        return {"s": f"PT{n}S", "m": f"PT{n}M", "h": f"PT{n}H", "d": f"P{n}D"}[unit]
    if secs <= 0:
        raise ValueError("duration must be positive")
    return f"PT{secs}S"


def once(at: Union[str, datetime]) -> Recurrence:
    """Single run at a date-time (naive = wall clock in the schedule time zone)."""
    return {"kind": "once", "at": at.isoformat() if isinstance(at, datetime) else str(at)}


def daily(at: TimeLike, weekdays_only: bool = False) -> Recurrence:
    """Every day — or Monday to Friday with ``weekdays_only``."""
    rec: Recurrence = {"kind": "daily", "at": clock(at)}
    if weekdays_only:
        rec["weekdays_only"] = True
    return rec


def weekdays(at: TimeLike) -> Recurrence:
    """Every weekday (Monday to Friday)."""
    return daily(at, weekdays_only=True)


def weekly(days: Union[str, Iterable[str]], at: TimeLike) -> Recurrence:
    """Weekly on ``days`` ('mon,wed' or ['mon', 'wed'])."""
    items = days.split(",") if isinstance(days, str) else list(days)
    parsed = [weekday(d) for d in items if str(d).strip()]
    if not parsed:
        raise ValueError("weekly needs at least one day")
    return {"kind": "weekly", "days": parsed, "at": clock(at)}


def monthly(day: int, at: TimeLike) -> Recurrence:
    """Monthly on day 1–31 (months without that day are skipped)."""
    if not 1 <= int(day) <= 31:
        raise ValueError("monthly day must be 1–31")
    return {"kind": "monthly", "day": int(day), "at": clock(at)}


def monthly_weekday(week: int, day: str, at: TimeLike) -> Recurrence:
    """Monthly on the Nth (1–4) weekday, e.g. (2, 'tue') = 2nd Tuesday."""
    if not 1 <= int(week) <= 4:
        raise ValueError("week must be 1–4 ('last' is not supported)")
    return {"kind": "monthly_weekday", "week": int(week), "weekday": weekday(day), "at": clock(at)}


def yearly(month: int, day: int, at: TimeLike) -> Recurrence:
    """Annually on month/day."""
    if not 1 <= int(month) <= 12 or not 1 <= int(day) <= 31:
        raise ValueError("yearly needs month 1–12 and day 1–31")
    return {"kind": "yearly", "month": int(month), "day": int(day), "at": clock(at)}


def interval(every: Union[str, int, float, timedelta]) -> Recurrence:
    """Fixed interval from the Unix epoch: '15m', '2h', '1d', seconds or a timedelta."""
    return {"kind": "interval", "every": duration(every)}


def cron(expression: str) -> Recurrence:
    """Raw cron expression (evaluated in the schedule time zone) — the fallback."""
    expr = " ".join(str(expression).split())
    if not expr:
        raise ValueError("cron expression is empty")
    return {"kind": "cron", "expression": expr}
