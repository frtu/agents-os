"""Schedule controller — spec 004 (``specs/004-schedule-api/spec.md``).

REST surface over :class:`app.schedule_manager.ScheduleManager` (spec 003), mounted by
``app/api.py`` and usable from Swagger UI at ``/api``:

=======  ====================================  =============================================
GET      /schedules?status=active|inactive|all  list (soft-deleted never included)    FR-2
GET      /schedules/deleted                    list soft-deleted                       FR-2
GET      /schedules/{id}                       get one (soft-deleted included)         FR-2
POST     /schedules?force=false                create (201)                            FR-3
PATCH    /schedules/{id}?force=false           modify given fields                     FR-4
POST     /schedules/{id}/activate              activate                                FR-5
POST     /schedules/{id}/deactivate            deactivate                              FR-5
PUT      /schedules/{id}/active                set active state ``{"active": bool}``   FR-5
POST     /schedules/{id}/run                   run now (202)                           FR-6
DELETE   /schedules/{id}?reason=…              soft delete → ``DELETED-<id>``          FR-7
POST     /schedules/{id}/restore?active=…      restore                                 FR-7
GET      /schedules/{id}/executions            recent runs + upcoming + next_run       FR-8
GET      /executions?status=…                  execution overview                      FR-8
=======  ====================================  =============================================

Errors (FR-9) share one body, :class:`ErrorBody`: 404 ``not_found``, 409 ``conflict`` (with
``conflicts``), 409 ``deleted``, 400 ``rejected``, 503 ``temporal_unavailable``,
502 ``temporal_error``; 422 is FastAPI's validation error.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, FastAPI, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from temporalio.service import RPCError, RPCStatusCode

from app.schedule_manager import (
    ScheduleConflictError,
    ScheduleDeletedError,
    ScheduleManager,
    ScheduleManagerError,
    ScheduleNotFoundError,
)
from app.schedule_models import (
    ExecutionReport,
    ScheduleChanges,
    ScheduleFilter,
    ScheduleRequest,
    ScheduleView,
)


# ------------------------------------------------------------------ API-only models
class ErrorBody(BaseModel):
    """Error response (spec 004 FR-9)."""

    error: str = Field(examples=["conflict"])
    message: str
    conflicts: list[ScheduleView] = Field(default_factory=list)


class ActiveState(BaseModel):
    active: bool


class RunAccepted(BaseModel):
    schedule_id: str
    status: str = "triggered"


# ------------------------------------------------------------------ manager provider (FR-10)
class TemporalUnavailableError(Exception):
    """Temporal could not be reached; answered as 503."""


class ManagerProvider:
    """Connects to Temporal on first use, not at startup, so the service and ``/health`` stay
    up while Temporal is down. A failed connect is retried on the next call (spec 004 FR-10).
    Tests swap the manager via ``app.dependency_overrides[get_manager]``."""

    def __init__(self, factory: Callable[[], Awaitable[ScheduleManager]] = ScheduleManager.connect):
        self._factory = factory
        self._manager: ScheduleManager | None = None

    async def __call__(self) -> ScheduleManager:
        if self._manager is None:
            try:
                self._manager = await self._factory()
            except Exception as err:  # SDK raises RuntimeError on connect failure
                raise TemporalUnavailableError(str(err)) from err
        return self._manager


get_manager = ManagerProvider()
Manager = Annotated[ScheduleManager, Depends(get_manager)]

_ERRORS: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorBody, "description": "Schedule not found"},
    409: {"model": ErrorBody, "description": "Conflict, or schedule is soft-deleted"},
    503: {"model": ErrorBody, "description": "Temporal unreachable"},
}


# ------------------------------------------------------------------ Swagger examples (FR-3)
CREATE_EXAMPLES: dict[str, dict[str, Any]] = {
    "weekly": {
        "summary": "Weekly on Mon & Wed at 09:30 (Paris)",
        "value": {
            "name": "Weekly report",
            "workflow": "ReportWorkflow",
            "task_queue": "reports",
            "args": ["eu-west"],
            "recurrence": {"kind": "weekly", "days": ["mon", "wed"], "at": "09:30"},
            "timezone": "Europe/Paris",
            "note": "Sent to the finance channel",
        },
    },
    "monthly_weekday": {
        "summary": "Monthly on the 2nd Tuesday at 08:00",
        "value": {
            "name": "Board pack",
            "workflow": "BoardPackWorkflow",
            "task_queue": "reports",
            "recurrence": {"kind": "monthly_weekday", "week": 2, "weekday": "tue", "at": "08:00"},
            "timezone": "Europe/Paris",
        },
    },
    "monthly_day": {
        "summary": "Monthly on day 1 at 06:00, max 12 runs",
        "value": {
            "name": "Month-end close",
            "workflow": "CloseWorkflow",
            "task_queue": "finance",
            "recurrence": {"kind": "monthly", "day": 1, "at": "06:00"},
            "max_runs": 12,
        },
    },
    "weekdays": {
        "summary": "Every weekday (Mon–Fri) at 07:00, created inactive",
        "value": {
            "name": "Morning digest",
            "workflow": "DigestWorkflow",
            "task_queue": "digest",
            "recurrence": {"kind": "daily", "at": "07:00", "weekdays_only": True},
            "timezone": "America/New_York",
            "active": False,
        },
    },
    "interval": {
        "summary": "Every 15 minutes, overlapping runs skipped",
        "value": {
            "name": "Sync inbox",
            "workflow": "SyncWorkflow",
            "task_queue": "sync",
            "recurrence": {"kind": "interval", "every": "PT15M"},
            "overlap": "skip",
        },
    },
    "yearly": {
        "summary": "Annually on Mar 1 at 00:00",
        "value": {
            "name": "Licence renewal",
            "workflow": "RenewWorkflow",
            "task_queue": "ops",
            "recurrence": {"kind": "yearly", "month": 3, "day": 1, "at": "00:00"},
        },
    },
    "once": {
        "summary": "Once, on a given date and time",
        "value": {
            "name": "Migration dry-run",
            "workflow": "MigrateWorkflow",
            "task_queue": "ops",
            "recurrence": {"kind": "once", "at": "2027-01-05T10:00:00"},
            "timezone": "Europe/Paris",
        },
    },
    "cron": {
        "summary": "Raw cron fallback (09:00 on weekdays)",
        "value": {
            "name": "Cron fallback",
            "workflow": "ReportWorkflow",
            "task_queue": "reports",
            "recurrence": {"kind": "cron", "expression": "0 9 * * 1-5"},
            "timezone": "UTC",
        },
    },
}

UPDATE_EXAMPLES: dict[str, dict[str, Any]] = {
    "rename": {"summary": "Rename only", "value": {"name": "Weekly report (EU)"}},
    "recurrence": {
        "summary": "Change the recurrence",
        "value": {"recurrence": {"kind": "weekly", "days": ["fri"], "at": "16:00"}},
    },
    "args_queue": {
        "summary": "New workflow args and task queue",
        "value": {"args": ["us-east"], "task_queue": "reports-v2"},
    },
    "clear_end": {"summary": "Remove the end bound", "value": {"ends_at": None}},
}

ScheduleId = Annotated[str, "schedule id (soft-deleted ids start with DELETED-)"]
Force = Annotated[
    bool,
    Query(description="Create / modify even if a similar schedule exists (same name, or same "
                      "workflow and trigger)."),
]


# ------------------------------------------------------------------ routes
router = APIRouter(prefix="/schedules", responses=_ERRORS)


@router.get("", tags=["schedules"], summary="List schedules", response_model=list[ScheduleView])
async def list_schedules(
    mgr: Manager,
    status_filter: Annotated[
        ScheduleFilter,
        Query(alias="status", description="active (default), inactive or all — "
                                          "soft-deleted are never listed here"),
    ] = ScheduleFilter.ACTIVE,
) -> list[ScheduleView]:
    """spec 004 FR-2 → ScheduleManager.list."""
    return await mgr.list(status_filter)


@router.get(
    "/deleted", tags=["soft delete"], summary="List soft-deleted schedules",
    response_model=list[ScheduleView],
)
async def list_deleted(mgr: Manager) -> list[ScheduleView]:
    """spec 004 FR-2 → ScheduleManager.list_deleted (newest deletion first)."""
    return await mgr.list_deleted()


@router.get("/{schedule_id}", tags=["schedules"], summary="Get one schedule",
            response_model=ScheduleView)
async def get_schedule(schedule_id: ScheduleId, mgr: Manager) -> ScheduleView:
    """spec 004 FR-2 → ScheduleManager.get (soft-deleted included)."""
    return await mgr.get(schedule_id)


@router.post(
    "", tags=["schedules"], summary="Create a schedule", status_code=status.HTTP_201_CREATED,
    response_model=ScheduleView,
)
async def create_schedule(
    mgr: Manager,
    request: Annotated[ScheduleRequest, Body(openapi_examples=CREATE_EXAMPLES)],
    force: Force = False,
) -> ScheduleView:
    """spec 004 FR-3 → ScheduleManager.create.

    Without `id`, the id is derived from `name` ("Weekly report" → `weekly-report`). A schedule
    with the same name, or the same workflow + recurrence + time zone, blocks creation (409)
    unless `force=true`. An existing explicit `id` is always 409 — use PATCH instead.
    """
    return await mgr.create(request, force=force)


@router.patch("/{schedule_id}", tags=["schedules"], summary="Modify a schedule",
              response_model=ScheduleView)
async def update_schedule(
    schedule_id: ScheduleId,
    mgr: Manager,
    changes: Annotated[ScheduleChanges, Body(openapi_examples=UPDATE_EXAMPLES)],
    force: Force = False,
) -> ScheduleView:
    """spec 004 FR-4 → ScheduleManager.update. Only the fields present in the body change."""
    return await mgr.update(schedule_id, changes, force=force)


@router.post("/{schedule_id}/activate", tags=["lifecycle"], summary="Activate",
             response_model=ScheduleView)
async def activate(schedule_id: ScheduleId, mgr: Manager) -> ScheduleView:
    """spec 004 FR-5 → ScheduleManager.activate."""
    return await mgr.activate(schedule_id)


@router.post("/{schedule_id}/deactivate", tags=["lifecycle"], summary="Deactivate",
             response_model=ScheduleView)
async def deactivate(schedule_id: ScheduleId, mgr: Manager) -> ScheduleView:
    """spec 004 FR-5 → ScheduleManager.deactivate. Runs already started keep running."""
    return await mgr.deactivate(schedule_id)


@router.put("/{schedule_id}/active", tags=["lifecycle"], summary="Set the active state",
            response_model=ScheduleView)
async def set_active(schedule_id: ScheduleId, body: ActiveState, mgr: Manager) -> ScheduleView:
    """spec 004 FR-5 → ScheduleManager.set_active."""
    return await mgr.set_active(schedule_id, body.active)


@router.post(
    "/{schedule_id}/run", tags=["lifecycle"], summary="Run now",
    status_code=status.HTTP_202_ACCEPTED, response_model=RunAccepted,
)
async def run_now(schedule_id: ScheduleId, mgr: Manager) -> RunAccepted:
    """spec 004 FR-6 → ScheduleManager.run_now (works on inactive, not on deleted schedules)."""
    await mgr.run_now(schedule_id)
    return RunAccepted(schedule_id=schedule_id)


@router.delete("/{schedule_id}", tags=["soft delete"], summary="Soft delete",
               response_model=ScheduleView)
async def soft_delete(
    schedule_id: ScheduleId,
    mgr: Manager,
    reason: Annotated[str | None, Query(max_length=500)] = None,
) -> ScheduleView:
    """spec 004 FR-7 → ScheduleManager.soft_delete. Returns the `DELETED-<id>` copy; it stays
    restorable and its executions stay readable. There is no hard delete over HTTP."""
    return await mgr.soft_delete(schedule_id, reason=reason)


@router.post("/{schedule_id}/restore", tags=["soft delete"], summary="Restore",
             response_model=ScheduleView)
async def restore(
    schedule_id: ScheduleId,
    mgr: Manager,
    active: Annotated[
        bool | None, Query(description="Omit to restore the state it had when deleted")
    ] = None,
) -> ScheduleView:
    """spec 004 FR-7 → ScheduleManager.restore, by `DELETED-…` id or by original id."""
    return await mgr.restore(schedule_id, active=active)


@router.get("/{schedule_id}/executions", tags=["executions"], summary="Executions of a schedule",
            response_model=ExecutionReport)
async def executions(
    schedule_id: ScheduleId,
    mgr: Manager,
    limit: Annotated[int, Query(ge=1, le=500)] = 20,
    upcoming: Annotated[int, Query(ge=0, le=50)] = 5,
) -> ExecutionReport:
    """spec 004 FR-8 → ScheduleManager.executions (works on soft-deleted schedules)."""
    return await mgr.executions(schedule_id, limit=limit, upcoming=upcoming)


executions_router = APIRouter(prefix="/executions", responses=_ERRORS)


@executions_router.get("", tags=["executions"], summary="Executions overview",
                       response_model=list[ExecutionReport])
async def executions_overview(
    mgr: Manager,
    status_filter: Annotated[ScheduleFilter, Query(alias="status")] = ScheduleFilter.ACTIVE,
    limit: Annotated[int, Query(ge=1, le=100)] = 5,
    upcoming: Annotated[int, Query(ge=0, le=20)] = 1,
) -> list[ExecutionReport]:
    """spec 004 FR-8 → ScheduleManager.executions_overview."""
    return await mgr.executions_overview(status_filter, limit=limit, upcoming=upcoming)


# ------------------------------------------------------------------ errors (FR-9)
def _error(code: int, error: str, message: str, conflicts: list[ScheduleView] = ()) -> JSONResponse:
    body = ErrorBody(error=error, message=message, conflicts=list(conflicts))
    return JSONResponse(status_code=code, content=body.model_dump(mode="json"))


def install(app: FastAPI) -> None:
    """Mount the schedule routes and their error mapping on ``app``."""
    app.include_router(router)
    app.include_router(executions_router)

    @app.exception_handler(ScheduleNotFoundError)
    async def _not_found(_: Request, exc: ScheduleNotFoundError) -> JSONResponse:
        return _error(404, "not_found", str(exc))

    @app.exception_handler(ScheduleConflictError)
    async def _conflict(_: Request, exc: ScheduleConflictError) -> JSONResponse:
        return _error(409, "conflict", str(exc), exc.conflicts)

    @app.exception_handler(ScheduleDeletedError)
    async def _deleted(_: Request, exc: ScheduleDeletedError) -> JSONResponse:
        return _error(409, "deleted", str(exc))

    @app.exception_handler(ScheduleManagerError)
    async def _rejected(_: Request, exc: ScheduleManagerError) -> JSONResponse:
        return _error(400, "rejected", str(exc))

    @app.exception_handler(TemporalUnavailableError)
    async def _unavailable(_: Request, exc: TemporalUnavailableError) -> JSONResponse:
        return _error(503, "temporal_unavailable", f"Temporal is unreachable: {exc}")

    @app.exception_handler(RPCError)
    async def _rpc(_: Request, exc: RPCError) -> JSONResponse:
        if exc.status in (RPCStatusCode.UNAVAILABLE, RPCStatusCode.DEADLINE_EXCEEDED):
            return _error(503, "temporal_unavailable", str(exc))
        return _error(502, "temporal_error", f"{exc.status.name}: {exc}")
