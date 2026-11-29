#!/usr/bin/env python3
"""
scheduler_api_lib — util library for the scheduler-api skill (stdlib only).

Atomic, side-effect-free helpers used by ``scheduler_api.py``:

    Recurrence   parse_duration, build_recurrence
    Requests     parse_arg_value, build_create_body, build_update_body, schedule_path
    HTTP         ApiError, ServiceUnreachable, request
    Formatting   fmt_time, format_view, format_list, format_executions, format_overview

The HTTP contract (routes, bodies, error codes) is owned by the scheduler service itself:
``<base-url>/openapi.json`` (Swagger UI at ``<base-url>/api``).
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

CALENDAR_KINDS = ("daily", "weekly", "monthly", "monthly_weekday", "yearly")
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DURATION = re.compile(r"^(\d+)\s*([smhd])$", re.IGNORECASE)
_ISO_UNIT = {"s": ("T", "S"), "m": ("T", "M"), "h": ("T", "H"), "d": ("", "D")}


# --------------------------------------------------------------------------- #
# Recurrence
# --------------------------------------------------------------------------- #

def parse_duration(text: str) -> str:
    """'15m' -> 'PT15M', '2h' -> 'PT2H', '1d' -> 'P1D', '90s' -> 'PT90S' (ISO 8601)."""
    m = _DURATION.match(text.strip())
    if not m:
        raise ValueError(f"bad duration {text!r}: use <n>s, <n>m, <n>h or <n>d (e.g. 15m)")
    n, unit = int(m.group(1)), m.group(2).lower()
    if n <= 0:
        raise ValueError("duration must be positive")
    t, suffix = _ISO_UNIT[unit]
    return f"P{t}{n}{suffix}"


def _weekday(text: str) -> str:
    day = text.strip().lower()[:3]
    if day not in WEEKDAYS:
        raise ValueError(f"bad weekday {text!r}: use mon … sun")
    return day


def build_recurrence(
    *,
    weekly: str | None = None,
    daily: bool = False,
    weekdays_only: bool = False,
    monthly: int | None = None,
    monthly_weekday: str | None = None,
    yearly: str | None = None,
    once: str | None = None,
    every: str | None = None,
    cron: str | None = None,
    raw: str | None = None,
    at: str | None = None,
) -> dict[str, Any] | None:
    """Turn CLI recurrence flags into the API's recurrence object (None when none given).

    Exactly one of weekly / daily / monthly / monthly_weekday / yearly / once / every / cron /
    raw. Calendar kinds need ``at`` (HH:MM). Examples::

        weekly="mon,wed", at="09:30"   -> {"kind": "weekly", "days": ["mon", "wed"], "at": "09:30"}
        monthly_weekday="2:tue", at="8" -> {"kind": "monthly_weekday", "week": 2, ...}
        every="15m"                     -> {"kind": "interval", "every": "PT15M"}
    """
    given = [k for k, v in {
        "weekly": weekly, "daily": daily, "monthly": monthly,
        "monthly_weekday": monthly_weekday, "yearly": yearly, "once": once,
        "every": every, "cron": cron, "recurrence": raw,
    }.items() if v not in (None, False)]
    if len(given) > 1:
        raise ValueError(f"give only one recurrence, got: {', '.join(given)}")
    if not given:
        if at or weekdays_only:
            raise ValueError("--at / --weekdays-only need a recurrence (e.g. --weekly mon)")
        return None
    kind = given[0]
    if weekdays_only and kind != "daily":
        raise ValueError("--weekdays-only only applies to --daily")
    at_value = _normalize_time(at) if at else None
    if kind in ("weekly", "daily", "monthly", "monthly_weekday", "yearly") and not at_value:
        raise ValueError(f"--{kind.replace('_', '-')} needs --at HH:MM")

    if kind == "recurrence":
        rec = json.loads(raw)  # type: ignore[arg-type]
        if not isinstance(rec, dict) or "kind" not in rec:
            raise ValueError('--recurrence must be a JSON object with "kind"')
        return rec
    if kind == "weekly":
        days = [_weekday(d) for d in weekly.split(",") if d.strip()]  # type: ignore[union-attr]
        if not days:
            raise ValueError("--weekly needs at least one day, e.g. mon,wed")
        return {"kind": "weekly", "days": days, "at": at_value}
    if kind == "daily":
        rec: dict[str, Any] = {"kind": "daily", "at": at_value}
        if weekdays_only:
            rec["weekdays_only"] = True
        return rec
    if kind == "monthly":
        return {"kind": "monthly", "day": int(monthly), "at": at_value}  # type: ignore[arg-type]
    if kind == "monthly_weekday":
        try:
            week, day = monthly_weekday.split(":")  # type: ignore[union-attr]
            return {"kind": "monthly_weekday", "week": int(week), "weekday": _weekday(day),
                    "at": at_value}
        except ValueError as err:
            raise ValueError(f"--monthly-weekday is N:DAY, e.g. 2:tue ({err})") from err
    if kind == "yearly":
        try:
            month, day = (int(x) for x in yearly.split("-"))  # type: ignore[union-attr]
        except ValueError as err:
            raise ValueError("--yearly is MM-DD, e.g. 03-01") from err
        return {"kind": "yearly", "month": month, "day": day, "at": at_value}
    if kind == "once":
        return {"kind": "once", "at": once}
    if kind == "every":
        return {"kind": "interval", "every": parse_duration(every)}  # type: ignore[arg-type]
    return {"kind": "cron", "expression": cron}


def _normalize_time(text: str) -> str:
    """'9' -> '09:00', '9:5' -> '09:05', '09:30' -> '09:30', '07:00:15' kept."""
    parts = text.strip().split(":")
    if not 1 <= len(parts) <= 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"bad time {text!r}: use HH:MM")
    nums = [int(p) for p in parts] + [0] * (2 - len(parts[:2]))
    h, m = nums[0], nums[1]
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(f"bad time {text!r}")
    return f"{h:02d}:{m:02d}" + (f":{int(parts[2]):02d}" if len(parts) == 3 else "")


# --------------------------------------------------------------------------- #
# Requests
# --------------------------------------------------------------------------- #

def parse_arg_value(text: str) -> Any:
    """A workflow arg: JSON when it parses ('42', '{"a":1}', 'true'), else the raw string."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _overlay(base: dict[str, Any], **fields: Any) -> dict[str, Any]:
    out = dict(base)
    out.update({k: v for k, v in fields.items() if v is not None})
    return out


def build_create_body(
    base: dict[str, Any] | None = None,
    *,
    name: str | None = None,
    schedule_id: str | None = None,
    workflow: str | None = None,
    task_queue: str | None = None,
    args: list[Any] | None = None,
    recurrence: dict[str, Any] | None = None,
    timezone: str | None = None,
    starts_at: str | None = None,
    ends_at: str | None = None,
    max_runs: int | None = None,
    overlap: str | None = None,
    inactive: bool = False,
    note: str | None = None,
) -> dict[str, Any]:
    """Body for POST /schedules: ``base`` (from --body) overlaid with the given flags.
    Raises ValueError when a required field is still missing."""
    body = _overlay(
        base or {}, name=name, id=schedule_id, workflow=workflow, task_queue=task_queue,
        args=args, recurrence=recurrence, timezone=timezone, starts_at=starts_at,
        ends_at=ends_at, max_runs=max_runs, overlap=overlap, note=note,
    )
    if inactive:
        body["active"] = False
    missing = [k for k in ("name", "workflow", "task_queue", "recurrence") if not body.get(k)]
    if missing:
        flags = ", ".join("--" + m.replace("_", "-") for m in missing)
        raise ValueError(f"missing {flags} (or put them in --body)")
    return body


def build_update_body(
    base: dict[str, Any] | None = None,
    *,
    name: str | None = None,
    args: list[Any] | None = None,
    recurrence: dict[str, Any] | None = None,
    timezone: str | None = None,
    starts_at: str | None = None,
    ends_at: str | None = None,
    clear_ends_at: bool = False,
    task_queue: str | None = None,
    overlap: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Body for PATCH /schedules/{id}: only the fields to change. Raises when empty."""
    body = _overlay(
        base or {}, name=name, args=args, recurrence=recurrence, timezone=timezone,
        starts_at=starts_at, ends_at=ends_at, task_queue=task_queue, overlap=overlap, note=note,
    )
    if clear_ends_at:
        body["ends_at"] = None
    if not body:
        raise ValueError("nothing to change: give at least one field to update")
    return body


def schedule_path(schedule_id: str, *suffix: str) -> str:
    """'/schedules/<id>[/suffix…]' with the id percent-encoded."""
    return "/".join(["/schedules", urllib.parse.quote(schedule_id, safe=""), *suffix])


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #

@dataclass
class ApiError(Exception):
    """The service answered with an HTTP error; ``body`` is its JSON error body."""

    status: int
    error: str
    message: str
    body: dict[str, Any]

    def __str__(self) -> str:
        return f"HTTP {self.status} {self.error}: {self.message}"


class ServiceUnreachable(Exception):
    """No HTTP answer at all (service not running, wrong URL)."""


def request(
    base_url: str,
    method: str,
    path: str,
    *,
    query: dict[str, Any] | None = None,
    body: Any = None,
    timeout: float = 15.0,
) -> tuple[int, Any]:
    """Send one JSON request; return (status, parsed JSON or None). Raises ApiError on HTTP
    errors and ServiceUnreachable when nothing answers."""
    url = base_url.rstrip("/") + path
    q = {k: (str(v).lower() if isinstance(v, bool) else v)
         for k, v in (query or {}).items() if v is not None}
    if q:
        url += "?" + urllib.parse.urlencode(q)
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"content-type": "application/json",
                                          "accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as err:
        raw = err.read()
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"message": raw.decode("utf-8", "replace")}
        if err.code == 422 and "detail" in payload:  # FastAPI validation error
            msgs = "; ".join(
                f"{'.'.join(str(p) for p in d.get('loc', [])[1:])}: {d.get('msg')}"
                for d in payload["detail"]
            ) if isinstance(payload["detail"], list) else str(payload["detail"])
            raise ApiError(422, "validation", msgs, payload) from None
        raise ApiError(err.code, payload.get("error", "http_error"),
                       payload.get("message", err.reason), payload) from None
    except (urllib.error.URLError, ConnectionError, TimeoutError) as err:
        reason = getattr(err, "reason", err)
        raise ServiceUnreachable(f"no answer from {base_url}: {reason}") from None


# --------------------------------------------------------------------------- #
# Formatting (human output; --json bypasses all of this)
# --------------------------------------------------------------------------- #

def fmt_time(value: str | None) -> str:
    """'2026-12-08T07:00:00Z' -> '2026-12-08 07:00Z'; None -> '—'."""
    if not value:
        return "—"
    m = re.match(r"^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})?$",
                 value)
    if not m:
        return value
    tz = m.group(3) or ""
    return f"{m.group(1)} {m.group(2)}{'Z' if tz in ('Z', '+00:00') else tz}"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return "(none)"
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    line = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip()  # noqa: E731
    return "\n".join([line(headers), line(["-" * w for w in widths]), *map(line, rows)])


def _state(view: dict[str, Any]) -> str:
    if view.get("deleted"):
        return "deleted"
    return "active" if view.get("active") else "inactive"


def format_view(view: dict[str, Any]) -> str:
    """One schedule as aligned 'key: value' lines."""
    rows = [
        ("id", view.get("id")),
        ("name", view.get("name")),
        ("state", _state(view)),
        ("when", view.get("summary")),
        ("next run", fmt_time(view.get("next_run"))),
        ("last run", fmt_time(view.get("last_run"))),
        ("workflow", f"{view.get('workflow')} on task queue {view.get('task_queue')}"),
    ]
    if view.get("remaining_runs") is not None:
        rows.append(("remaining runs", view["remaining_runs"]))
    if view.get("note"):
        rows.append(("note", view["note"]))
    if view.get("deleted"):
        rows += [("original id", view.get("original_id")),
                 ("deleted at", fmt_time(view.get("deleted_at")))]
    if not view.get("managed", True):
        rows.append(("managed", "no (created outside the scheduler)"))
    width = max(len(k) for k, _ in rows)
    return "\n".join(f"{k.ljust(width)} : {v}" for k, v in rows)


def format_list(views: list[dict[str, Any]]) -> str:
    """Schedules as a table: ID, NAME, STATE, WHEN, NEXT RUN."""
    rows = [[v["id"], v["name"], _state(v), v.get("summary", ""), fmt_time(v.get("next_run"))]
            for v in views]
    return _table(["ID", "NAME", "STATE", "WHEN", "NEXT RUN"], rows)


def format_executions(report: dict[str, Any]) -> str:
    """Execution report: header (schedule, next run, upcoming) + runs table, newest first."""
    view = report["schedule"]
    upcoming = report.get("upcoming") or []
    head = [
        f"{view['name']} ({view['id']}) — {_state(view)} — {view.get('summary', '')}",
        f"next run : {fmt_time(report.get('next_run'))}",
    ]
    if len(upcoming) > 1:
        head.append("upcoming : " + ", ".join(fmt_time(t) for t in upcoming))
    rows = [[e["status"], fmt_time(e.get("scheduled_at")), fmt_time(e.get("started_at")),
             fmt_time(e.get("closed_at")), e["workflow_id"]]
            for e in report.get("executions", [])]
    table = _table(["STATUS", "SCHEDULED", "STARTED", "CLOSED", "WORKFLOW ID"], rows)
    return "\n".join(head) + "\n\n" + table


def format_overview(reports: list[dict[str, Any]]) -> str:
    """One line per schedule: last run status/time and next run."""
    rows = []
    for r in reports:
        v, runs = r["schedule"], r.get("executions") or []
        last = runs[0] if runs else None
        rows.append([v["id"], v["name"], last["status"] if last else "—",
                     fmt_time((last or {}).get("started_at")), fmt_time(r.get("next_run"))])
    return _table(["ID", "NAME", "LAST STATUS", "LAST RUN", "NEXT RUN"], rows)
