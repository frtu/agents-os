"""Typed results — spec 005 FR-3. Mirror the spec 004 responses; ``raw`` keeps the JSON."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


def parse_time(value: Optional[str]) -> Optional[datetime]:
    """ISO 8601 from the API ('…Z' or '+00:00') -> aware datetime; None stays None."""
    if not value:
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    return datetime.fromisoformat(text)


@dataclass(frozen=True)
class Schedule:
    """One schedule (``ScheduleView`` in the API)."""

    id: str
    name: str
    workflow: str
    task_queue: str
    summary: str
    active: bool
    deleted: bool = False
    timezone: Optional[str] = None
    recurrence: Optional[Dict[str, Any]] = None
    note: Optional[str] = None
    next_run: Optional[datetime] = None
    last_run: Optional[datetime] = None
    remaining_runs: Optional[int] = None
    original_id: Optional[str] = None
    deleted_at: Optional[datetime] = None
    managed: bool = True
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def state(self) -> str:
        """'deleted', 'active' or 'inactive'."""
        if self.deleted:
            return "deleted"
        return "active" if self.active else "inactive"

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "Schedule":
        return cls(
            id=d["id"], name=d["name"], workflow=d.get("workflow", ""),
            task_queue=d.get("task_queue", ""), summary=d.get("summary", ""),
            active=bool(d.get("active")), deleted=bool(d.get("deleted")),
            timezone=d.get("timezone"), recurrence=d.get("recurrence"), note=d.get("note"),
            next_run=parse_time(d.get("next_run")), last_run=parse_time(d.get("last_run")),
            remaining_runs=d.get("remaining_runs"), original_id=d.get("original_id"),
            deleted_at=parse_time(d.get("deleted_at")), managed=d.get("managed", True), raw=d,
        )


@dataclass(frozen=True)
class Execution:
    """One run started by a schedule. ``status``: RUNNING, COMPLETED, FAILED, CANCELED,
    TERMINATED, TIMED_OUT, CONTINUED_AS_NEW or UNKNOWN."""

    workflow_id: str
    status: str
    run_id: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def failed(self) -> bool:
        return self.status in ("FAILED", "TIMED_OUT", "TERMINATED")

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "Execution":
        return cls(
            workflow_id=d["workflow_id"], status=d.get("status", "UNKNOWN"),
            run_id=d.get("run_id"), scheduled_at=parse_time(d.get("scheduled_at")),
            started_at=parse_time(d.get("started_at")), closed_at=parse_time(d.get("closed_at")),
            raw=d,
        )


@dataclass(frozen=True)
class ExecutionReport:
    """Recent runs (newest first) and upcoming run times of one schedule."""

    schedule: Schedule
    upcoming: List[datetime]
    executions: List[Execution]
    raw: Dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def next_run(self) -> Optional[datetime]:
        return self.upcoming[0] if self.upcoming else None

    @property
    def last(self) -> Optional[Execution]:
        return self.executions[0] if self.executions else None

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "ExecutionReport":
        return cls(
            schedule=Schedule.from_json(d["schedule"]),
            upcoming=[t for t in (parse_time(x) for x in d.get("upcoming") or []) if t],
            executions=[Execution.from_json(e) for e in d.get("executions") or []],
            raw=d,
        )
