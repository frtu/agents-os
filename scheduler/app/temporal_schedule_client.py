"""Temporal Schedule utility client — spec 002 (``specs/002-temporal-schedule-client/spec.md``).

A thin, documented wrapper over the Temporal Python SDK Schedule API
(``temporalio.client.Client`` + ``ScheduleHandle``). It covers the full CRUD lifecycle plus the
operational views the raw SDK leaves to you: backfills, an execution log and upcoming runs.

Concepts (read these first):
    * What is a Schedule ............ https://docs.temporal.io/schedule
    * Action (what gets started) .... https://docs.temporal.io/schedule#action
    * Spec (when it fires) .......... https://docs.temporal.io/schedule#spec
    * Pause ......................... https://docs.temporal.io/schedule#pause
    * Overlap policy ................ https://docs.temporal.io/schedule#overlap-policy
    * Catchup window ................ https://docs.temporal.io/schedule#catchup-window
    * Pause-on-failure .............. https://docs.temporal.io/schedule#pause-on-failure
    * Backfill ...................... https://docs.temporal.io/schedule#backfill
    * Limit number of Actions ....... https://docs.temporal.io/schedule#limit-number-of-actions
    * Limitations ................... https://docs.temporal.io/schedule#limitations

Python SDK how-to: https://docs.temporal.io/develop/python/workflows/schedules
(sections ``#create``, ``#backfill``, ``#delete``, ``#describe``, ``#list``, ``#pause``,
``#trigger``, ``#update``).

Quick start::

    import asyncio
    from datetime import timedelta
    from app.temporal_schedule_client import TemporalScheduleClient

    async def main():
        sc = await TemporalScheduleClient.connect()             # TEMPORAL_ADDRESS / _NAMESPACE
        await sc.create_schedule(
            "daily-report",
            "ReportWorkflow",                                   # workflow type name or @workflow.run
            "eu-west",                                          # workflow args...
            task_queue="reports",
            spec=sc.cron_spec("0 6 * * *", time_zone_name="Europe/Paris"),
            note="created by scheduler",
        )
        print(await sc.status("daily-report"))                  # readiness + next run
        print(await sc.upcoming_runs("daily-report", 5))        # next 5 fire times
        print(await sc.execution_log("daily-report"))           # what already ran / is running

    asyncio.run(main())

Notes on Temporal behaviour worth knowing (from the docs):
    * Every Schedule is backed by a long-running internal workflow; it costs Active Storage
      until deleted (``#limitations``).
    * ``list_schedules`` uses Visibility: it is eventually consistent, so a schedule you just
      created or deleted may not show up / disappear immediately (``#limitations``).
    * Each started workflow gets the action timestamp appended to its workflow id and the
      search attributes ``TemporalScheduledStartTime`` and ``TemporalScheduledById``
      (``#action``) — :meth:`TemporalScheduleClient.workflow_executions` relies on the latter.
"""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any

from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionExecutionStartWorkflow,
    ScheduleActionResult,
    ScheduleActionStartWorkflow,
    ScheduleBackfill,
    ScheduleCalendarSpec,
    ScheduleDescription,
    ScheduleHandle,
    ScheduleIntervalSpec,
    ScheduleListDescription,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleRange,
    ScheduleSpec,
    ScheduleState,
    ScheduleUpdate,
    ScheduleUpdateInput,
    WorkflowExecutionStatus,
)
from temporalio.common import RetryPolicy, SearchAttributes, TypedSearchAttributes

__all__ = [
    "DEFAULT_ADDRESS",
    "DEFAULT_NAMESPACE",
    "ExecutionRecord",
    "ScheduleRange",
    "ScheduleOverlapPolicy",
    "ScheduleStatus",
    "ScheduledWorkflowRun",
    "TemporalScheduleClient",
    "TemporalSettings",
]

DEFAULT_ADDRESS = "localhost:7233"  # matches ../docker/temporal (TEMPORAL_PORT default)
DEFAULT_NAMESPACE = "default"

Updater = Callable[[ScheduleUpdateInput], ScheduleUpdate | None | Awaitable[ScheduleUpdate | None]]


# --------------------------------------------------------------------------------------------
# Configuration — spec 002 FR-1
# --------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class TemporalSettings:
    """Where the Temporal frontend lives (spec 002 FR-1).

    Read from ``TEMPORAL_ADDRESS`` (default ``localhost:7233``) and ``TEMPORAL_NAMESPACE``
    (default ``default``); see ``.env.example``.
    """

    address: str = DEFAULT_ADDRESS
    namespace: str = DEFAULT_NAMESPACE

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> TemporalSettings:
        env = os.environ if env is None else env
        return cls(
            address=env.get("TEMPORAL_ADDRESS") or DEFAULT_ADDRESS,
            namespace=env.get("TEMPORAL_NAMESPACE") or DEFAULT_NAMESPACE,
        )


# --------------------------------------------------------------------------------------------
# Result views — spec 002 FR-10 / FR-11
# --------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class ExecutionRecord:
    """One action a schedule took: past (``running=False``) or still running (spec 002 FR-10).

    ``scheduled_at`` is the nominal spec time; ``started_at`` the real start (they differ by
    jitter, buffering or catchup). ``None`` when the server only reports a running workflow.
    """

    workflow_id: str
    first_execution_run_id: str
    scheduled_at: datetime | None
    started_at: datetime | None
    running: bool


@dataclass(frozen=True)
class ScheduledWorkflowRun:
    """A workflow execution started by a schedule, from Visibility (spec 002 FR-10)."""

    workflow_id: str
    run_id: str
    workflow_type: str
    status: WorkflowExecutionStatus | None
    start_time: datetime
    close_time: datetime | None


@dataclass(frozen=True)
class ScheduleStatus:
    """Readiness summary of a schedule (spec 002 FR-11).

    ``ready`` is True only when the schedule is not paused, still has actions to take
    (see https://docs.temporal.io/schedule#limit-number-of-actions) and the server reports at
    least one future action time.
    """

    schedule_id: str
    paused: bool
    note: str | None
    limited_actions: bool
    remaining_actions: int
    num_actions: int
    num_actions_missed_catchup_window: int
    num_actions_skipped_overlap: int
    running_count: int
    next_action_times: tuple[datetime, ...]
    created_at: datetime
    last_updated_at: datetime | None

    @property
    def next_run(self) -> datetime | None:
        return self.next_action_times[0] if self.next_action_times else None

    @property
    def ready(self) -> bool:
        has_actions_left = not self.limited_actions or self.remaining_actions > 0
        return not self.paused and has_actions_left and bool(self.next_action_times)


# --------------------------------------------------------------------------------------------
# The client
# --------------------------------------------------------------------------------------------
class TemporalScheduleClient:
    """CRUD + operations for Temporal Schedules (spec 002).

    Wraps a connected :class:`temporalio.client.Client`. Use :meth:`connect` in application
    code, or pass an existing ``Client`` (e.g. one shared with a worker, or a test double).
    """

    def __init__(self, client: Client) -> None:
        self._client = client

    @property
    def client(self) -> Client:
        """The underlying SDK client, for anything this wrapper does not cover."""
        return self._client

    @classmethod
    async def connect(
        cls,
        address: str | None = None,
        namespace: str | None = None,
        **connect_kwargs: Any,
    ) -> TemporalScheduleClient:
        """Connect to the Temporal frontend (spec 002 FR-1).

        Explicit arguments win over env (``TEMPORAL_ADDRESS`` / ``TEMPORAL_NAMESPACE``).
        Extra ``connect_kwargs`` go to ``Client.connect`` (``tls=``, ``api_key=`` for Temporal
        Cloud, ``data_converter=``, ...).
        """
        settings = TemporalSettings.from_env()
        client = await Client.connect(
            address or settings.address,
            namespace=namespace or settings.namespace,
            **connect_kwargs,
        )
        return cls(client)

    def handle(self, schedule_id: str) -> ScheduleHandle:
        """Handle for an existing schedule; no RPC happens until you call a method on it."""
        return self._client.get_schedule_handle(schedule_id)

    # ---------------------------------------------------------------- spec builders (FR-2)
    # The *Spec* says WHEN a schedule fires: https://docs.temporal.io/schedule#spec
    # A single ScheduleSpec may mix intervals, cron expressions and calendars; the schedule
    # fires on the union of them, minus any ``skip`` calendars.

    @staticmethod
    def interval_spec(
        every: timedelta,
        offset: timedelta | None = None,
        **spec_kwargs: Any,
    ) -> ScheduleSpec:
        """Fire every ``every``, aligned to the Unix epoch, shifted by ``offset``.

        ``offset`` is the docs' *phase offset*: ``interval_spec(timedelta(days=10),
        offset=timedelta(seconds=320400))`` fires every 10 days at 17:00 UTC
        (https://docs.temporal.io/schedule#spec). ``spec_kwargs`` → see :meth:`spec`.
        """
        return TemporalScheduleClient.spec(
            intervals=[ScheduleIntervalSpec(every=every, offset=offset)], **spec_kwargs
        )

    @staticmethod
    def cron_spec(*expressions: str, **spec_kwargs: Any) -> ScheduleSpec:
        """Fire on classic cron strings, e.g. ``cron_spec("0 6 * * MON-FRI")``.

        The server translates cron into calendar specs. Prefer this over legacy Temporal Cron
        Jobs (https://docs.temporal.io/develop/python/workflows/schedules#temporal-cron-jobs).
        """
        return TemporalScheduleClient.spec(cron_expressions=list(expressions), **spec_kwargs)

    @staticmethod
    def calendar(
        *,
        second: Sequence[ScheduleRange] = (ScheduleRange(0),),
        minute: Sequence[ScheduleRange] = (ScheduleRange(0),),
        hour: Sequence[ScheduleRange] = (ScheduleRange(0),),
        day_of_month: Sequence[ScheduleRange] = (ScheduleRange(1, 31),),
        month: Sequence[ScheduleRange] = (ScheduleRange(1, 12),),
        year: Sequence[ScheduleRange] = (),
        day_of_week: Sequence[ScheduleRange] = (ScheduleRange(0, 6),),
        comment: str | None = None,
    ) -> ScheduleCalendarSpec:
        """One calendar expression (cron-like, but structured).

        Each field is a list of ``ScheduleRange(start, end=start, step=1)``. Defaults follow the
        docs: second/minute/hour = 0, the rest = every value ("*"); empty ``year`` = any year.
        Example — 09:30 on weekdays::

            calendar(hour=[ScheduleRange(9)], minute=[ScheduleRange(30)],
                     day_of_week=[ScheduleRange(1, 5)])

        Pass the result to :meth:`spec` as ``calendars=[...]`` or ``skip=[...]`` (exclusions).
        """
        return ScheduleCalendarSpec(
            second=list(second),
            minute=list(minute),
            hour=list(hour),
            day_of_month=list(day_of_month),
            month=list(month),
            year=list(year),
            day_of_week=list(day_of_week),
            comment=comment,
        )

    @staticmethod
    def spec(
        *,
        intervals: Sequence[ScheduleIntervalSpec] = (),
        cron_expressions: Sequence[str] = (),
        calendars: Sequence[ScheduleCalendarSpec] = (),
        skip: Sequence[ScheduleCalendarSpec] = (),
        start_at: datetime | None = None,
        end_at: datetime | None = None,
        jitter: timedelta | None = None,
        time_zone_name: str | None = None,
    ) -> ScheduleSpec:
        """Full spec ("Other Spec features" in https://docs.temporal.io/schedule#spec).

        * ``skip`` — calendar expressions whose matching times are excluded.
        * ``start_at`` / ``end_at`` — the schedule fires only inside this window. A future
          ``start_at`` is how you create a schedule now that is ready to go live later.
        * ``jitter`` — each action is delayed by a random amount in ``[0, jitter)`` (bounded
          by the next action time); spreads load when many schedules share a time.
        * ``time_zone_name`` — IANA name (``"Europe/Paris"``) for calendars/cron; default UTC.
          Beware of DST: times can be skipped or repeated on transitions.
        """
        return ScheduleSpec(
            intervals=list(intervals),
            cron_expressions=list(cron_expressions),
            calendars=list(calendars),
            skip=list(skip),
            start_at=start_at,
            end_at=end_at,
            jitter=jitter,
            time_zone_name=time_zone_name,
        )

    # ---------------------------------------------------------------- create (FR-2)
    async def create_schedule(
        self,
        schedule_id: str,
        workflow: str | Callable[..., Awaitable[Any]],
        *args: Any,
        task_queue: str,
        spec: ScheduleSpec,
        workflow_id: str | None = None,
        execution_timeout: timedelta | None = None,
        run_timeout: timedelta | None = None,
        task_timeout: timedelta | None = None,
        retry_policy: RetryPolicy | None = None,
        workflow_memo: dict[str, Any] | None = None,
        workflow_search_attributes: TypedSearchAttributes | None = None,
        overlap: ScheduleOverlapPolicy = ScheduleOverlapPolicy.SKIP,
        catchup_window: timedelta | None = None,
        pause_on_failure: bool = False,
        paused: bool = False,
        note: str | None = None,
        remaining_actions: int | None = None,
        trigger_immediately: bool = False,
        backfill: Sequence[ScheduleBackfill] = (),
        memo: dict[str, Any] | None = None,
        search_attributes: TypedSearchAttributes | SearchAttributes | None = None,
    ) -> ScheduleHandle:
        """Create a schedule that starts ``workflow(*args)`` on ``spec``.

        Docs: https://docs.temporal.io/develop/python/workflows/schedules#create

        Action (https://docs.temporal.io/schedule#action):
            ``workflow`` is the workflow type name or its ``@workflow.run`` method;
            ``workflow_id`` defaults to ``schedule_id`` — Temporal appends the action timestamp,
            so each run gets a unique id. Timeouts / ``retry_policy`` / ``workflow_memo`` /
            ``workflow_search_attributes`` apply to every started workflow.

        Policy:
            * ``overlap`` — what to do when a run is due while the previous one is still open
              (default ``SKIP``). https://docs.temporal.io/schedule#overlap-policy

              ============== =========================================================
              SKIP           don't start the new run (default)
              BUFFER_ONE     start it right after the current one; buffer holds one
              BUFFER_ALL     queue every missed run, run them one after another
              CANCEL_OTHER   cancel the running one, start new after it closes
              TERMINATE_OTHER terminate the running one, start new immediately
              ALLOW_ALL      run concurrently — the only policy allowing overlap
              ============== =========================================================
            * ``catchup_window`` — how late a missed action (e.g. server outage) may still
              run; server default 1 year, minimum 10 s.
              https://docs.temporal.io/schedule#catchup-window
            * ``pause_on_failure`` — a failed / timed-out run pauses the schedule.
              https://docs.temporal.io/schedule#pause-on-failure

        State:
            * ``paused`` + ``note`` — create it paused (https://docs.temporal.io/schedule#pause).
            * ``remaining_actions`` — limit the schedule to N scheduled actions (manual
              triggers don't count); afterwards it behaves as paused.
              https://docs.temporal.io/schedule#limit-number-of-actions

        Creation-time extras:
            * ``trigger_immediately`` — also run one action right now.
            * ``backfill`` — ranges to backfill on creation (see :meth:`backfill`).
            * ``memo`` / ``search_attributes`` — attached to the *schedule* itself (searchable
              with :meth:`list_schedules`), not to the workflows it starts.

        Raises ``temporalio.service.RPCError`` (``ALREADY_EXISTS``) if the id is taken.
        """
        if remaining_actions is not None and remaining_actions < 0:
            raise ValueError("remaining_actions must be >= 0")
        for b in backfill:
            _validate_backfill(b)
        action = ScheduleActionStartWorkflow(
            workflow,
            args=list(args),
            id=workflow_id or schedule_id,
            task_queue=task_queue,
            execution_timeout=execution_timeout,
            run_timeout=run_timeout,
            task_timeout=task_timeout,
            retry_policy=retry_policy,
            memo=workflow_memo,
            typed_search_attributes=workflow_search_attributes or TypedSearchAttributes.empty,
        )
        schedule = Schedule(
            action=action,
            spec=spec,
            policy=SchedulePolicy(
                overlap=overlap,
                catchup_window=catchup_window,
                pause_on_failure=pause_on_failure,
            ),
            state=ScheduleState(
                note=note,
                paused=paused,
                limited_actions=remaining_actions is not None,
                remaining_actions=remaining_actions or 0,
            ),
        )
        return await self._client.create_schedule(
            schedule_id,
            schedule,
            trigger_immediately=trigger_immediately,
            backfill=list(backfill),
            memo=memo,
            search_attributes=search_attributes,
        )

    # ---------------------------------------------------------------- read (FR-3, FR-4)
    async def describe(self, schedule_id: str) -> ScheduleDescription:
        """Full description: ``.schedule`` (action/spec/policy/state) and ``.info`` (counters,
        ``recent_actions``, ``running_actions``, ``next_action_times``).

        Docs: https://docs.temporal.io/develop/python/workflows/schedules#describe
        Raises ``temporalio.service.RPCError`` (``NOT_FOUND``) for an unknown id.
        """
        return await self.handle(schedule_id).describe()

    async def exists(self, schedule_id: str) -> bool:
        """True if the schedule exists (strongly consistent, unlike :meth:`list_schedules`)."""
        from temporalio.service import RPCError, RPCStatusCode

        try:
            await self.describe(schedule_id)
        except RPCError as err:
            if err.status == RPCStatusCode.NOT_FOUND:
                return False
            raise
        return True

    async def list_schedules(
        self, query: str | None = None, *, limit: int | None = None
    ) -> list[ScheduleListDescription]:
        """List schedules, optionally filtered by a Visibility ``query`` on the schedule's
        search attributes (e.g. ``"Env = 'prod'"``). Each entry has ``.id``, ``.schedule``
        (spec/state summary) and ``.info`` (recent actions, next action times).

        Eventually consistent — see https://docs.temporal.io/schedule#limitations.
        Docs: https://docs.temporal.io/develop/python/workflows/schedules#list
        """
        out: list[ScheduleListDescription] = []
        async for entry in await self._client.list_schedules(query):
            out.append(entry)
            if limit is not None and len(out) >= limit:
                break
        return out

    async def list_schedule_ids(self, query: str | None = None) -> list[str]:
        return [s.id for s in await self.list_schedules(query)]

    # ---------------------------------------------------------------- update (FR-5)
    async def update_schedule(self, schedule_id: str, updater: Updater) -> None:
        """Read-modify-write update.

        ``updater`` receives ``ScheduleUpdateInput`` (``input.description`` is the current
        :class:`ScheduleDescription`) and returns ``ScheduleUpdate(schedule=...)`` to apply, or
        ``None`` to abort. The SDK retries the callback on conflicting concurrent updates, so
        keep it side-effect free.

        Docs: https://docs.temporal.io/develop/python/workflows/schedules#update
        """
        await self.handle(schedule_id).update(updater)

    async def update_spec(self, schedule_id: str, spec: ScheduleSpec) -> None:
        """Replace WHEN the schedule fires; action, policy and state are kept."""

        def _upd(inp: ScheduleUpdateInput) -> ScheduleUpdate:
            return ScheduleUpdate(schedule=replace(inp.description.schedule, spec=spec))

        await self.update_schedule(schedule_id, _upd)

    async def update_workflow_args(self, schedule_id: str, *args: Any) -> None:
        """Replace the arguments passed to the started workflow (the docs' update example)."""

        def _upd(inp: ScheduleUpdateInput) -> ScheduleUpdate:
            sched = inp.description.schedule
            if not isinstance(sched.action, ScheduleActionStartWorkflow):
                raise TypeError(f"schedule {schedule_id!r} action is not a start-workflow action")
            action = replace(sched.action, args=list(args))
            return ScheduleUpdate(schedule=replace(sched, action=action))

        await self.update_schedule(schedule_id, _upd)

    async def update_policy(
        self,
        schedule_id: str,
        *,
        overlap: ScheduleOverlapPolicy | None = None,
        catchup_window: timedelta | None = None,
        pause_on_failure: bool | None = None,
    ) -> None:
        """Change only the given policy fields (``None`` = keep current value)."""

        def _upd(inp: ScheduleUpdateInput) -> ScheduleUpdate:
            sched = inp.description.schedule
            changes: dict[str, Any] = {}
            if overlap is not None:
                changes["overlap"] = overlap
            if catchup_window is not None:
                changes["catchup_window"] = catchup_window
            if pause_on_failure is not None:
                changes["pause_on_failure"] = pause_on_failure
            return ScheduleUpdate(schedule=replace(sched, policy=replace(sched.policy, **changes)))

        await self.update_schedule(schedule_id, _upd)

    # ---------------------------------------------------------------- pause / trigger (FR-6/7)
    async def pause(self, schedule_id: str, note: str | None = None) -> None:
        """Stop firing on the spec. Already-started workflows are NOT paused; manual
        :meth:`trigger` still works. Catch up afterwards with :meth:`backfill`.

        Docs: https://docs.temporal.io/develop/python/workflows/schedules#pause ·
        https://docs.temporal.io/schedule#pause
        """
        await self.handle(schedule_id).pause(note=note)

    async def unpause(self, schedule_id: str, note: str | None = None) -> None:
        """Resume firing on the spec. Actions missed while paused are NOT replayed — use
        :meth:`backfill` for those."""
        await self.handle(schedule_id).unpause(note=note)

    async def trigger(
        self, schedule_id: str, overlap: ScheduleOverlapPolicy | None = None
    ) -> None:
        """Run one action now, regardless of the spec or pause state. Uses the schedule's
        overlap policy unless ``overlap`` overrides it (``ALLOW_ALL`` to force a start).

        Docs: https://docs.temporal.io/develop/python/workflows/schedules#trigger
        """
        await self.handle(schedule_id).trigger(overlap=overlap)

    # ---------------------------------------------------------------- delete (FR-8)
    async def delete(self, schedule_id: str) -> None:
        """Delete the schedule. Workflows it already started keep running.

        Docs: https://docs.temporal.io/develop/python/workflows/schedules#delete
        """
        await self.handle(schedule_id).delete()

    # ---------------------------------------------------------------- backfill (FR-9)
    async def backfill(
        self,
        schedule_id: str,
        start_at: datetime,
        end_at: datetime,
        overlap: ScheduleOverlapPolicy | None = ScheduleOverlapPolicy.ALLOW_ALL,
    ) -> None:
        """Run, now, every action the spec would have taken in ``[start_at, end_at]``.

        Use it after a pause, an outage longer than the catchup window, or for periods before
        the schedule existed. Backfills ignore the catchup window and pause state.
        ``overlap`` decides how the replayed runs interact: ``ALLOW_ALL`` (default here) runs
        them in parallel, ``BUFFER_ALL`` one after another; ``None`` = schedule's policy.
        Datetimes must be timezone-aware.

        Docs: https://docs.temporal.io/develop/python/workflows/schedules#backfill ·
        https://docs.temporal.io/schedule#backfill
        """
        await self.backfill_many(
            schedule_id, [ScheduleBackfill(start_at=start_at, end_at=end_at, overlap=overlap)]
        )

    async def backfill_many(
        self, schedule_id: str, backfills: Sequence[ScheduleBackfill]
    ) -> None:
        """Submit several backfill ranges in one RPC (each validated first)."""
        if not backfills:
            raise ValueError("at least one backfill range is required")
        for b in backfills:
            _validate_backfill(b)
        await self.handle(schedule_id).backfill(*backfills)

    # ---------------------------------------------------------------- execution log (FR-10)
    async def execution_log(self, schedule_id: str) -> list[ExecutionRecord]:
        """What the schedule already ran and what is running now, oldest first.

        Built from ``describe().info.recent_actions`` (the server keeps only the last few,
        ~10) and ``info.running_actions``. For a longer history, use
        :meth:`workflow_executions`.
        """
        info = (await self.describe(schedule_id)).info
        running_ids = {
            (a.workflow_id, a.first_execution_run_id)
            for a in info.running_actions
            if isinstance(a, ScheduleActionExecutionStartWorkflow)
        }
        records: list[ExecutionRecord] = []
        seen: set[tuple[str, str]] = set()
        for r in info.recent_actions:
            rec = _record_from_result(r, running_ids)
            if rec is not None:
                records.append(rec)
                seen.add((rec.workflow_id, rec.first_execution_run_id))
        # Running actions not (yet) in recent_actions — no timestamps known.
        for wf_id, run_id in sorted(running_ids - seen):
            records.append(ExecutionRecord(wf_id, run_id, None, None, running=True))
        records.sort(key=lambda r: (r.scheduled_at is None, r.scheduled_at or datetime.min))
        return records

    async def workflow_executions(
        self, schedule_id: str, *, limit: int | None = 100, extra_query: str | None = None
    ) -> list[ScheduledWorkflowRun]:
        """Workflow executions started by this schedule, newest first, from Visibility.

        Uses the ``TemporalScheduledById`` search attribute Temporal sets on every scheduled
        run (https://docs.temporal.io/schedule#action). ``extra_query`` is ANDed in, e.g.
        ``"ExecutionStatus = 'Failed'"``. Eventually consistent.
        """
        if "'" in schedule_id or "\\" in schedule_id:
            raise ValueError("schedule_id must not contain quotes or backslashes")
        query = f"TemporalScheduledById = '{schedule_id}'"
        if extra_query:
            query = f"{query} AND ({extra_query})"
        runs: list[ScheduledWorkflowRun] = []
        async for wf in self._client.list_workflows(query, limit=limit):
            runs.append(
                ScheduledWorkflowRun(
                    workflow_id=wf.id,
                    run_id=wf.run_id,
                    workflow_type=wf.workflow_type,
                    status=wf.status,
                    start_time=wf.start_time,
                    close_time=wf.close_time,
                )
            )
        return runs

    # ---------------------------------------------------------------- future / ready (FR-11)
    async def upcoming_runs(self, schedule_id: str, count: int = 10) -> list[datetime]:
        """Next ``count`` action times computed by the server from the spec (may be fewer:
        the server returns a bounded list, and none when the spec has ended). Paused
        schedules still report times — check :meth:`status` ``.ready``."""
        if count < 1:
            raise ValueError("count must be >= 1")
        info = (await self.describe(schedule_id)).info
        return list(info.next_action_times)[:count]

    async def status(self, schedule_id: str) -> ScheduleStatus:
        """Readiness + counters in one call — "will this schedule fire, and when?"."""
        desc = await self.describe(schedule_id)
        state, info = desc.schedule.state, desc.info
        return ScheduleStatus(
            schedule_id=schedule_id,
            paused=state.paused,
            note=state.note,
            limited_actions=state.limited_actions,
            remaining_actions=state.remaining_actions,
            num_actions=info.num_actions,
            num_actions_missed_catchup_window=info.num_actions_missed_catchup_window,
            num_actions_skipped_overlap=info.num_actions_skipped_overlap,
            running_count=len(info.running_actions),
            next_action_times=tuple(info.next_action_times),
            created_at=info.created_at,
            last_updated_at=info.last_updated_at,
        )


# --------------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------------
def _validate_backfill(b: ScheduleBackfill) -> None:
    """spec 002 FR-9: aware datetimes, end strictly after start."""
    for name, value in (("start_at", b.start_at), ("end_at", b.end_at)):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"backfill {name} must be timezone-aware, got naive {value!r}")
    if b.end_at <= b.start_at:
        raise ValueError(f"backfill end_at ({b.end_at}) must be after start_at ({b.start_at})")


def _record_from_result(
    r: ScheduleActionResult, running_ids: set[tuple[str, str]]
) -> ExecutionRecord | None:
    a = r.action
    if not isinstance(a, ScheduleActionExecutionStartWorkflow):
        return None
    return ExecutionRecord(
        workflow_id=a.workflow_id,
        first_execution_run_id=a.first_execution_run_id,
        scheduled_at=r.scheduled_at,
        started_at=r.started_at,
        running=(a.workflow_id, a.first_execution_run_id) in running_ids,
    )
