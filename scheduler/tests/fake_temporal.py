"""In-memory fake of the Temporal SDK client for schedule tests (specs 003, 004).

Mimics the server where it matters: describe() hands action memo back as raw Payloads,
NOT_FOUND / ALREADY_EXISTS are RPCErrors, trigger() records a recent action.
"""

from __future__ import annotations

import copy
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from temporalio.api.common.v1 import Payload
from temporalio.client import (
    ScheduleActionExecutionStartWorkflow,
    ScheduleActionResult,
    ScheduleInfo,
    ScheduleUpdateInput,
)
from temporalio.converter import DataConverter
from temporalio.service import RPCError, RPCStatusCode

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
DC = DataConverter.default


# ------------------------------------------------------------------ fake Temporal SDK client
class FakeTemporal:
    def __init__(self):
        self.schedules: dict[str, object] = {}
        self.recent: dict[str, list] = {}
        self.workflows: list[tuple[str, SimpleNamespace]] = []
        self.triggers: list[str] = []
        self.fail_delete: set[str] = set()

    @staticmethod
    def _nf(sid):
        return RPCError(f"schedule {sid} not found", RPCStatusCode.NOT_FOUND, b"")

    async def create_schedule(self, sid, schedule, **kw):
        if sid in self.schedules:
            raise RPCError("exists", RPCStatusCode.ALREADY_EXISTS, b"")
        self.schedules[sid] = copy.deepcopy(schedule)
        self.recent.setdefault(sid, [])
        return self.get_schedule_handle(sid)

    def get_schedule_handle(self, sid):
        return FakeHandle(self, sid)

    async def list_schedules(self, query=None):
        ids = list(self.schedules)

        async def gen():
            for i in ids:
                yield SimpleNamespace(id=i)

        return gen()

    def list_workflows(self, query, limit=None):
        sid = re.search(r"TemporalScheduledById = '([^']+)'", query).group(1)
        rows = [w for s, w in self.workflows if s == sid][::-1][:limit]

        async def gen():
            for w in rows:
                yield w

        return gen()

    def describe(self, sid):
        if sid not in self.schedules:
            raise self._nf(sid)
        sched = copy.deepcopy(self.schedules[sid])
        act = sched.action
        if act.memo:  # the real server hands memo back as raw Payloads
            act.memo = {
                k: v if isinstance(v, Payload) else DC.payload_converter.to_payload(v)
                for k, v in act.memo.items()
            }
        info = ScheduleInfo(
            num_actions=len(self.recent[sid]), num_actions_missed_catchup_window=0,
            num_actions_skipped_overlap=0, running_actions=[],
            recent_actions=list(self.recent[sid]),
            next_action_times=[NOW + timedelta(days=1), NOW + timedelta(days=2)],
            created_at=NOW, last_updated_at=None,
        )
        return SimpleNamespace(id=sid, schedule=sched, info=info, data_converter=DC)


class FakeHandle:
    def __init__(self, fake, sid):
        self.f, self.id = fake, sid

    async def describe(self):
        return self.f.describe(self.id)

    async def update(self, updater):
        res = updater(ScheduleUpdateInput(description=self.f.describe(self.id)))
        self.f.schedules[self.id] = copy.deepcopy(res.schedule)

    def _state(self, **kw):
        s = self.f.schedules[self.id]
        self.f.schedules[self.id] = replace(s, state=replace(s.state, **kw))

    async def pause(self, *, note=None):
        self.f.describe(self.id)
        self._state(paused=True, note=note)

    async def unpause(self, *, note=None):
        self.f.describe(self.id)
        self._state(paused=False, note=note)

    async def trigger(self, *, overlap=None):
        s = self.f.schedules[self.id]
        wf_id = f"{s.action.id}-{NOW:%Y-%m-%dT%H:%M:%SZ}"
        self.f.triggers.append(self.id)
        self.f.recent[self.id].append(ScheduleActionResult(
            NOW, NOW, ScheduleActionExecutionStartWorkflow(wf_id, "r-new")))

    async def delete(self):
        if self.id in self.f.fail_delete:
            raise RPCError("boom", RPCStatusCode.UNAVAILABLE, b"")
        if self.id not in self.f.schedules:
            raise self.f._nf(self.id)
        del self.f.schedules[self.id]
