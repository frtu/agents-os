"""Client errors — spec 005 FR-5. One type per API error code (spec 004 FR-9)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    from scheduler_client.models import Schedule


class SchedulerError(Exception):
    """Base error: ``status`` (HTTP, None when nothing answered), ``code``, ``message``,
    ``body`` (the raw error JSON)."""

    code = "error"

    def __init__(self, message: str, *, status: Optional[int] = None,
                 code: Optional[str] = None, body: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code or type(self).code
        self.body = body or {}

    def __str__(self) -> str:
        where = f"HTTP {self.status} " if self.status else ""
        return f"{where}{self.code}: {self.message}"


class ServiceUnreachableError(SchedulerError):
    """No HTTP answer at all: the service is not running or the URL is wrong."""

    code = "service_unreachable"


class NotFoundError(SchedulerError):
    code = "not_found"


class ConflictError(SchedulerError):
    """A similar schedule exists, the id is taken, or a restore is blocked.
    ``conflicts`` lists the schedules in the way."""

    code = "conflict"

    def __init__(self, message: str, *, conflicts: "Optional[List[Schedule]]" = None,
                 **kw: Any) -> None:
        super().__init__(message, **kw)
        self.conflicts = conflicts or []


class DeletedError(SchedulerError):
    """The schedule is soft-deleted: restore it before running, toggling or modifying it."""

    code = "deleted"


class RejectedError(SchedulerError):
    """The schedule manager refused the operation (e.g. schedule not created by it)."""

    code = "rejected"


class InvalidRequestError(SchedulerError):
    """Request validation failed (HTTP 422). ``errors`` = [(field, message), …]."""

    code = "validation"

    def __init__(self, message: str, *, errors: Optional[List[tuple]] = None, **kw: Any) -> None:
        super().__init__(message, **kw)
        self.errors = errors or []


class TemporalUnavailableError(SchedulerError):
    """The service is up but Temporal is unreachable (503) or failing (502)."""

    code = "temporal_unavailable"


ERROR_TYPES = {
    "not_found": NotFoundError,
    "conflict": ConflictError,
    "deleted": DeletedError,
    "rejected": RejectedError,
    "validation": InvalidRequestError,
    "temporal_unavailable": TemporalUnavailableError,
    "temporal_error": TemporalUnavailableError,
}
