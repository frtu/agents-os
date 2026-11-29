"""High-level schedule manager — spec 003 (``specs/003-schedule-manager/spec.md``).

Only the operations an operator needs, on top of :class:`TemporalScheduleClient` (spec 002):

==================  ==========================================================================
READ                :meth:`ScheduleManager.list` (active / inactive / all — never soft-deleted),
                    :meth:`~ScheduleManager.list_deleted`, :meth:`~ScheduleManager.get`
CREATE / MODIFY     :meth:`~ScheduleManager.create` (name → id, duplicate guard, ``force``),
                    :meth:`~ScheduleManager.update` (by id)
TOGGLE              :meth:`~ScheduleManager.activate`, :meth:`~ScheduleManager.deactivate`,
                    :meth:`~ScheduleManager.set_active`
RUN NOW             :meth:`~ScheduleManager.run_now`
SOFT DELETE         :meth:`~ScheduleManager.soft_delete`, :meth:`~ScheduleManager.restore`
READ EXECUTION      :meth:`~ScheduleManager.executions`, :meth:`~ScheduleManager.executions_overview`
==================  ==========================================================================

Example::

    from datetime import time
    from app.schedule_manager import ScheduleManager
    from app.schedule_models import ScheduleRequest, ScheduleChanges, MonthlyWeekday, Weekday

    mgr = await ScheduleManager.connect()
    view = await mgr.create(ScheduleRequest(
        name="Board pack", workflow="BoardPackWorkflow", task_queue="reports",
        recurrence=MonthlyWeekday(week=2, weekday=Weekday.TUE, at=time(8)),
        timezone="Europe/Paris",
    ))                                    # id 'board-pack'
    await mgr.update("board-pack", ScheduleChanges(name="Board pack (EU)"))
    report = await mgr.executions("board-pack")      # recent runs + report.next_run
    await mgr.soft_delete("board-pack", reason="replaced")   # → DELETED-board-pack
    await mgr.restore("board-pack")

How the pieces map to Temporal:

* **Active / inactive** is the Schedule's paused state (https://docs.temporal.io/schedule#pause).
* **Name, recurrence, time zone, note** live in the start-workflow action memo under the key
  ``schedule_manager``. That memo — unlike the schedule memo — can be changed by a Schedule
  update, so renames and recurrence changes stay atomic. Started runs inherit it.
* **Soft delete** cannot rename a Schedule id (Temporal has no rename). The schedule is
  re-created paused as ``DELETED-<id>`` with a note that says so, and the original removed.
  Workflows already running are not touched. Past runs stay queryable because Temporal tags
  every run with the *original* schedule id (``TemporalScheduledById``,
  https://docs.temporal.io/schedule#action).
* Listing is eventually consistent (https://docs.temporal.io/schedule#limitations): the
  duplicate guard may miss a schedule created a moment ago.
"""

from __future__ import annotations

import asyncio
import copy
import re
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime
from typing import Any

from pydantic import ValidationError
from temporalio.api.common.v1 import Payload
from temporalio.client import (
    ScheduleActionExecutionStartWorkflow,
    ScheduleActionStartWorkflow,
    ScheduleDescription,
    ScheduleState,
    ScheduleUpdate,
    ScheduleUpdateInput,
)
from temporalio.service import RPCError, RPCStatusCode

from app.schedule_models import (
    DELETED_PREFIX,
    DeletionInfo,
    ExecutionEntry,
    ExecutionReport,
    ManagedMeta,
    ScheduleChanges,
    ScheduleFilter,
    ScheduleRequest,
    ScheduleView,
    build_spec,
    slugify,
    utcnow,
)
from app.temporal_schedule_client import TemporalScheduleClient

META_KEY = "schedule_manager"
_SCHEDULED_SUFFIX = re.compile(r"-(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)$")


class ScheduleManagerError(Exception):
    """Base error of the schedule manager."""


class ScheduleNotFoundError(ScheduleManagerError):
    pass


class ScheduleDeletedError(ScheduleManagerError):
    """The schedule is soft-deleted: restore it first (spec 003 FR-9)."""


class ScheduleConflictError(ScheduleManagerError):
    """Creating / modifying would collide with existing schedules (spec 003 FR-4)."""

    def __init__(self, message: str, conflicts: Iterable[ScheduleView] = ()) -> None:
        self.conflicts = list(conflicts)
        if self.conflicts:
            ids = ", ".join(f"{c.id} ({c.name!r})" for c in self.conflicts)
            message = f"{message}: {ids}"
        super().__init__(message)


class ScheduleManager:
    """High-level schedule operations (spec 003). See the module docstring."""

    def __init__(self, client: TemporalScheduleClient) -> None:
        self._sc = client

    @classmethod
    async def connect(
        cls, address: str | None = None, namespace: str | None = None, **kwargs: Any
    ) -> ScheduleManager:
        """Connect via ``TEMPORAL_ADDRESS`` / ``TEMPORAL_NAMESPACE`` (spec 002 FR-1)."""
        return cls(await TemporalScheduleClient.connect(address, namespace, **kwargs))

    # ================================================================== READ (FR-3)
    async def list(self, status: ScheduleFilter | str = ScheduleFilter.ACTIVE) -> list[ScheduleView]:
        """Schedules matching ``status`` (``active`` by default, ``inactive``, ``all``),
        sorted by name. Soft-deleted schedules are never included — see :meth:`list_deleted`."""
        status = ScheduleFilter(status)
        views = [v for v in await self._all_views() if not v.deleted]
        if status is ScheduleFilter.ACTIVE:
            views = [v for v in views if v.active]
        elif status is ScheduleFilter.INACTIVE:
            views = [v for v in views if not v.active]
        return sorted(views, key=lambda v: (v.name.casefold(), v.id))

    async def list_deleted(self) -> list[ScheduleView]:
        """Soft-deleted schedules only, newest deletion first."""
        views = [v for v in await self._all_views() if v.deleted]
        return sorted(
            views, key=lambda v: v.deleted_at.timestamp() if v.deleted_at else 0.0, reverse=True
        )

    async def get(self, schedule_id: str) -> ScheduleView:
        """One schedule by id — soft-deleted ones included."""
        return self._view(await self._describe(schedule_id))

    # ================================================================== CREATE (FR-4)
    async def create(self, request: ScheduleRequest, *, force: bool = False) -> ScheduleView:
        """Create a schedule from ``request``.

        * With ``request.id``: that id must be free (otherwise :class:`ScheduleConflictError`
          — modify it with :meth:`update` instead).
        * Without: the id is derived from the name (``"Weekly report"`` → ``weekly-report``).
        * Duplicate guard: an existing (non-deleted) schedule with the same name, the same
          workflow on the same recurrence + time zone, or holding the derived id, blocks the
          creation unless ``force=True``; then a derived id gets the first free ``-N`` suffix.
        """
        conflicts = await self._conflicts(
            request.name, request.workflow, request, exclude_id=None
        )
        if request.id:
            if await self._sc.exists(request.id):
                raise ScheduleConflictError(
                    f"schedule id {request.id!r} already exists; use update()"
                )
            schedule_id = request.id
        else:
            base = slugify(request.name)
            if await self._sc.exists(base) and all(c.id != base for c in conflicts):
                conflicts.append(await self.get(base))
            schedule_id = base
        if conflicts and not force:
            raise ScheduleConflictError(
                "similar schedule exists (same name, or same workflow and trigger); "
                "pass force=True to create anyway",
                conflicts,
            )
        if not request.id:
            schedule_id = await self._free_id(schedule_id)

        meta = ManagedMeta(
            name=request.name,
            recurrence=request.recurrence,
            timezone=request.timezone,
            note=request.note,
        )
        await self._sc.create_schedule(
            schedule_id,
            request.workflow,
            *request.args,
            task_queue=request.task_queue,
            spec=build_spec(request.recurrence, request.timezone, request.starts_at, request.ends_at),
            overlap=request.overlap.temporal,
            paused=not request.active,
            note=f"Created via ScheduleManager: {request.name}",
            remaining_actions=request.max_runs,
            workflow_memo={META_KEY: meta.model_dump(mode="json")},
        )
        return await self.get(schedule_id)

    # ================================================================== MODIFY (FR-5)
    async def update(
        self, schedule_id: str, changes: ScheduleChanges, *, force: bool = False
    ) -> ScheduleView:
        """Modify a schedule by id; fields not set in ``changes`` stay as they are.

        Renames and recurrence / time-zone changes go through the same duplicate guard as
        :meth:`create` (ignoring this schedule), overridable with ``force``. Refused on
        soft-deleted schedules and on schedules not created by this manager.
        """
        desc = await self._describe_live(schedule_id)
        meta = self._meta(desc)
        if meta is None or meta.recurrence is None:
            raise ScheduleManagerError(
                f"schedule {schedule_id!r} was not created by ScheduleManager; "
                "modify it with TemporalScheduleClient"
            )
        fields = changes.model_fields_set
        new_meta = meta.model_copy(
            update={
                k: getattr(changes, k)
                for k in ("name", "recurrence", "timezone", "note")
                if k in fields and (k == "note" or getattr(changes, k) is not None)
            }
        )
        action = desc.schedule.action
        workflow = action.workflow if isinstance(action, ScheduleActionStartWorkflow) else ""
        if {"name", "recurrence", "timezone"} & fields:
            conflicts = await self._conflicts(
                new_meta.name, workflow, new_meta, exclude_id=schedule_id
            )
            if conflicts and not force:
                raise ScheduleConflictError(
                    "change would duplicate an existing schedule; pass force=True", conflicts
                )

        new_spec = None
        if {"recurrence", "timezone", "starts_at", "ends_at"} & fields:
            old = desc.schedule.spec
            new_spec = build_spec(
                new_meta.recurrence,
                new_meta.timezone,
                changes.starts_at if "starts_at" in fields else old.start_at,
                changes.ends_at if "ends_at" in fields else old.end_at,
            )

        def _apply(inp: ScheduleUpdateInput) -> ScheduleUpdate:
            sched = inp.description.schedule
            act = copy.copy(sched.action)
            if not isinstance(act, ScheduleActionStartWorkflow):
                raise ScheduleManagerError("schedule action is not a start-workflow action")
            memo = _decode_memo(act.memo, inp.description)
            memo[META_KEY] = new_meta.model_dump(mode="json")
            act.memo = memo
            if changes.args is not None:
                act.args = list(changes.args)
            if changes.task_queue is not None:
                act.task_queue = changes.task_queue
            policy = sched.policy
            if changes.overlap is not None:
                policy = replace(policy, overlap=changes.overlap.temporal)
            return ScheduleUpdate(
                schedule=replace(
                    sched, action=act, policy=policy, spec=new_spec or sched.spec
                )
            )

        await self._sc.update_schedule(schedule_id, _apply)
        return await self.get(schedule_id)

    # ================================================================== TOGGLE (FR-6)
    async def activate(self, schedule_id: str) -> ScheduleView:
        return await self.set_active(schedule_id, True)

    async def deactivate(self, schedule_id: str) -> ScheduleView:
        return await self.set_active(schedule_id, False)

    async def set_active(self, schedule_id: str, active: bool) -> ScheduleView:
        """Force the active state. Deactivating stops future runs but never touches runs
        already started (https://docs.temporal.io/schedule#pause); runs missed while inactive
        are not replayed (use ``TemporalScheduleClient.backfill`` for that)."""
        await self._describe_live(schedule_id)
        if active:
            await self._sc.unpause(schedule_id, note="Activated via ScheduleManager")
        else:
            await self._sc.pause(schedule_id, note="Deactivated via ScheduleManager")
        return await self.get(schedule_id)

    # ================================================================== RUN NOW (FR-7)
    async def run_now(self, schedule_id: str) -> None:
        """Start one run immediately (works on inactive schedules too, not on deleted ones).
        The schedule's overlap policy applies."""
        await self._describe_live(schedule_id)
        await self._sc.trigger(schedule_id)

    # ================================================================== SOFT DELETE (FR-8/10)
    async def soft_delete(self, schedule_id: str, reason: str | None = None) -> ScheduleView:
        """Deactivate and hide a schedule, keeping it restorable.

        It is re-created paused as ``DELETED-<id>`` (``DELETED-<id>-<UTC stamp>`` if that is
        taken) with a note such as ``DELETED 2026-11-29 10:00Z — was 'Weekly report' (id
        'weekly-report')``, so nobody mistakes it for a live schedule in the Temporal UI; the
        original is then removed. Running workflows are not affected.
        """
        desc = await self._describe_live(schedule_id)
        meta = self._meta(desc) or ManagedMeta(name=schedule_id, recurrence=None)
        now = utcnow()
        deleted_id = f"{DELETED_PREFIX}{schedule_id}"
        if await self._sc.exists(deleted_id):
            deleted_id = f"{deleted_id}-{now:%Y%m%dT%H%M%SZ}"
        meta = meta.model_copy(
            update={
                "deleted": DeletionInfo(
                    original_id=schedule_id,
                    deleted_at=now,
                    was_active=not desc.schedule.state.paused,
                    reason=reason,
                )
            }
        )
        note = (
            f"DELETED {now:%Y-%m-%d %H:%M}Z — was {meta.name!r} (id {schedule_id!r}). "
            "Soft-deleted via ScheduleManager; restore with ScheduleManager.restore()."
            + (f" Reason: {reason}" if reason else "")
        )
        await self._move(desc, deleted_id, meta, paused=True, note=note)
        return await self.get(deleted_id)

    async def restore(self, schedule_id: str, *, active: bool | None = None) -> ScheduleView:
        """Bring a soft-deleted schedule back under its original id.

        ``schedule_id`` is the deleted id (``DELETED-…``) or the original id when exactly one
        deleted copy matches. ``active=None`` restores the state it had when deleted.
        Refused if the original id is in use again.
        """
        deleted_id = await self._resolve_deleted(schedule_id)
        desc = await self._describe(deleted_id)
        meta = self._meta(desc)
        if meta is None or meta.deleted is None:
            raise ScheduleManagerError(f"{deleted_id!r} carries no deletion info; cannot restore")
        original = meta.deleted.original_id
        if await self._sc.exists(original):
            raise ScheduleConflictError(
                f"cannot restore: id {original!r} is in use", [await self.get(original)]
            )
        is_active = meta.deleted.was_active if active is None else active
        restored = meta.model_copy(update={"deleted": None})
        await self._move(
            desc, original, restored, paused=not is_active, note="Restored via ScheduleManager"
        )
        return await self.get(original)

    # ================================================================== EXECUTIONS (FR-11)
    async def executions(
        self, schedule_id: str, *, limit: int = 20, upcoming: int = 5
    ) -> ExecutionReport:
        """Recent runs (newest first) and upcoming run times of one schedule.

        Works on soft-deleted schedules (history under the original id). ``upcoming`` is empty
        when the schedule is inactive or deleted — it will not fire.
        """
        desc = await self._describe(schedule_id)
        view = self._view(desc)
        history_id = view.original_id or schedule_id
        entries: dict[str, ExecutionEntry] = {}
        try:
            for run in await self._sc.workflow_executions(history_id, limit=limit):
                entries[run.workflow_id] = ExecutionEntry(
                    workflow_id=run.workflow_id,
                    run_id=run.run_id,
                    scheduled_at=_scheduled_from_id(run.workflow_id),
                    started_at=run.start_time,
                    closed_at=run.close_time,
                    status=run.status.name if run.status else "UNKNOWN",
                )
        except RPCError:
            pass  # visibility unavailable — fall back to the schedule's own recent actions
        running = {
            a.workflow_id
            for a in desc.info.running_actions
            if isinstance(a, ScheduleActionExecutionStartWorkflow)
        }
        for r in desc.info.recent_actions:  # fresh runs visibility may not show yet
            a = r.action
            if isinstance(a, ScheduleActionExecutionStartWorkflow):
                if a.workflow_id in entries:
                    e = entries[a.workflow_id]
                    entries[a.workflow_id] = e.model_copy(update={"scheduled_at": r.scheduled_at})
                else:
                    entries[a.workflow_id] = ExecutionEntry(
                        workflow_id=a.workflow_id,
                        run_id=a.first_execution_run_id,
                        scheduled_at=r.scheduled_at,
                        started_at=r.started_at,
                        status="RUNNING" if a.workflow_id in running else "UNKNOWN",
                    )
        ordered = sorted(
            entries.values(),
            key=lambda e: (e.started_at or e.scheduled_at).timestamp()
            if (e.started_at or e.scheduled_at)
            else 0.0,
            reverse=True,
        )[:limit]
        future = (
            list(desc.info.next_action_times)[:upcoming]
            if view.active and not view.deleted
            else []
        )
        return ExecutionReport(schedule=view, upcoming=future, executions=ordered)

    async def executions_overview(
        self,
        status: ScheduleFilter | str = ScheduleFilter.ACTIVE,
        *,
        limit: int = 5,
        upcoming: int = 1,
    ) -> list[ExecutionReport]:
        """:meth:`executions` for every schedule :meth:`list` returns with ``status``."""
        views = await self.list(status)
        return list(
            await asyncio.gather(
                *(self.executions(v.id, limit=limit, upcoming=upcoming) for v in views)
            )
        )

    # ================================================================== internals
    async def _describe(self, schedule_id: str) -> ScheduleDescription:
        try:
            return await self._sc.describe(schedule_id)
        except RPCError as err:
            if err.status == RPCStatusCode.NOT_FOUND:
                raise ScheduleNotFoundError(f"schedule {schedule_id!r} not found") from err
            raise

    async def _describe_live(self, schedule_id: str) -> ScheduleDescription:
        """Describe, refusing soft-deleted schedules (spec 003 FR-9)."""
        if schedule_id.upper().startswith(DELETED_PREFIX):
            raise ScheduleDeletedError(
                f"{schedule_id!r} is soft-deleted; restore() it before using it"
            )
        desc = await self._describe(schedule_id)
        meta = self._meta(desc)
        if meta is not None and meta.deleted is not None:
            raise ScheduleDeletedError(f"{schedule_id!r} is soft-deleted; restore() it first")
        return desc

    def _meta(self, desc: ScheduleDescription) -> ManagedMeta | None:
        action = desc.schedule.action
        if not isinstance(action, ScheduleActionStartWorkflow):
            return None
        raw = _decode_memo(action.memo, desc).get(META_KEY)
        if raw is None:
            return None
        try:
            return ManagedMeta.model_validate(raw)
        except ValidationError:
            return None

    def _view(self, desc: ScheduleDescription) -> ScheduleView:
        meta = self._meta(desc)
        sched, info, state = desc.schedule, desc.info, desc.schedule.state
        action = sched.action
        is_wf = isinstance(action, ScheduleActionStartWorkflow)
        deleted = desc.id.upper().startswith(DELETED_PREFIX) or bool(meta and meta.deleted)
        active = not state.paused
        recurrence = meta.recurrence if meta else None
        tz = meta.timezone if meta else sched.spec.time_zone_name
        starts = [r.started_at for r in info.recent_actions if r.started_at]
        return ScheduleView(
            id=desc.id,
            name=meta.name if meta else desc.id,
            workflow=action.workflow if is_wf else type(action).__name__,
            task_queue=action.task_queue if is_wf else "",
            recurrence=recurrence,
            summary=recurrence.describe(tz or "UTC") if recurrence else _raw_summary(sched.spec),
            timezone=tz,
            active=active,
            deleted=deleted,
            original_id=meta.deleted.original_id if meta and meta.deleted else None,
            deleted_at=meta.deleted.deleted_at if meta and meta.deleted else None,
            note=meta.note if meta else state.note,
            next_run=(
                info.next_action_times[0]
                if active and not deleted and info.next_action_times
                else None
            ),
            last_run=max(starts) if starts else None,
            remaining_runs=state.remaining_actions if state.limited_actions else None,
            managed=meta is not None,
        )

    async def _all_views(self) -> list[ScheduleView]:
        ids = await self._sc.list_schedule_ids()

        async def one(sid: str) -> ScheduleView | None:
            try:
                return await self.get(sid)
            except ScheduleNotFoundError:  # listed but already gone (eventual consistency)
                return None

        return [v for v in await asyncio.gather(*(one(i) for i in ids)) if v is not None]

    async def _conflicts(
        self, name: str, workflow: str, trigger: Any, *, exclude_id: str | None
    ) -> list[ScheduleView]:
        """Same name (case-insensitive), or same workflow + recurrence + time zone."""
        key = name.casefold()
        out = []
        for v in await self.list(ScheduleFilter.ALL):
            if v.id == exclude_id:
                continue
            same_name = v.name.casefold() == key
            same_trigger = (
                v.managed
                and v.recurrence is not None
                and v.workflow == workflow
                and v.recurrence == trigger.recurrence
                and (v.timezone or "UTC") == trigger.timezone
            )
            if same_name or same_trigger:
                out.append(v)
        return out

    async def _free_id(self, base: str) -> str:
        if not await self._sc.exists(base):
            return base
        n = 2
        while await self._sc.exists(f"{base}-{n}"):
            n += 1
        return f"{base}-{n}"

    async def _resolve_deleted(self, schedule_id: str) -> str:
        if schedule_id.upper().startswith(DELETED_PREFIX):
            return schedule_id
        matches = [v for v in await self.list_deleted() if v.original_id == schedule_id]
        if not matches:
            raise ScheduleNotFoundError(f"no soft-deleted schedule for id {schedule_id!r}")
        if len(matches) > 1:
            raise ScheduleConflictError(
                f"several deleted copies of {schedule_id!r}; restore one by its DELETED- id",
                matches,
            )
        return matches[0].id

    async def _move(
        self,
        desc: ScheduleDescription,
        new_id: str,
        meta: ManagedMeta,
        *,
        paused: bool,
        note: str,
    ) -> None:
        """Re-create ``desc``'s schedule under ``new_id`` with ``meta``, then delete the old
        one (rolled back if the delete fails). Temporal has no schedule rename."""
        sched = desc.schedule
        action = copy.copy(sched.action)
        if isinstance(action, ScheduleActionStartWorkflow):
            memo = _decode_memo(action.memo, desc)
            memo[META_KEY] = meta.model_dump(mode="json")
            action.memo = memo
        old = sched.state
        state = ScheduleState(
            note=note,
            paused=paused,
            limited_actions=old.limited_actions,
            remaining_actions=old.remaining_actions,
        )
        await self._sc.client.create_schedule(
            new_id, replace(sched, action=action, state=state)
        )
        try:
            await self._sc.delete(desc.id)
        except Exception:
            await self._sc.delete(new_id)
            raise


def _decode_memo(memo: Any, desc: ScheduleDescription) -> dict[str, Any]:
    """Action memo from ``describe()`` holds raw Payloads; decode them to Python values."""
    if not memo:
        return {}
    conv = desc.data_converter.payload_converter
    return {k: conv.from_payload(v) if isinstance(v, Payload) else v for k, v in memo.items()}


def _scheduled_from_id(workflow_id: str) -> datetime | None:
    """Scheduled runs get ``-<action time>`` appended to their workflow id
    (https://docs.temporal.io/schedule#action)."""
    m = _SCHEDULED_SUFFIX.search(workflow_id)
    return datetime.fromisoformat(m.group(1).replace("Z", "+00:00")) if m else None


def _raw_summary(spec: Any) -> str:
    parts = []
    if spec.cron_expressions:
        parts.append("cron " + ", ".join(spec.cron_expressions))
    if spec.calendars:
        parts.append(f"{len(spec.calendars)} calendar rule(s)")
    if spec.intervals:
        parts.append(", ".join(f"every {i.every}" for i in spec.intervals))
    return "; ".join(parts) or "no trigger"
