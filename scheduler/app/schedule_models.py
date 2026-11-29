"""Pydantic models for the high-level schedule manager — spec 003 (``specs/003-schedule-manager``).

Recurrences mirror what a calendar invite offers (Google Calendar "Does not repeat / Daily /
Every weekday / Weekly on … / Monthly on day N / Monthly on the 2nd Tuesday / Annually"), plus a
fixed interval and a raw cron fallback. Each one turns itself into a Temporal ``ScheduleSpec``
(https://docs.temporal.io/schedule#spec) and into a sentence for humans.

Example::

    from datetime import time
    from app.schedule_models import ScheduleRequest, Weekly, Weekday

    req = ScheduleRequest(
        name="Weekly report",
        workflow="ReportWorkflow",
        task_queue="reports",
        recurrence=Weekly(days=[Weekday.MON, Weekday.WED], at=time(9, 30)),
        timezone="Europe/Paris",
    )
    req.recurrence.describe(req.timezone)   # 'Weekly on Mon, Wed at 09:30 (Europe/Paris)'

JSON works too: ``{"kind": "weekly", "days": ["mon", "wed"], "at": "09:30"}``.
"""

from __future__ import annotations

import calendar as _cal
import re
from datetime import UTC, datetime, time, timedelta
from enum import StrEnum
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    computed_field,
    field_validator,
    model_validator,
)
from temporalio.client import (
    ScheduleCalendarSpec,
    ScheduleIntervalSpec,
    ScheduleOverlapPolicy,
    ScheduleRange,
    ScheduleSpec,
)

DELETED_PREFIX = "DELETED-"
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")


# --------------------------------------------------------------------------------------------
# Enums
# --------------------------------------------------------------------------------------------
class Weekday(StrEnum):
    """Day of week. Accepts ``"mon"``, ``"Monday"``, ``"MON"`` … (spec 003 FR-2)."""

    MON = "mon"
    TUE = "tue"
    WED = "wed"
    THU = "thu"
    FRI = "fri"
    SAT = "sat"
    SUN = "sun"

    @classmethod
    def _missing_(cls, value: object) -> Weekday | None:
        if isinstance(value, str) and len(value) >= 3:
            return cls.__members__.get(value[:3].upper())
        return None

    @property
    def temporal(self) -> int:
        """Temporal calendar numbering: 0 = Sunday … 6 = Saturday."""
        return (list(Weekday).index(self) + 1) % 7

    @property
    def label(self) -> str:
        return self.value.capitalize()


class Overlap(StrEnum):
    """What to do when a run is due while the previous one still runs.

    https://docs.temporal.io/schedule#overlap-policy — default ``skip``.
    """

    SKIP = "skip"
    BUFFER_ONE = "buffer_one"
    BUFFER_ALL = "buffer_all"
    CANCEL_OTHER = "cancel_other"
    TERMINATE_OTHER = "terminate_other"
    ALLOW_ALL = "allow_all"

    @property
    def temporal(self) -> ScheduleOverlapPolicy:
        return ScheduleOverlapPolicy[self.name]


class ScheduleFilter(StrEnum):
    """READ filter (spec 003 FR-3). Soft-deleted schedules are excluded from all three."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    ALL = "all"


# --------------------------------------------------------------------------------------------
# Recurrences — spec 003 FR-2
# --------------------------------------------------------------------------------------------
class _Recurrence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    def to_spec_fields(self) -> dict[str, Any]:  # pragma: no cover - abstract
        raise NotImplementedError

    def describe(self, timezone: str = "UTC") -> str:  # pragma: no cover - abstract
        raise NotImplementedError


def _r(*values: int) -> list[ScheduleRange]:
    return [ScheduleRange(v) for v in values]


def _cal_at(at: time, **fields: list[ScheduleRange]) -> ScheduleCalendarSpec:
    """Calendar firing at wall-clock ``at``; unspecified date fields mean "every"."""
    return ScheduleCalendarSpec(
        second=_r(at.second),
        minute=_r(at.minute),
        hour=_r(at.hour),
        day_of_month=fields.get("day_of_month", [ScheduleRange(1, 31)]),
        month=fields.get("month", [ScheduleRange(1, 12)]),
        year=fields.get("year", []),
        day_of_week=fields.get("day_of_week", [ScheduleRange(0, 6)]),
    )


def _hm(at: time) -> str:
    return at.strftime("%H:%M:%S" if at.second else "%H:%M")


def _ordinal(n: int) -> str:
    return {1: "1st", 2: "2nd", 3: "3rd"}.get(n, f"{n}th")


class Once(_Recurrence):
    """Does not repeat: a single run at ``at`` (wall clock in the schedule time zone; an aware
    datetime is converted to it). Implemented as a calendar pinned to that year/month/day."""

    kind: Literal["once"] = "once"
    at: datetime

    def _local(self, timezone: str) -> datetime:
        return self.at.astimezone(ZoneInfo(timezone)) if self.at.tzinfo else self.at

    def to_spec_fields(self, timezone: str = "UTC") -> dict[str, Any]:
        at = self._local(timezone)
        cal = _cal_at(
            at.time(), year=_r(at.year), month=_r(at.month), day_of_month=_r(at.day)
        )
        return {"calendars": [cal]}

    def describe(self, timezone: str = "UTC") -> str:
        return f"Once on {self._local(timezone):%Y-%m-%d %H:%M} ({timezone})"


class Daily(_Recurrence):
    """Every day at ``at`` — or "Every weekday (Monday to Friday)" with ``weekdays_only``."""

    kind: Literal["daily"] = "daily"
    at: time
    weekdays_only: bool = False

    def to_spec_fields(self, timezone: str = "UTC") -> dict[str, Any]:
        dow = [ScheduleRange(1, 5)] if self.weekdays_only else [ScheduleRange(0, 6)]
        return {"calendars": [_cal_at(self.at, day_of_week=dow)]}

    def describe(self, timezone: str = "UTC") -> str:
        what = "Every weekday (Mon–Fri)" if self.weekdays_only else "Daily"
        return f"{what} at {_hm(self.at)} ({timezone})"


class Weekly(_Recurrence):
    """Weekly on the given weekdays at ``at`` ("Weekly on Monday, Wednesday")."""

    kind: Literal["weekly"] = "weekly"
    days: Annotated[list[Weekday], Field(min_length=1)]
    at: time

    @field_validator("days")
    @classmethod
    def _dedupe_sort(cls, v: list[Weekday]) -> list[Weekday]:
        order = list(Weekday)
        return sorted(set(v), key=order.index)

    def to_spec_fields(self, timezone: str = "UTC") -> dict[str, Any]:
        return {"calendars": [_cal_at(self.at, day_of_week=_r(*(d.temporal for d in self.days)))]}

    def describe(self, timezone: str = "UTC") -> str:
        return f"Weekly on {', '.join(d.label for d in self.days)} at {_hm(self.at)} ({timezone})"


class Monthly(_Recurrence):
    """Monthly on day ``day`` (1–31) at ``at``. Months without that day are skipped
    (e.g. ``day=31`` never fires in April) — use ``MonthlyWeekday`` or cron otherwise."""

    kind: Literal["monthly"] = "monthly"
    day: Annotated[int, Field(ge=1, le=31)]
    at: time

    def to_spec_fields(self, timezone: str = "UTC") -> dict[str, Any]:
        return {"calendars": [_cal_at(self.at, day_of_month=_r(self.day))]}

    def describe(self, timezone: str = "UTC") -> str:
        return f"Monthly on day {self.day} at {_hm(self.at)} ({timezone})"


class MonthlyWeekday(_Recurrence):
    """Monthly on the Nth weekday ("Monthly on the 2nd Tuesday"), N = 1–4.

    Temporal ANDs calendar fields, so "2nd Tuesday" = Tuesday ∧ day 8–14. "Last <weekday>" is
    not expressible by Temporal calendars or cron and is out of scope (spec 003 non-goals).
    """

    kind: Literal["monthly_weekday"] = "monthly_weekday"
    week: Annotated[int, Field(ge=1, le=4)]
    weekday: Weekday
    at: time

    def to_spec_fields(self, timezone: str = "UTC") -> dict[str, Any]:
        first = 7 * (self.week - 1) + 1
        cal = _cal_at(
            self.at,
            day_of_month=[ScheduleRange(first, first + 6)],
            day_of_week=_r(self.weekday.temporal),
        )
        return {"calendars": [cal]}

    def describe(self, timezone: str = "UTC") -> str:
        return (
            f"Monthly on the {_ordinal(self.week)} {self.weekday.label} at {_hm(self.at)} "
            f"({timezone})"
        )


class Yearly(_Recurrence):
    """Annually on ``month``/``day`` at ``at`` (Feb 29 fires only in leap years)."""

    kind: Literal["yearly"] = "yearly"
    month: Annotated[int, Field(ge=1, le=12)]
    day: Annotated[int, Field(ge=1, le=31)]
    at: time

    @model_validator(mode="after")
    def _valid_date(self) -> Yearly:
        if self.day > _cal.monthrange(2024, self.month)[1]:  # 2024 = leap year
            raise ValueError(f"{_cal.month_name[self.month]} has no day {self.day}")
        return self

    def to_spec_fields(self, timezone: str = "UTC") -> dict[str, Any]:
        return {"calendars": [_cal_at(self.at, month=_r(self.month), day_of_month=_r(self.day))]}

    def describe(self, timezone: str = "UTC") -> str:
        return f"Annually on {_cal.month_abbr[self.month]} {self.day} at {_hm(self.at)} ({timezone})"


class Interval(_Recurrence):
    """Every ``every`` (≥ 1 s), aligned to the Unix epoch + ``offset`` — e.g. every 15 minutes.
    Time zone does not apply (https://docs.temporal.io/schedule#spec, phase offset)."""

    kind: Literal["interval"] = "interval"
    every: timedelta
    offset: timedelta | None = None

    @field_validator("every")
    @classmethod
    def _min(cls, v: timedelta) -> timedelta:
        if v < timedelta(seconds=1):
            raise ValueError("interval must be at least 1 second")
        return v

    def to_spec_fields(self, timezone: str = "UTC") -> dict[str, Any]:
        return {"intervals": [ScheduleIntervalSpec(every=self.every, offset=self.offset)]}

    def describe(self, timezone: str = "UTC") -> str:
        secs = int(self.every.total_seconds())
        for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60)):
            if secs % size == 0:
                n = secs // size
                return f"Every {n} {unit}{'s' if n > 1 else ''}"
        return f"Every {secs} seconds"


class Cron(_Recurrence):
    """Fallback: a raw cron expression (``"0 9 * * 1-5"``), evaluated in the schedule time
    zone. Use only when the calendar recurrences above cannot express the rule."""

    kind: Literal["cron"] = "cron"
    expression: Annotated[str, Field(min_length=1)]

    @field_validator("expression")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("cron expression is empty")
        return v

    def to_spec_fields(self, timezone: str = "UTC") -> dict[str, Any]:
        return {"cron_expressions": [self.expression]}

    def describe(self, timezone: str = "UTC") -> str:
        return f"Cron '{self.expression}' ({timezone})"


Recurrence = Annotated[
    Once | Daily | Weekly | Monthly | MonthlyWeekday | Yearly | Interval | Cron,
    Field(discriminator="kind"),
]
RecurrenceAdapter: TypeAdapter[Any] = TypeAdapter(Recurrence)


def build_spec(
    recurrence: Recurrence,
    timezone: str,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
) -> ScheduleSpec:
    """Turn a recurrence into a Temporal ``ScheduleSpec`` (spec 003 FR-2)."""
    return ScheduleSpec(
        **recurrence.to_spec_fields(timezone),
        start_at=starts_at,
        end_at=ends_at,
        time_zone_name=timezone,
    )


# --------------------------------------------------------------------------------------------
# Validators shared by request / changes — spec 003 FR-1
# --------------------------------------------------------------------------------------------
def validate_schedule_id(v: str) -> str:
    if not _ID_RE.match(v):
        raise ValueError(
            "id must be 1-200 chars of letters, digits, '.', '_', '-' and start alphanumeric"
        )
    if v.upper().startswith(DELETED_PREFIX):
        raise ValueError(f"id must not start with the reserved prefix {DELETED_PREFIX!r}")
    return v


def _validate_tz(v: str) -> str:
    try:
        ZoneInfo(v)
    except (ZoneInfoNotFoundError, ValueError) as err:
        raise ValueError(f"unknown time zone {v!r}") from err
    return v


def _aware(v: datetime | None) -> datetime | None:
    if v is not None and (v.tzinfo is None or v.utcoffset() is None):
        raise ValueError("must be timezone-aware")
    return v


def slugify(name: str) -> str:
    """Derive a schedule id from a human name: ``"Weekly Report!"`` → ``weekly-report``."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:200].strip("-")
    if not slug:
        raise ValueError(f"cannot derive an id from name {name!r}; pass an explicit id")
    if slug.upper().startswith(DELETED_PREFIX):
        slug = f"s-{slug}"[:200]
    return slug


# --------------------------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------------------------
class ScheduleRequest(BaseModel):
    """What to create (spec 003 FR-1/FR-4)."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=200)]
    id: str | None = None
    workflow: Annotated[str, Field(min_length=1)]
    task_queue: Annotated[str, Field(min_length=1)]
    args: list[Any] = Field(default_factory=list)
    recurrence: Recurrence
    timezone: str = "UTC"
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    max_runs: Annotated[int, Field(ge=1)] | None = None
    overlap: Overlap = Overlap.SKIP
    active: bool = True
    note: str | None = None

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v

    @field_validator("id")
    @classmethod
    def _id(cls, v: str | None) -> str | None:
        return None if v is None else validate_schedule_id(v)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        return _validate_tz(v)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def _bounds(cls, v: datetime | None) -> datetime | None:
        return _aware(v)

    @model_validator(mode="after")
    def _order(self) -> ScheduleRequest:
        if self.starts_at and self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class ScheduleChanges(BaseModel):
    """What to modify on an existing schedule (spec 003 FR-5). Only the fields you set are
    applied; set ``ends_at=None`` explicitly to remove an end bound."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    recurrence: Recurrence | None = None
    timezone: str | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    args: list[Any] | None = None
    task_queue: Annotated[str, Field(min_length=1)] | None = None
    overlap: Overlap | None = None
    note: str | None = None

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str | None) -> str | None:
        return None if v is None else _validate_tz(v)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def _bounds(cls, v: datetime | None) -> datetime | None:
        return _aware(v)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            raise ValueError("name must not be blank")
        return None if v is None else v.strip()


# --------------------------------------------------------------------------------------------
# Stored metadata (lives in the start-workflow action memo, key ``schedule_manager``)
# --------------------------------------------------------------------------------------------
class DeletionInfo(BaseModel):
    original_id: str
    deleted_at: datetime
    was_active: bool
    reason: str | None = None


class ManagedMeta(BaseModel):
    """What the manager remembers about a schedule beyond Temporal's own fields."""

    v: int = 1
    name: str
    recurrence: Recurrence | None = None  # None: adopted schedule not created by the manager
    timezone: str = "UTC"
    note: str | None = None
    deleted: DeletionInfo | None = None


# --------------------------------------------------------------------------------------------
# Outputs — spec 003 FR-3 / FR-11
# --------------------------------------------------------------------------------------------
class ScheduleView(BaseModel):
    """One schedule as READ returns it."""

    id: str
    name: str
    workflow: str
    task_queue: str
    recurrence: Recurrence | None = None
    summary: str
    timezone: str | None = None
    active: bool
    deleted: bool = False
    original_id: str | None = None
    deleted_at: datetime | None = None
    note: str | None = None
    next_run: datetime | None = None
    last_run: datetime | None = None
    remaining_runs: int | None = None
    managed: bool = True


class ExecutionEntry(BaseModel):
    """One workflow run started by a schedule."""

    workflow_id: str
    run_id: str | None = None
    scheduled_at: datetime | None = None
    started_at: datetime | None = None
    closed_at: datetime | None = None
    status: str


class ExecutionReport(BaseModel):
    """Recent runs (newest first) and upcoming times of one schedule (spec 003 FR-11)."""

    schedule: ScheduleView
    upcoming: list[datetime] = Field(default_factory=list)
    executions: list[ExecutionEntry] = Field(default_factory=list)

    @computed_field  # serialized, so the API / Swagger show it (spec 004 FR-8)
    @property
    def next_run(self) -> datetime | None:
        return self.upcoming[0] if self.upcoming else None


def utcnow() -> datetime:
    return datetime.now(UTC)
