"""Tests for spec 002 — Temporal schedule client. No server: the SDK client/handle are faked."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from temporalio.client import (
    Schedule,
    ScheduleActionExecutionStartWorkflow,
    ScheduleActionResult,
    ScheduleActionStartWorkflow,
    ScheduleBackfill,
    ScheduleInfo,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleRange,
    ScheduleSpec,
    ScheduleState,
    ScheduleUpdateInput,
    WorkflowExecutionStatus,
)

from app.temporal_schedule_client import (
    TemporalScheduleClient,
    TemporalSettings,
)

T0 = datetime(2026, 11, 29, 6, 0, tzinfo=UTC)


def run(coro):
    return asyncio.run(coro)


def _schedule(paused=False, limited=False, remaining=0) -> Schedule:
    return Schedule(
        action=ScheduleActionStartWorkflow("Wf", args=["a"], id="wf", task_queue="q"),
        spec=ScheduleSpec(cron_expressions=["0 6 * * *"]),
        policy=SchedulePolicy(),
        state=ScheduleState(note="n", paused=paused, limited_actions=limited,
                            remaining_actions=remaining),
    )


def _info(recent=(), running=(), next_times=(T0 + timedelta(days=1),)) -> ScheduleInfo:
    return ScheduleInfo(
        num_actions=3, num_actions_missed_catchup_window=1, num_actions_skipped_overlap=2,
        running_actions=list(running), recent_actions=list(recent),
        next_action_times=list(next_times), created_at=T0, last_updated_at=None,
    )


class FakeHandle:
    def __init__(self, desc):
        self.desc = desc
        self.calls: list[tuple] = []
        self.updated: Schedule | None = None

    async def describe(self):
        return self.desc

    async def update(self, updater):
        result = updater(ScheduleUpdateInput(description=self.desc))
        self.updated = result.schedule

    async def pause(self, *, note=None):
        self.calls.append(("pause", note))

    async def unpause(self, *, note=None):
        self.calls.append(("unpause", note))

    async def trigger(self, *, overlap=None):
        self.calls.append(("trigger", overlap))

    async def delete(self):
        self.calls.append(("delete",))

    async def backfill(self, *b):
        self.calls.append(("backfill", b))


class FakeClient:
    def __init__(self, desc=None, workflows=()):
        self.h = FakeHandle(desc)
        self.created = None
        self.queries: list = []
        self.workflows = list(workflows)

    def get_schedule_handle(self, schedule_id):
        return self.h

    async def create_schedule(self, schedule_id, schedule, **kw):
        self.created = (schedule_id, schedule, kw)
        return self.h

    def list_workflows(self, query, limit=None):
        self.queries.append((query, limit))
        wfs = self.workflows

        async def gen():
            for w in wfs:
                yield w

        return gen()


def make_desc(schedule=None, info=None):
    # ScheduleDescription is built from a proto in the SDK; a namespace with the same
    # attributes is enough for the wrapper.
    return SimpleNamespace(id="s", schedule=schedule or _schedule(), info=info or _info())


# ---------------------------------------------------------------- FR-1
def test_settings_defaults_fr1():
    s = TemporalSettings.from_env({})
    assert (s.address, s.namespace) == ("localhost:7233", "default")


def test_settings_env_override_fr1():
    s = TemporalSettings.from_env({"TEMPORAL_ADDRESS": "t:1", "TEMPORAL_NAMESPACE": "ns"})
    assert (s.address, s.namespace) == ("t:1", "ns")


# ---------------------------------------------------------------- FR-2
def test_create_schedule_builds_spec_policy_state_fr2():
    fc = FakeClient()
    sc = TemporalScheduleClient(fc)
    spec = sc.interval_spec(timedelta(minutes=5), time_zone_name="Europe/Paris")
    run(sc.create_schedule(
        "sid", "Wf", 1, 2, task_queue="q", spec=spec,
        overlap=ScheduleOverlapPolicy.BUFFER_ONE, catchup_window=timedelta(minutes=1),
        pause_on_failure=True, paused=True, note="hi", remaining_actions=4,
        trigger_immediately=True,
    ))
    sid, sched, kw = fc.created
    assert sid == "sid"
    assert sched.action.id == "sid" and list(sched.action.args) == [1, 2]
    assert sched.action.task_queue == "q"
    assert sched.spec.intervals[0].every == timedelta(minutes=5)
    assert sched.spec.time_zone_name == "Europe/Paris"
    assert sched.policy == SchedulePolicy(ScheduleOverlapPolicy.BUFFER_ONE,
                                          timedelta(minutes=1), True)
    assert sched.state == ScheduleState(note="hi", paused=True, limited_actions=True,
                                        remaining_actions=4)
    assert kw["trigger_immediately"] is True


def test_create_unlimited_by_default_fr2():
    fc = FakeClient()
    run(TemporalScheduleClient(fc).create_schedule(
        "sid", "Wf", task_queue="q", spec=TemporalScheduleClient.cron_spec("0 6 * * *")))
    st = fc.created[1].state
    assert st.limited_actions is False and fc.created[1].spec.cron_expressions == ["0 6 * * *"]


def test_calendar_builder_defaults_fr2():
    cal = TemporalScheduleClient.calendar(hour=[ScheduleRange(9)], minute=[ScheduleRange(30)])
    assert cal.hour[0].start == 9 and cal.minute[0].start == 30 and cal.second[0].start == 0


# ---------------------------------------------------------------- FR-5
def test_update_spec_only_changes_spec_fr5():
    fc = FakeClient(make_desc())
    new = TemporalScheduleClient.cron_spec("*/5 * * * *")
    run(TemporalScheduleClient(fc).update_spec("s", new))
    assert fc.h.updated.spec is new
    assert fc.h.updated.action == fc.h.desc.schedule.action


def test_update_args_fr5():
    fc = FakeClient(make_desc())
    run(TemporalScheduleClient(fc).update_workflow_args("s", "x", "y"))
    assert list(fc.h.updated.action.args) == ["x", "y"]
    assert fc.h.updated.spec == fc.h.desc.schedule.spec


def test_update_policy_keeps_unset_fields_fr5():
    fc = FakeClient(make_desc())
    run(TemporalScheduleClient(fc).update_policy("s", overlap=ScheduleOverlapPolicy.ALLOW_ALL))
    assert fc.h.updated.policy.overlap == ScheduleOverlapPolicy.ALLOW_ALL
    assert fc.h.updated.policy.pause_on_failure is False


# ---------------------------------------------------------------- FR-6/7/8
def test_pause_unpause_trigger_delete_fr6_fr7_fr8():
    fc = FakeClient()
    sc = TemporalScheduleClient(fc)
    run(sc.pause("s", "maint"))
    run(sc.unpause("s", "done"))
    run(sc.trigger("s", ScheduleOverlapPolicy.ALLOW_ALL))
    run(sc.delete("s"))
    assert fc.h.calls == [("pause", "maint"), ("unpause", "done"),
                          ("trigger", ScheduleOverlapPolicy.ALLOW_ALL), ("delete",)]


# ---------------------------------------------------------------- FR-9
def test_backfill_valid_fr9():
    fc = FakeClient()
    run(TemporalScheduleClient(fc).backfill("s", T0 - timedelta(hours=2), T0))
    (name, (b,)), = fc.h.calls
    assert name == "backfill" and b.overlap == ScheduleOverlapPolicy.ALLOW_ALL


@pytest.mark.parametrize("start,end", [
    (datetime(2026, 1, 1), datetime(2026, 1, 2)),          # naive
    (T0, T0),                                              # empty range
    (T0, T0 - timedelta(minutes=1)),                       # reversed
])
def test_backfill_rejects_bad_ranges_fr9(start, end):
    fc = FakeClient()
    with pytest.raises(ValueError):
        run(TemporalScheduleClient(fc).backfill("s", start, end))
    assert fc.h.calls == []


def test_create_validates_initial_backfill_fr9():
    with pytest.raises(ValueError):
        run(TemporalScheduleClient(FakeClient()).create_schedule(
            "s", "Wf", task_queue="q", spec=ScheduleSpec(),
            backfill=[ScheduleBackfill(start_at=T0, end_at=T0)]))


# ---------------------------------------------------------------- FR-10
def test_execution_log_merges_recent_and_running_fr10():
    a1 = ScheduleActionExecutionStartWorkflow("wf-1", "r1")
    a2 = ScheduleActionExecutionStartWorkflow("wf-2", "r2")
    a3 = ScheduleActionExecutionStartWorkflow("wf-3", "r3")
    recent = [ScheduleActionResult(T0 + timedelta(hours=1), T0 + timedelta(hours=1), a2),
              ScheduleActionResult(T0, T0 + timedelta(seconds=3), a1)]
    fc = FakeClient(make_desc(info=_info(recent=recent, running=[a2, a3])))
    log = run(TemporalScheduleClient(fc).execution_log("s"))
    assert [r.workflow_id for r in log] == ["wf-1", "wf-2", "wf-3"]
    assert [r.running for r in log] == [False, True, True]
    assert log[2].scheduled_at is None


def test_workflow_executions_query_fr10():
    wf = SimpleNamespace(id="wf-1", run_id="r1", workflow_type="Wf",
                         status=WorkflowExecutionStatus.COMPLETED, start_time=T0, close_time=T0)
    fc = FakeClient(workflows=[wf])
    runs = run(TemporalScheduleClient(fc).workflow_executions(
        "s", limit=5, extra_query="ExecutionStatus = 'Failed'"))
    assert fc.queries == [("TemporalScheduledById = 's' AND (ExecutionStatus = 'Failed')", 5)]
    assert runs[0].status == WorkflowExecutionStatus.COMPLETED


def test_workflow_executions_rejects_quote_fr10():
    with pytest.raises(ValueError):
        run(TemporalScheduleClient(FakeClient()).workflow_executions("a'b"))


# ---------------------------------------------------------------- FR-11
def test_upcoming_runs_limits_count_fr11():
    times = [T0 + timedelta(days=i) for i in range(1, 6)]
    fc = FakeClient(make_desc(info=_info(next_times=times)))
    assert run(TemporalScheduleClient(fc).upcoming_runs("s", 3)) == times[:3]


def test_status_ready_fr11():
    st = run(TemporalScheduleClient(FakeClient(make_desc())).status("s"))
    assert st.ready and st.next_run == T0 + timedelta(days=1)
    assert (st.num_actions, st.num_actions_missed_catchup_window,
            st.num_actions_skipped_overlap) == (3, 1, 2)


@pytest.mark.parametrize("schedule,info", [
    (_schedule(paused=True), _info()),
    (_schedule(limited=True, remaining=0), _info()),
    (_schedule(), _info(next_times=())),
])
def test_status_not_ready_fr11(schedule, info):
    st = run(TemporalScheduleClient(FakeClient(make_desc(schedule, info))).status("s"))
    assert st.ready is False
