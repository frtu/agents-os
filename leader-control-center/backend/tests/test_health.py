"""Spec 003 — runtime health probes and local-only bind
(_specs_/features/003-runtime-health-and-local-bind/spec.md)."""
from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.config import Settings
from app.infra.db import Database
from app.main import create_app

ENGINE_TERMS = ("workflowId", "runId", "taskQueue", "activity", "temporal")


def _client() -> TestClient:
    return TestClient(create_app())


def test_liveness_ok_ac1() -> None:
    # spec 003 AC-1
    with _client() as client:
        resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_readiness_ready_ac2() -> None:
    # spec 003 AC-2
    with _client() as client:
        resp = client.get("/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert {c["name"]: c["status"] for c in body["checks"]} == {"storage": "ok", "engine": "ok"}


def test_readiness_storage_failure_ac3(monkeypatch: pytest.MonkeyPatch) -> None:
    # spec 003 AC-3: storage fails → 503 naming the cause; liveness unaffected.
    def broken(self: Database) -> None:
        raise RuntimeError("disk I/O error")

    monkeypatch.setattr(Database, "ping", broken)
    with _client() as client:
        ready = client.get("/ready")
        alive = client.get("/health")
    assert ready.status_code == 503
    body = ready.json()
    assert body["status"] == "not_ready"
    storage = next(c for c in body["checks"] if c["name"] == "storage")
    assert storage["status"] == "fail"
    assert "disk I/O error" in storage["detail"]
    assert alive.status_code == 200


def test_probes_outside_business_api_ac4() -> None:
    # spec 003 AC-4: not under /api/v1, no engine identifiers in the bodies.
    with _client() as client:
        assert client.get("/api/v1/health").status_code == 404
        assert client.get("/api/v1/ready").status_code == 404
        bodies = client.get("/health").text + client.get("/ready").text
    assert not any(term.lower() in bodies.lower() for term in ENGINE_TERMS)


def test_default_bind_is_loopback_ac5(monkeypatch: pytest.MonkeyPatch) -> None:
    # spec 003 AC-5
    monkeypatch.delenv("HOST", raising=False)
    settings = Settings()
    assert settings.host == "127.0.0.1"
    assert settings.is_loopback


@pytest.mark.parametrize(("host", "warns"), [("0.0.0.0", True), ("127.0.0.1", False)])
def test_non_loopback_bind_warns_ac6(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, host: str, warns: bool
) -> None:
    # spec 003 AC-6
    monkeypatch.setattr(main, "settings", Settings(host=host))
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"), _client():
        pass
    warned = any("NO authentication" in r.getMessage() for r in caplog.records)
    assert warned is warns


def test_both_storage_adapters_expose_the_probe_seam() -> None:
    # spec 003 FR-3 × spec 004 FR-5: readiness works whichever store is wired.
    from app.infra.pg import PgDatabase

    for adapter in (Database, PgDatabase):
        assert callable(getattr(adapter, "ping", None)), adapter
        assert callable(getattr(adapter, "describe", None)), adapter


@pytest.mark.parametrize(
    ("dsn", "label"),
    [
        ("postgresql://lcc:s3cret@localhost:5432/lcc", "postgresql://***@localhost:5432/lcc"),
        ("postgresql://localhost/lcc?user=lcc&password=s3cret", "postgresql://***@localhost/lcc"),
        ("host=db port=5433 dbname=lcc user=lcc password=s3cret", "postgresql://***@db:5433/lcc"),
        ("not a dsn :: password=s3cret", "postgresql://*** (unparseable DSN)"),
    ],
)
def test_postgres_label_never_leaks_credentials(dsn: str, label: str) -> None:
    # Secrets: logs and the unauthenticated /ready probe show host, port and
    # database only — for every DSN form psycopg accepts.
    from app.infra.pg import PgDatabase, redact_dsn

    pg = PgDatabase.__new__(PgDatabase)  # no connection needed for the label
    pg.dsn = dsn
    assert pg.describe() == redact_dsn(dsn) == label
    assert "s3cret" not in label and "lcc@" not in label


def test_migration_runner_output_never_leaks_credentials() -> None:
    from migration.run import _safe_target

    for dsn in (
        "postgresql://lcc:s3cret@localhost:5432/lcc",
        "host=db port=5433 dbname=lcc user=lcc password=s3cret",
        "postgresql://localhost/lcc?password=s3cret",
    ):
        target = _safe_target(dsn)
        assert "s3cret" not in target and "user" not in target, target


def test_bootstrap_keeps_admin_password_off_the_command_line() -> None:
    # `docker exec -e PGPASSWORD=<value>` would show the value in `ps`.
    from pathlib import Path

    script = (Path(__file__).resolve().parents[1] / "migration" / "000_bootstrap.sh").read_text()
    exec_lines = [line for line in script.splitlines() if "docker exec" in line]
    assert exec_lines and all("PGPASSWORD=" not in line.split("docker exec", 1)[1] for line in exec_lines)
