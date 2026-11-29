"""Tests for spec 003 — ScheduleManager + schedule models. In-memory fake of the SDK client."""

from __future__ import annotations

import asyncio
import copy
import re
from dataclasses import replace
from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from temporalio.api.common.v1 import Payload
from temporalio.client import (
    ScheduleActionExecutionStartWorkflow,
    ScheduleActionResult,
    ScheduleInfo,
    ScheduleState,
    ScheduleUpdateInput,
    WorkflowExecutionStatus,
)
from temporalio.converter import DataConverter
from temporalio.service import RPCError, RPCStatusCode

from app.schedule_manager import (
    ScheduleConflictError,
    ScheduleDeletedError,
    ScheduleManager,
    ScheduleNotFoundError,
)
from app.schedule_models import (
    Cron,
    Daily,
    Interval,
    Monthly,
    MonthlyWeekday,
    Once,
    ScheduleChanges,
    ScheduleRequest,
    Weekday,
    Weekly,
    Yearly,
    build_spec,
    slugify,
)
from app.temporal_schedule_client import TemporalScheduleClient

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
DC = DataConverter.default


def run(coro):
    return asyncio.run(coro)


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


@pytest.fixture
def env():
    fake = FakeTemporal()
    return fake, ScheduleManager(TemporalScheduleClient(fake))


def req(name="Weekly report", **kw):
    base = dict(name=name, workflow="ReportWf", task_queue="q",
                recurrence=Weekly(days=[Weekday.MON], at=time(9)), timezone="Europe/Paris")
    base.update(kw)
    return ScheduleRequest(**base)


# ------------------------------------------------------------------ FR-1 models
@pytest.mark.parametrize("bad", [
    {"id": "DELETED-x"}, {"id": "deleted-x"}, {"id": "has space"}, {"id": "-lead"},
    {"timezone": "Mars/Base"},
    {"starts_at": datetime(2026, 1, 1)},
    {"starts_at": NOW, "ends_at": NOW},
    {"name": "   "},
    {"max_runs": 0},
])
def test_request_validation_fr1(bad):
    with pytest.raises(ValidationError):
        req(**bad)


def test_slugify_fr1():
    assert slugify("Weekly Report!  (EU)") == "weekly-report-eu"
    assert slugify("Deleted-things").startswith("s-")
    with pytest.raises(ValueError):
        slugify("!!!")


# ------------------------------------------------------------------ FR-2 recurrences
def test_weekday_parsing_fr2():
    assert Weekday("Monday") is Weekday.MON and Weekday("SUN").temporal == 0
    assert Weekly(days=["wed", "mon", "mon"], at="09:30").days == [Weekday.MON, Weekday.WED]


@pytest.mark.parametrize("rec,text", [
    (Daily(at=time(7)), "Daily at 07:00 (UTC)"),
    (Daily(at=time(7), weekdays_only=True), "Every weekday (Mon–Fri) at 07:00 (UTC)"),
    (Weekly(days=["mon", "fri"], at=time(9, 30)), "Weekly on Mon, Fri at 09:30 (UTC)"),
    (Monthly(day=15, at=time(8)), "Monthly on day 15 at 08:00 (UTC)"),
    (MonthlyWeekday(week=2, weekday="tue", at=time(8)), "Monthly on the 2nd Tue at 08:00 (UTC)"),
    (Yearly(month=3, day=1, at=time(0)), "Annually on Mar 1 at 00:00 (UTC)"),
    (Interval(every=timedelta(minutes=15)), "Every 15 minutes"),
    (Cron(expression="0  9 * * 1-5"), "Cron '0 9 * * 1-5' (UTC)"),
    (Once(at=datetime(2027, 1, 5, 10, 0)), "Once on 2027-01-05 10:00 (UTC)"),
])
def test_describe_fr2(rec, text):
    assert rec.describe() == text


def test_monthly_weekday_spec_fr2():
    spec = build_spec(MonthlyWeekday(week=3, weekday="fri", at=time(8)), "Europe/Paris")
    cal = spec.calendars[0]
    assert (cal.day_of_month[0].start, cal.day_of_month[0].end) == (15, 21)
    assert cal.day_of_week[0].start == 5 and cal.hour[0].start == 8
    assert spec.time_zone_name == "Europe/Paris"


def test_other_specs_fr2():
    assert build_spec(Cron(expression="0 9 * * *"), "UTC").cron_expressions == ["0 9 * * *"]
    assert build_spec(Interval(every=timedelta(hours=1)), "UTC").intervals[0].every == timedelta(hours=1)
    once = build_spec(Once(at=datetime(2027, 1, 5, 10, tzinfo=UTC)), "Europe/Paris").calendars[0]
    assert (once.year[0].start, once.hour[0].start) == (2027, 11)  # converted to Paris time
    with pytest.raises(ValidationError):
        Yearly(month=2, day=30, at=time(0))
    with pytest.raises(ValidationError):
        MonthlyWeekday(week=5, weekday="mon", at=time(0))


def test_recurrence_json_roundtrip_fr2():
    r = ScheduleRequest.model_validate({
        "name": "x", "workflow": "W", "task_queue": "q",
        "recurrence": {"kind": "weekly", "days": ["Tuesday"], "at": "10:15"},
    })
    assert r.recurrence == Weekly(days=[Weekday.TUE], at=time(10, 15))


# ------------------------------------------------------------------ FR-3 read
def test_list_filters_fr3(env):
    fake, m = env
    run(m.create(req("A")))
    run(m.create(req("B", recurrence=Daily(at=time(1)), active=False)))
    run(m.create(req("C", recurrence=Daily(at=time(2)))))
    run(m.soft_delete("c"))
    assert [v.id for v in run(m.list())] == ["a"]
    assert [v.id for v in run(m.list("inactive"))] == ["b"]
    assert [v.id for v in run(m.list("all"))] == ["a", "b"]
    assert [v.id for v in run(m.list_deleted())] == ["DELETED-c"]
    assert run(m.get("DELETED-c")).deleted


def test_view_fields_fr3(env):
    _, m = env
    v = run(m.create(req(note="for finance", max_runs=3)))
    assert v.id == "weekly-report" and v.name == "Weekly report" and v.managed
    assert v.summary == "Weekly on Mon at 09:00 (Europe/Paris)"
    assert v.note == "for finance" and v.remaining_runs == 3 and v.next_run is not None


def test_get_unknown_fr3(env):
    with pytest.raises(ScheduleNotFoundError):
        run(env[1].get("nope"))


# ------------------------------------------------------------------ FR-4 create
def test_create_blocks_same_name_fr4(env):
    _, m = env
    run(m.create(req()))
    with pytest.raises(ScheduleConflictError) as e:
        run(m.create(req("WEEKLY REPORT", recurrence=Daily(at=time(5)), id="other")))
    assert e.value.conflicts[0].id == "weekly-report"


def test_create_blocks_same_workflow_and_trigger_fr4(env):
    _, m = env
    run(m.create(req()))
    with pytest.raises(ScheduleConflictError):
        run(m.create(req("Another name")))
    # same trigger but a different workflow is fine
    assert run(m.create(req("Another name", workflow="OtherWf"))).id == "another-name"


def test_create_force_suffixes_id_fr4(env):
    _, m = env
    run(m.create(req()))
    assert run(m.create(req(), force=True)).id == "weekly-report-2"
    assert run(m.create(req(), force=True)).id == "weekly-report-3"


def test_create_existing_explicit_id_always_refused_fr4(env):
    _, m = env
    run(m.create(req(id="rep")))
    with pytest.raises(ScheduleConflictError):
        run(m.create(req("Other", id="rep", recurrence=Daily(at=time(3))), force=True))


def test_create_slug_taken_by_other_name_fr4(env):
    _, m = env
    run(m.create(req("Something", id="weekly-report", recurrence=Daily(at=time(3)))))
    with pytest.raises(ScheduleConflictError):
        run(m.create(req()))
    assert run(m.create(req(), force=True)).id == "weekly-report-2"


def test_create_maps_to_temporal_fr4(env):
    fake, m = env
    run(m.create(req(args=[1, "x"], active=False, max_runs=2, overlap="allow_all")))
    s = fake.schedules["weekly-report"]
    assert list(s.action.args) == [1, "x"] and s.action.task_queue == "q"
    assert s.state.paused and s.state.limited_actions and s.state.remaining_actions == 2
    assert s.policy.overlap.name == "ALLOW_ALL"
    assert s.action.memo["schedule_manager"]["name"] == "Weekly report"


# ------------------------------------------------------------------ FR-5 modify
def test_update_changes_only_given_fields_fr5(env):
    fake, m = env
    run(m.create(req(args=["a"], note="n1")))
    v = run(m.update("weekly-report", ScheduleChanges(
        name="Weekly report EU", recurrence=Monthly(day=1, at=time(6)))))
    assert v.id == "weekly-report" and v.name == "Weekly report EU"
    assert v.summary == "Monthly on day 1 at 06:00 (Europe/Paris)" and v.note == "n1"
    s = fake.schedules["weekly-report"]
    assert list(s.action.args) == ["a"]  # args untouched
    assert s.spec.calendars[0].day_of_month[0].start == 1


def test_update_args_queue_overlap_bounds_fr5(env):
    fake, m = env
    run(m.create(req(ends_at=NOW + timedelta(days=30))))
    run(m.update("weekly-report", ScheduleChanges(
        args=[42], task_queue="q2", overlap="buffer_one", ends_at=None)))
    s = fake.schedules["weekly-report"]
    assert list(s.action.args) == [42] and s.action.task_queue == "q2"
    assert s.policy.overlap.name == "BUFFER_ONE" and s.spec.end_at is None


def test_update_conflict_and_force_fr5(env):
    _, m = env
    run(m.create(req("A")))
    run(m.create(req("B", recurrence=Daily(at=time(1)))))
    # renaming to its own name (other case) is not a conflict
    assert run(m.update("a", ScheduleChanges(name="a"))).name == "a"
    with pytest.raises(ScheduleConflictError):
        run(m.update("b", ScheduleChanges(name="A")))
    assert run(m.update("b", ScheduleChanges(name="A"), force=True)).name == "A"


# ------------------------------------------------------------------ FR-6/7/9 toggle, run, deleted
def test_toggle_fr6(env):
    _, m = env
    run(m.create(req()))
    assert run(m.deactivate("weekly-report")).active is False
    assert run(m.set_active("weekly-report", True)).active is True


def test_run_now_fr7(env):
    fake, m = env
    run(m.create(req(active=False)))
    run(m.run_now("weekly-report"))
    assert fake.triggers == ["weekly-report"]


def test_deleted_is_inert_fr9(env):
    fake, m = env
    run(m.create(req()))
    run(m.soft_delete("weekly-report"))
    for call in (lambda: m.activate("DELETED-weekly-report"),
                 lambda: m.run_now("DELETED-weekly-report"),
                 lambda: m.update("DELETED-weekly-report", ScheduleChanges(name="x"))):
        with pytest.raises(ScheduleDeletedError):
            run(call())
    assert fake.triggers == []


# ------------------------------------------------------------------ FR-8/10 soft delete & restore
def test_soft_delete_fr8(env):
    fake, m = env
    run(m.create(req()))
    d = run(m.soft_delete("weekly-report", reason="replaced"))
    assert "weekly-report" not in fake.schedules
    assert d.id == "DELETED-weekly-report" and d.deleted and not d.active
    assert d.original_id == "weekly-report" and d.name == "Weekly report"
    note = fake.schedules["DELETED-weekly-report"].state.note
    assert note.startswith("DELETED ") and "'Weekly report'" in note and "replaced" in note


def test_soft_delete_twice_gets_timestamped_id_fr8(env):
    _, m = env
    run(m.create(req()))
    run(m.soft_delete("weekly-report"))
    run(m.create(req()))
    d2 = run(m.soft_delete("weekly-report"))
    assert re.fullmatch(r"DELETED-weekly-report-\d{8}T\d{6}Z", d2.id)


def test_soft_delete_rolls_back_when_delete_fails_fr8(env):
    fake, m = env
    run(m.create(req()))
    fake.fail_delete.add("weekly-report")
    with pytest.raises(RPCError):
        run(m.soft_delete("weekly-report"))
    assert set(fake.schedules) == {"weekly-report"}


def test_restore_previous_state_fr10(env):
    _, m = env
    run(m.create(req(active=False)))
    run(m.soft_delete("weekly-report"))
    v = run(m.restore("weekly-report"))  # by original id
    assert v.id == "weekly-report" and v.active is False and not v.deleted
    assert v.name == "Weekly report" and run(m.list_deleted()) == []
    run(m.soft_delete("weekly-report"))
    assert run(m.restore("DELETED-weekly-report", active=True)).active is True


def test_restore_refused_when_id_reused_fr10(env):
    _, m = env
    run(m.create(req()))
    run(m.soft_delete("weekly-report"))
    run(m.create(req()))
    with pytest.raises(ScheduleConflictError):
        run(m.restore("DELETED-weekly-report"))


def test_restore_ambiguous_original_id_fr10(env):
    _, m = env
    for _ in range(2):
        run(m.create(req()))
        run(m.soft_delete("weekly-report"))
    with pytest.raises(ScheduleConflictError):
        run(m.restore("weekly-report"))


# ------------------------------------------------------------------ FR-11 executions
def _wf(wid, start, status=WorkflowExecutionStatus.COMPLETED):
    return SimpleNamespace(id=wid, run_id="r", workflow_type="ReportWf", status=status,
                           start_time=start, close_time=start + timedelta(minutes=1))


def test_executions_newest_first_with_next_fr11(env):
    fake, m = env
    run(m.create(req()))
    t1, t2 = NOW - timedelta(days=14), NOW - timedelta(days=7)
    fake.workflows += [
        ("weekly-report", _wf(f"weekly-report-{t1:%Y-%m-%dT%H:%M:%SZ}", t1)),
        ("weekly-report", _wf(f"weekly-report-{t2:%Y-%m-%dT%H:%M:%SZ}", t2,
                              WorkflowExecutionStatus.FAILED)),
    ]
    r = run(m.executions("weekly-report"))
    assert [e.started_at for e in r.executions] == [t2, t1]
    assert r.executions[0].status == "FAILED" and r.executions[0].scheduled_at == t2
    assert r.next_run == NOW + timedelta(days=1)


def test_executions_on_deleted_and_inactive_fr11(env):
    fake, m = env
    run(m.create(req()))
    fake.workflows.append(("weekly-report", _wf("weekly-report-2026-11-23T08:00:00Z", NOW)))
    run(m.deactivate("weekly-report"))
    assert run(m.executions("weekly-report")).upcoming == []
    run(m.soft_delete("weekly-report"))
    r = run(m.executions("DELETED-weekly-report"))
    assert len(r.executions) == 1 and r.upcoming == [] and r.schedule.deleted


def test_executions_includes_fresh_recent_action_fr11(env):
    fake, m = env
    run(m.create(req()))
    run(m.run_now("weekly-report"))  # in recent_actions, not yet in visibility
    (e,) = run(m.executions("weekly-report")).executions
    assert e.scheduled_at == NOW and e.status == "UNKNOWN"


def test_executions_overview_fr11(env):
    _, m = env
    run(m.create(req("A")))
    run(m.create(req("B", recurrence=Daily(at=time(1)))))
    assert [r.schedule.id for r in run(m.executions_overview())] == ["a", "b"]


def test_unmanaged_schedule_listed_fr3(env):
    fake, m = env
    sc = TemporalScheduleClient(fake)
    run(sc.create_schedule("raw", "W", task_queue="q", spec=sc.cron_spec("0 1 * * *")))
    (v,) = run(m.list())
    assert v.managed is False and v.name == "raw" and v.summary == "cron 0 1 * * *"
    d = run(m.soft_delete("raw"))
    assert run(m.restore(d.id)).id == "raw"
    assert isinstance(fake.schedules["raw"].state, ScheduleState)
