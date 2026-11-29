"""Tests for spec 004 — schedule controller API (in-memory Temporal fake, no server)."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from temporalio.client import WorkflowExecutionStatus
from temporalio.service import RPCError, RPCStatusCode

from app.api import app
from app.schedule_api import ManagerProvider, get_manager
from app.schedule_manager import ScheduleManager
from app.temporal_schedule_client import TemporalScheduleClient
from tests.fake_temporal import NOW, FakeTemporal

WEEKLY = {
    "name": "Weekly report",
    "workflow": "ReportWorkflow",
    "task_queue": "reports",
    "args": ["eu-west"],
    "recurrence": {"kind": "weekly", "days": ["mon", "wed"], "at": "09:30"},
    "timezone": "Europe/Paris",
}


@pytest.fixture
def fake():
    f = FakeTemporal()
    mgr = ScheduleManager(TemporalScheduleClient(f))
    app.dependency_overrides[get_manager] = lambda: mgr
    yield f
    app.dependency_overrides.clear()


@pytest.fixture
def client(fake):
    return TestClient(app)


def _create(client, body=WEEKLY, **params):
    return client.post("/schedules", json=body, params=params)


# ------------------------------------------------------------------ FR-1
def test_swagger_lists_schedule_routes_fr1():
    paths = TestClient(app).get("/openapi.json").json()["paths"]
    for p in ("/schedules", "/schedules/deleted", "/schedules/{schedule_id}",
              "/schedules/{schedule_id}/activate", "/schedules/{schedule_id}/deactivate",
              "/schedules/{schedule_id}/active", "/schedules/{schedule_id}/run",
              "/schedules/{schedule_id}/restore", "/schedules/{schedule_id}/executions",
              "/executions"):
        assert p in paths, p
    assert set(paths["/schedules/{schedule_id}"]) == {"get", "patch", "delete"}


def test_create_examples_in_schema_fr3():
    schema = TestClient(app).get("/openapi.json").json()
    ex = schema["paths"]["/schedules"]["post"]["requestBody"]["content"]["application/json"]["examples"]
    assert {"weekly", "monthly_weekday", "weekdays", "interval", "cron"} <= set(ex)


@pytest.mark.parametrize("name", ["weekly", "monthly_weekday", "monthly_day", "weekdays",
                                  "interval", "yearly", "once", "cron"])
def test_every_swagger_example_is_valid_fr3(client, name):
    from app.schedule_api import CREATE_EXAMPLES

    resp = _create(client, CREATE_EXAMPLES[name]["value"])
    assert resp.status_code == 201, resp.text


# ------------------------------------------------------------------ FR-2/3 read & create
def test_create_then_read_fr2_fr3(client):
    resp = _create(client)
    assert resp.status_code == 201
    body = resp.json()
    assert body["id"] == "weekly-report"
    assert body["summary"] == "Weekly on Mon, Wed at 09:30 (Europe/Paris)"
    assert body["recurrence"] == {"kind": "weekly", "days": ["mon", "wed"], "at": "09:30:00"}
    assert client.get("/schedules/weekly-report").json()["name"] == "Weekly report"
    assert [v["id"] for v in client.get("/schedules").json()] == ["weekly-report"]
    assert client.get("/schedules", params={"status": "inactive"}).json() == []
    assert len(client.get("/schedules", params={"status": "all"}).json()) == 1


def test_create_conflict_then_force_fr3_fr9(client):
    _create(client)
    resp = _create(client)
    assert resp.status_code == 409
    err = resp.json()
    assert err["error"] == "conflict" and err["conflicts"][0]["id"] == "weekly-report"
    assert _create(client, force="true").json()["id"] == "weekly-report-2"


def test_create_invalid_is_422_fr9(client):
    bad = {**WEEKLY, "id": "DELETED-x"}
    assert _create(client, bad).status_code == 422
    assert _create(client, {**WEEKLY, "recurrence": {"kind": "fortnightly"}}).status_code == 422
    assert client.get("/schedules", params={"status": "bogus"}).status_code == 422


# ------------------------------------------------------------------ FR-4 modify
def test_patch_fr4(client, fake):
    _create(client)
    resp = client.patch("/schedules/weekly-report",
                        json={"name": "Weekly report (EU)", "args": ["x"]})
    assert resp.status_code == 200
    assert resp.json()["name"] == "Weekly report (EU)"
    assert list(fake.schedules["weekly-report"].action.args) == ["x"]
    assert resp.json()["summary"].startswith("Weekly on Mon, Wed")  # recurrence untouched


def test_patch_unknown_is_404_fr9(client):
    resp = client.patch("/schedules/nope", json={"name": "x"})
    assert resp.status_code == 404 and resp.json()["error"] == "not_found"


# ------------------------------------------------------------------ FR-5/6 toggle & run
def test_toggle_fr5(client):
    _create(client)
    assert client.post("/schedules/weekly-report/deactivate").json()["active"] is False
    assert client.get("/schedules").json() == []
    assert client.post("/schedules/weekly-report/activate").json()["active"] is True
    resp = client.put("/schedules/weekly-report/active", json={"active": False})
    assert resp.json()["active"] is False


def test_run_now_fr6(client, fake):
    _create(client)
    resp = client.post("/schedules/weekly-report/run")
    assert resp.status_code == 202
    assert resp.json() == {"schedule_id": "weekly-report", "status": "triggered"}
    assert fake.triggers == ["weekly-report"]


# ------------------------------------------------------------------ FR-7 soft delete & restore
def test_soft_delete_and_restore_fr7(client):
    _create(client)
    resp = client.delete("/schedules/weekly-report", params={"reason": "replaced"})
    assert resp.status_code == 200
    d = resp.json()
    assert d["id"] == "DELETED-weekly-report" and d["deleted"] and not d["active"]
    assert client.get("/schedules", params={"status": "all"}).json() == []
    assert [v["id"] for v in client.get("/schedules/deleted").json()] == ["DELETED-weekly-report"]

    for call in (lambda: client.post("/schedules/DELETED-weekly-report/run"),
                 lambda: client.post("/schedules/DELETED-weekly-report/activate"),
                 lambda: client.patch("/schedules/DELETED-weekly-report", json={"name": "x"})):
        r = call()
        assert r.status_code == 409 and r.json()["error"] == "deleted"

    r = client.post("/schedules/weekly-report/restore", params={"active": "false"})
    assert r.status_code == 200
    assert r.json()["id"] == "weekly-report" and r.json()["active"] is False
    assert client.get("/schedules/deleted").json() == []


def test_restore_conflict_fr7_fr9(client):
    _create(client)
    client.delete("/schedules/weekly-report")
    _create(client)
    r = client.post("/schedules/DELETED-weekly-report/restore")
    assert r.status_code == 409 and r.json()["conflicts"][0]["id"] == "weekly-report"


# ------------------------------------------------------------------ FR-8 executions
def test_executions_fr8(client, fake):
    _create(client)
    t = NOW - timedelta(days=7)
    fake.workflows.append(("weekly-report", SimpleNamespace(
        id=f"weekly-report-{t:%Y-%m-%dT%H:%M:%SZ}", run_id="r1", workflow_type="ReportWorkflow",
        status=WorkflowExecutionStatus.COMPLETED, start_time=t, close_time=t)))
    body = client.get("/schedules/weekly-report/executions", params={"upcoming": 2}).json()
    assert body["executions"][0]["status"] == "COMPLETED"
    assert len(body["upcoming"]) == 2 and body["next_run"] == body["upcoming"][0]
    overview = client.get("/executions").json()
    assert [r["schedule"]["id"] for r in overview] == ["weekly-report"]


def test_executions_limits_validated_fr8(client):
    _create(client)
    assert client.get("/schedules/weekly-report/executions",
                      params={"limit": 0}).status_code == 422


# ------------------------------------------------------------------ FR-9/10 Temporal errors
def test_temporal_down_health_ok_schedules_503_fr10():
    async def fail():
        raise RuntimeError("Failed client connect: connection refused")

    app.dependency_overrides[get_manager] = ManagerProvider(fail)
    try:
        c = TestClient(app)
        assert c.get("/health").status_code == 200
        r = c.get("/schedules")
        assert r.status_code == 503 and r.json()["error"] == "temporal_unavailable"
    finally:
        app.dependency_overrides.clear()


def test_provider_retries_after_failed_connect_fr10():
    import asyncio

    calls = []

    async def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("down")
        return "manager"

    p = ManagerProvider(flaky)
    with pytest.raises(Exception):
        asyncio.run(p())
    assert asyncio.run(p()) == "manager" and asyncio.run(p()) == "manager"
    assert len(calls) == 2


@pytest.mark.parametrize("code,expected", [
    (RPCStatusCode.UNAVAILABLE, 503), (RPCStatusCode.PERMISSION_DENIED, 502)])
def test_rpc_errors_mapped_fr9(client, fake, code, expected):
    async def boom(*a, **k):
        raise RPCError("x", code, b"")

    fake.list_schedules = boom
    assert client.get("/schedules").status_code == expected
