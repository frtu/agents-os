"""scheduler_client — Python client SDK for the scheduler's schedule API (spec 005).

Standard library only (Python ≥ 3.9); it never imports the service (``app``), so tools such
as the ``scheduler-management`` agent skill can import it without installing the server's
dependencies::

    from scheduler_client import SchedulerClient, ConflictError, recurrence as r

    client = SchedulerClient("http://localhost:8000")   # default: $SCHEDULER_API_URL or :8000
    try:
        s = client.create(name="Board pack", workflow="BoardPackWorkflow", task_queue="reports",
                          recurrence=r.monthly_weekday(2, "tue", "08:00"),
                          timezone="Europe/Paris")
    except ConflictError as err:
        print("already exists:", [c.id for c in err.conflicts])
    report = client.executions("board-pack")
    print(report.next_run, [e.status for e in report.executions])

Modules: ``client`` (SchedulerClient), ``models`` (Schedule, Execution, ExecutionReport),
``recurrence`` (builders), ``errors`` (typed errors), ``transport`` (pluggable HTTP: dry runs,
tests).
"""

from scheduler_client import recurrence
from scheduler_client.client import DEFAULT_URL, OVERLAPS, STATUSES, SchedulerClient
from scheduler_client.errors import (
    ConflictError,
    DeletedError,
    InvalidRequestError,
    NotFoundError,
    RejectedError,
    SchedulerError,
    ServiceUnreachableError,
    TemporalUnavailableError,
)
from scheduler_client.models import Execution, ExecutionReport, Schedule, parse_time
from scheduler_client.transport import (
    DryRun,
    RecordingTransport,
    Request,
    Response,
    Transport,
    UrllibTransport,
)

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_URL", "OVERLAPS", "STATUSES",
    "SchedulerClient", "recurrence",
    "Schedule", "Execution", "ExecutionReport", "parse_time",
    "SchedulerError", "ServiceUnreachableError", "NotFoundError", "ConflictError",
    "DeletedError", "RejectedError", "InvalidRequestError", "TemporalUnavailableError",
    "Transport", "UrllibTransport", "RecordingTransport", "DryRun", "Request", "Response",
]
