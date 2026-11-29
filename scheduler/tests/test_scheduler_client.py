"""Tests for spec 005 — scheduler_client SDK.

Unit tests use RecordingTransport (no server). The contract tests run the real FastAPI app
(uvicorn, in a thread) on the in-memory Temporal fake and drive it through UrllibTransport.
"""

from __future__ import annotations

import socket
import threading
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import uvicorn
from temporalio.client import WorkflowExecutionStatus

from app.api import app
from app.schedule_api import get_manager
from app.schedule_manager import ScheduleManager
from app.temporal_schedule_client import TemporalScheduleClient
from scheduler_client import (
    ConflictError,
    DeletedError,
    DryRun,
    InvalidRequestError,
    NotFoundError,
    RecordingTransport,
    SchedulerClient,
    SchedulerError,
    ServiceUnreachableError,
    TemporalUnavailableError,
    recurrence as r,
)
from tests.fake_temporal import NOW, FakeTemporal

VIEW = {"id": "weekly-report", "name": "Weekly report", "workflow": "W", "task_queue": "q",
        "summary": "Weekly on Mon at 09:00 (UTC)", "active": True, "deleted": False,
        "next_run": "2026-12-07T09:00:00Z", "managed": True}


# ------------------------------------------------------------------ FR-4 recurrence
def test_recurrence_builders_fr4():
    assert r.weekly("Mon, wednesday", "9:30") == {"kind": "weekly", "days": ["mon", "wed"],
                                                  "at": "09:30"}
    assert r.weekdays("7") == {"kind": "daily", "at": "07:00", "weekdays_only": True}
    assert r.daily("06:00") == {"kind": "daily", "at": "06:00"}
    assert r.monthly(15, "08:00")["day"] == 15
    assert r.monthly_weekday(2, "Tuesday", "08:00") == {
        "kind": "monthly_weekday", "week": 2, "weekday": "tue", "at": "08:00"}
    assert r.yearly(3, 1, "0:00")["at"] == "00:00"
    assert r.interval("15m") == {"kind": "interval", "every": "PT15M"}
    assert r.interval(timedelta(hours=1))["every"] == "PT3600S"
    assert r.cron(" 0  9 * * 1-5 ") == {"kind": "cron", "expression": "0 9 * * 1-5"}
    assert r.once(datetime(2027, 1, 5, 10)) == {"kind": "once", "at": "2027-01-05T10:00:00"}


@pytest.mark.parametrize("call", [
    lambda: r.weekly("funday", "9"), lambda: r.weekly("", "9"), lambda: r.daily("25:00"),
    lambda: r.monthly(32, "9"), lambda: r.monthly_weekday(5, "mon", "9"),
    lambda: r.interval("1w"), lambda: r.interval("0m"), lambda: r.cron("  "),
    lambda: r.yearly(13, 1, "9"),
])
def test_recurrence_rejects_bad_input_fr4(call):
    with pytest.raises(ValueError):
        call()


# ------------------------------------------------------------------ FR-6/7/8 unit (no server)
def _client(responder=None, **kw):
    t = RecordingTransport(responder or (lambda req: (200, VIEW)), **kw)
    return SchedulerClient("http://svc:1/", transport=t), t


def test_base_url_env_and_default_fr6(monkeypatch):
    monkeypatch.delenv("SCHEDULER_API_URL", raising=False)
    assert SchedulerClient().base_url == "http://localhost:8000"
    monkeypatch.setenv("SCHEDULER_API_URL", "http://env:9/")
    assert SchedulerClient().base_url == "http://env:9"
    assert SchedulerClient("http://arg:1").base_url == "http://arg:1"


def test_requests_built_fr2():
    c, t = _client()
    c.create(name="Weekly report", workflow="W", task_queue="q",
             recurrence=r.weekly("mon", "9"), args=["eu"], timezone="Europe/Paris",
             ends_at=datetime(2027, 1, 1, tzinfo=timezone.utc), active=False, force=True)
    req = t.requests[-1]
    assert (req.method, req.url, req.query) == ("POST", "http://svc:1/schedules", {"force": "true"})
    assert req.body["ends_at"] == "2027-01-01T00:00:00+00:00" and req.body["active"] is False
    assert "id" not in req.body and "note" not in req.body
    c.soft_delete("a b", reason="old")
    assert t.requests[-1].full_url == "http://svc:1/schedules/a%20b?reason=old"
    c.restore("x", active=False)
    assert t.requests[-1].query == {"active": "false"}


def test_update_only_given_fields_fr7():
    c, t = _client()
    c.update("weekly-report", name="N", ends_at=None)
    assert t.requests[-1].method == "PATCH"
    assert t.requests[-1].body == {"name": "N", "ends_at": None}
    with pytest.raises(ValueError):
        c.update("weekly-report", colour="red")
    with pytest.raises(ValueError):
        c.update("weekly-report")


def test_dry_run_transport_fr8():
    c, t = _client(dry_run=True)
    with pytest.raises(DryRun) as e:
        c.run_now("weekly-report")
    assert e.value.request.url == "http://svc:1/schedules/weekly-report/run"
    assert len(t.requests) == 1


def test_models_parse_times_fr3():
    c, _ = _client(lambda req: (200, {**VIEW, "deleted": True, "active": False,
                                      "deleted_at": "2026-11-29T10:00:00.123456+00:00"}))
    s = c.get("weekly-report")
    assert s.next_run == datetime(2026, 12, 7, 9, tzinfo=timezone.utc)
    assert s.deleted_at.tzinfo is not None and s.state == "deleted"
    assert s.raw["id"] == "weekly-report"


@pytest.mark.parametrize("status,body,exc", [
    (404, {"error": "not_found", "message": "x"}, NotFoundError),
    (409, {"error": "deleted", "message": "x"}, DeletedError),
    (503, {"error": "temporal_unavailable", "message": "x"}, TemporalUnavailableError),
    (502, {"error": "temporal_error", "message": "x"}, TemporalUnavailableError),
    (500, {"detail": "boom"}, SchedulerError),
])
def test_error_mapping_fr5(status, body, exc):
    c, _ = _client(lambda req: (status, body))
    with pytest.raises(exc) as e:
        c.get("x")
    assert e.value.status == status


def test_unreachable_fr5():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with pytest.raises(ServiceUnreachableError) as e:
        SchedulerClient(f"http://127.0.0.1:{port}", timeout=2).health()
    assert e.value.status is None


# ------------------------------------------------------------------ FR-9 contract (real app)
class _Holder:
    mgr: ScheduleManager | None = None
    fake: FakeTemporal | None = None


@pytest.fixture(scope="module")
def server():
    holder = _Holder()
    app.dependency_overrides[get_manager] = lambda: holder.mgr
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not srv.started:
        assert time.monotonic() < deadline, "uvicorn did not start"
        time.sleep(0.02)
    yield holder, f"http://127.0.0.1:{port}"
    srv.should_exit = True
    thread.join(5)
    app.dependency_overrides.clear()


@pytest.fixture
def api(server):
    holder, url = server
    holder.fake = FakeTemporal()
    holder.mgr = ScheduleManager(TemporalScheduleClient(holder.fake))
    return SchedulerClient(url, timeout=5), holder.fake


def _weekly(c, **kw):
    return c.create(name="Weekly report", workflow="ReportWorkflow", task_queue="reports",
                    recurrence=r.weekly("mon,wed", "09:30"), timezone="Europe/Paris", **kw)


def test_contract_create_read_update_fr9(api):
    c, _ = api
    assert c.health()["status"] == "ok"
    s = _weekly(c, args=["eu-west"], note="finance")
    assert (s.id, s.summary) == ("weekly-report", "Weekly on Mon, Wed at 09:30 (Europe/Paris)")
    assert s.next_run.tzinfo is not None and s.note == "finance"
    assert [x.id for x in c.list()] == ["weekly-report"]
    assert c.list("inactive") == [] and len(c.list("all")) == 1
    s = c.update("weekly-report", name="Weekly report (EU)",
                 recurrence=r.monthly_weekday(2, "tue", "08:00"))
    assert s.name == "Weekly report (EU)" and s.summary.startswith("Monthly on the 2nd Tue")
    assert c.get("weekly-report").name == "Weekly report (EU)"


def test_contract_conflict_and_validation_fr9(api):
    c, _ = api
    _weekly(c)
    with pytest.raises(ConflictError) as e:
        _weekly(c)
    assert e.value.conflicts[0].id == "weekly-report" and e.value.status == 409
    assert _weekly(c, force=True).id == "weekly-report-2"
    with pytest.raises(InvalidRequestError) as e:
        c.create(name="X", workflow="W", task_queue="q", recurrence=r.daily("9"),
                 timezone="Mars/Base")
    assert any(f == "timezone" for f, _ in e.value.errors)
    with pytest.raises(NotFoundError):
        c.get("nope")


def test_contract_lifecycle_fr9(api):
    c, fake = api
    _weekly(c)
    assert c.deactivate("weekly-report").active is False
    assert c.set_active("weekly-report", True).active is True
    assert c.activate("weekly-report").state == "active"
    assert c.run_now("weekly-report") == {"schedule_id": "weekly-report", "status": "triggered"}
    assert fake.triggers == ["weekly-report"]
    d = c.soft_delete("weekly-report", reason="replaced")
    assert d.id == "DELETED-weekly-report" and d.state == "deleted" and d.deleted_at
    assert c.list("all") == [] and [x.id for x in c.list_deleted()] == [d.id]
    with pytest.raises(DeletedError):
        c.run_now(d.id)
    back = c.restore("weekly-report", active=False)
    assert back.id == "weekly-report" and back.active is False


def test_contract_executions_fr9(api):
    c, fake = api
    _weekly(c)
    t = NOW - timedelta(days=7)
    fake.workflows.append(("weekly-report", SimpleNamespace(
        id=f"weekly-report-{t:%Y-%m-%dT%H:%M:%SZ}", run_id="r1", workflow_type="ReportWorkflow",
        status=WorkflowExecutionStatus.FAILED, start_time=t, close_time=t)))
    rep = c.executions("weekly-report", limit=5, upcoming=2)
    assert rep.last.status == "FAILED" and rep.last.failed
    assert rep.last.scheduled_at == t and len(rep.upcoming) == 2 and rep.next_run == rep.upcoming[0]
    (ov,) = c.overview()
    assert ov.schedule.id == "weekly-report"
