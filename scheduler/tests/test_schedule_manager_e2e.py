"""Opt-in live test of spec 003 against a real Temporal (``./start.sh start`` brings it up).

Run: ``SCHEDULER_E2E=1 uv run --extra dev pytest tests/test_schedule_manager_e2e.py``
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import time

import pytest

from app.schedule_manager import ScheduleConflictError, ScheduleDeletedError, ScheduleManager
from app.schedule_models import MonthlyWeekday, ScheduleChanges, ScheduleRequest, Weekly

pytestmark = pytest.mark.skipif(
    os.environ.get("SCHEDULER_E2E") != "1", reason="set SCHEDULER_E2E=1 to run against Temporal"
)


async def _lifecycle() -> None:
    m = await ScheduleManager.connect()
    tag = uuid.uuid4().hex[:6]
    req = ScheduleRequest(
        name=f"e2e {tag}", workflow="E2EWf", task_queue="e2e-none", args=["a"],
        recurrence=MonthlyWeekday(week=2, weekday="tue", at=time(8)), timezone="Europe/Paris",
    )
    try:
        v = await m.create(req)
        assert v.next_run is not None and v.next_run.weekday() == 1  # a Tuesday
        with pytest.raises(ScheduleConflictError):
            await m.create(req)
        v = await m.update(v.id, ScheduleChanges(recurrence=Weekly(days=["mon"], at="09:30")))
        assert v.summary.startswith("Weekly on Mon")
        assert not (await m.deactivate(v.id)).active
        await m.run_now(v.id)
        d = await m.soft_delete(v.id, reason="e2e")
        assert d.id.startswith("DELETED-") and all(x.id != v.id for x in await m.list("all"))
        with pytest.raises(ScheduleDeletedError):
            await m.run_now(d.id)
        await asyncio.sleep(1)
        assert (await m.executions(d.id)).upcoming == []
        r = await m.restore(v.id)
        assert r.id == v.id and r.active is False
    finally:
        for x in [*await m.list("all"), *await m.list_deleted()]:
            if tag in x.id:
                await m._sc.delete(x.id)


def test_lifecycle_against_temporal_e2e():
    asyncio.run(_lifecycle())
