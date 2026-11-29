"""SchedulerClient — spec 005 FR-2/6/7. One method per schedule API operation (spec 004)."""

from __future__ import annotations

import os
import urllib.parse
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from scheduler_client.errors import (
    ERROR_TYPES,
    ConflictError,
    InvalidRequestError,
    SchedulerError,
)
from scheduler_client.models import ExecutionReport, Schedule
from scheduler_client.recurrence import Recurrence
from scheduler_client.transport import Request, Response, Transport, UrllibTransport

DEFAULT_URL = "http://localhost:8000"
STATUSES = ("active", "inactive", "all")
OVERLAPS = ("skip", "buffer_one", "buffer_all", "cancel_other", "terminate_other", "allow_all")
UPDATABLE = ("name", "recurrence", "timezone", "starts_at", "ends_at", "args", "task_queue",
             "overlap", "note")
DateLike = Union[str, datetime]


class SchedulerClient:
    """Client for the scheduler service's schedule API.

    >>> from scheduler_client import SchedulerClient, recurrence as r
    >>> c = SchedulerClient()                                  # $SCHEDULER_API_URL or :8000
    >>> s = c.create(name="Weekly report", workflow="ReportWorkflow", task_queue="reports",
    ...              recurrence=r.weekly("mon,wed", "09:30"), timezone="Europe/Paris")
    >>> s.id, s.next_run
    ('weekly-report', datetime.datetime(2026, 11, 30, 8, 30, tzinfo=datetime.timezone.utc))

    Errors raise subclasses of :class:`~scheduler_client.errors.SchedulerError`.
    """

    def __init__(self, base_url: Optional[str] = None, *, timeout: float = 15.0,
                 transport: Optional[Transport] = None) -> None:
        self.base_url = (base_url or os.environ.get("SCHEDULER_API_URL") or DEFAULT_URL).rstrip("/")
        self.transport = transport or UrllibTransport(timeout=timeout)

    # ------------------------------------------------------------------ read
    def health(self) -> Dict[str, Any]:
        """``{"status": "ok", "version": …}`` when the service is up."""
        return self._call("GET", "/health")

    def list(self, status: str = "active") -> List[Schedule]:
        """Schedules: ``active`` (default), ``inactive`` or ``all``; never soft-deleted ones."""
        if status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        return [Schedule.from_json(d) for d in self._call("GET", "/schedules", {"status": status})]

    def list_deleted(self) -> List[Schedule]:
        """Soft-deleted schedules (``DELETED-<id>``), newest deletion first."""
        return [Schedule.from_json(d) for d in self._call("GET", "/schedules/deleted")]

    def get(self, schedule_id: str) -> Schedule:
        """One schedule by id (soft-deleted ones too)."""
        return Schedule.from_json(self._call("GET", _path(schedule_id)))

    # ------------------------------------------------------------------ create / update
    def create(
        self,
        *,
        name: str,
        workflow: str,
        task_queue: str,
        recurrence: Recurrence,
        schedule_id: Optional[str] = None,
        args: Optional[List[Any]] = None,
        timezone: Optional[str] = None,
        starts_at: Optional[DateLike] = None,
        ends_at: Optional[DateLike] = None,
        max_runs: Optional[int] = None,
        overlap: Optional[str] = None,
        active: bool = True,
        note: Optional[str] = None,
        force: bool = False,
    ) -> Schedule:
        """Create a schedule. The id is derived from ``name`` unless ``schedule_id`` is given.
        Raises :class:`ConflictError` when a similar schedule exists, unless ``force``."""
        if overlap is not None and overlap not in OVERLAPS:
            raise ValueError(f"overlap must be one of {OVERLAPS}")
        body: Dict[str, Any] = {"name": name, "workflow": workflow, "task_queue": task_queue,
                                "recurrence": recurrence}
        optional = {"id": schedule_id, "args": args, "timezone": timezone,
                    "starts_at": _iso(starts_at), "ends_at": _iso(ends_at),
                    "max_runs": max_runs, "overlap": overlap, "note": note}
        body.update({k: v for k, v in optional.items() if v is not None})
        if not active:
            body["active"] = False
        return Schedule.from_json(
            self._call("POST", "/schedules", {"force": "true"} if force else {}, body))

    def update(self, schedule_id: str, *, force: bool = False, **changes: Any) -> Schedule:
        """Modify only the given fields: ``name``, ``recurrence``, ``timezone``, ``starts_at``,
        ``ends_at`` (None removes the bound), ``args``, ``task_queue``, ``overlap``, ``note``."""
        unknown = set(changes) - set(UPDATABLE)
        if unknown:
            raise ValueError(f"cannot update {sorted(unknown)}; updatable: {UPDATABLE}")
        if not changes:
            raise ValueError("nothing to update")
        body = {k: (_iso(v) if k in ("starts_at", "ends_at") else v) for k, v in changes.items()}
        return Schedule.from_json(
            self._call("PATCH", _path(schedule_id), {"force": "true"} if force else {}, body))

    # ------------------------------------------------------------------ lifecycle
    def activate(self, schedule_id: str) -> Schedule:
        """Resume future runs (runs missed while inactive are not replayed)."""
        return Schedule.from_json(self._call("POST", _path(schedule_id, "activate")))

    def deactivate(self, schedule_id: str) -> Schedule:
        """Stop future runs; runs already started keep going."""
        return Schedule.from_json(self._call("POST", _path(schedule_id, "deactivate")))

    def set_active(self, schedule_id: str, active: bool) -> Schedule:
        """Force the active state: activate (True) or deactivate (False)."""
        return Schedule.from_json(
            self._call("PUT", _path(schedule_id, "active"), body={"active": bool(active)}))

    def run_now(self, schedule_id: str) -> Dict[str, Any]:
        """Start one run immediately (inactive schedules too, not deleted ones)."""
        return self._call("POST", _path(schedule_id, "run"))

    def soft_delete(self, schedule_id: str, reason: Optional[str] = None) -> Schedule:
        """Soft delete → returns the ``DELETED-<id>`` copy (restorable, history kept)."""
        q = {"reason": reason} if reason else {}
        return Schedule.from_json(self._call("DELETE", _path(schedule_id), q))

    def restore(self, schedule_id: str, active: Optional[bool] = None) -> Schedule:
        """Restore by ``DELETED-<id>`` or original id; ``active=None`` = state when deleted."""
        q = {} if active is None else {"active": "true" if active else "false"}
        return Schedule.from_json(self._call("POST", _path(schedule_id, "restore"), q))

    # ------------------------------------------------------------------ executions
    def executions(self, schedule_id: str, *, limit: int = 20, upcoming: int = 5) -> ExecutionReport:
        """Recent runs (newest first) and upcoming run times of one schedule."""
        q = {"limit": str(limit), "upcoming": str(upcoming)}
        return ExecutionReport.from_json(self._call("GET", _path(schedule_id, "executions"), q))

    def overview(self, status: str = "active", *, limit: int = 5,
                 upcoming: int = 1) -> List[ExecutionReport]:
        """:meth:`executions` for every schedule :meth:`list` returns with ``status``."""
        q = {"status": status, "limit": str(limit), "upcoming": str(upcoming)}
        return [ExecutionReport.from_json(d) for d in self._call("GET", "/executions", q)]

    # ------------------------------------------------------------------ plumbing
    def _call(self, method: str, path: str, query: Optional[Dict[str, str]] = None,
              body: Any = None) -> Any:
        resp = self.transport.send(Request(method, self.base_url + path, dict(query or {}), body))
        if resp.status >= 400:
            raise _error(resp)
        return resp.data


def _path(schedule_id: str, *suffix: str) -> str:
    if not schedule_id:
        raise ValueError("schedule id is required")
    return "/".join(["/schedules", urllib.parse.quote(schedule_id, safe=""), *suffix])


def _iso(value: Optional[DateLike]) -> Optional[str]:
    return value.isoformat() if isinstance(value, datetime) else value


def _error(resp: Response) -> SchedulerError:
    """Map an HTTP error response to its typed error (spec 005 FR-5)."""
    data = resp.data if isinstance(resp.data, dict) else {}
    if resp.status == 422 and "detail" in data:  # FastAPI request validation
        detail = data["detail"]
        errors = ([(".".join(str(p) for p in d.get("loc", [])[1:]), d.get("msg", ""))
                   for d in detail] if isinstance(detail, list) else [("", str(detail))])
        msg = "; ".join(f"{f}: {m}" if f else m for f, m in errors)
        return InvalidRequestError(msg, status=422, body=data, errors=errors)
    code = data.get("error") or "http_error"
    message = data.get("message") or f"HTTP {resp.status}"
    cls = ERROR_TYPES.get(code, SchedulerError)
    if cls is ConflictError:
        return ConflictError(message, status=resp.status, code=code, body=data,
                             conflicts=[Schedule.from_json(c) for c in data.get("conflicts") or []])
    return cls(message, status=resp.status, code=code, body=data)
