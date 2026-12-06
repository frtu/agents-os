"""Worker bootstrap gate — spec 006 FR-6 / AC-6, spec 007 FR-1 / AC-1.

The flag decides whether `workers.runner.serve_with_api` is activated alongside
uvicorn. ``/health`` staying up is covered by tests/test_api.py.
"""

from __future__ import annotations

import app.__main__ as main


def test_worker_off_unless_enabled_fr6_ac6():
    assert main.worker_enabled({}) is False
    for off in ("", "0", "false", "no", "off", "FALSE"):
        assert main.worker_enabled({"SKILL_WORKER_ENABLED": off}) is False
    for on in ("1", "true", "yes", "on", " TRUE "):
        assert main.worker_enabled({"SKILL_WORKER_ENABLED": on}) is True


def test_task_queues_default_and_csv_fr6():
    assert main.task_queues({}) == ["skills"]
    assert main.task_queues({"SKILL_TASK_QUEUES": ""}) == ["skills"]
    assert main.task_queues({"SKILL_TASK_QUEUES": " skills, reports, skills "}) == [
        "skills",
        "reports",
    ]


def test_banner_names_queues_only_when_enabled_fr6():
    quiet = main.banner("http://localhost:8000")
    assert "Skill worker" not in quiet
    assert "/health" in quiet
    loud = main.banner("http://localhost:8000", queues=["skills", "reports"])
    assert "Skill worker: polling skills, reports" in loud


def test_main_delegates_to_workers_only_when_enabled_fr1_ac1(monkeypatch):
    calls: list[tuple[str, tuple]] = []

    def fake_uvicorn_run(target, **kwargs):
        calls.append(("uvicorn", (target, kwargs["host"], kwargs["port"])))

    async def fake_serve_with_api(host: str, port: int):
        calls.append(("workers", (host, port)))

    monkeypatch.setattr(main.uvicorn, "run", fake_uvicorn_run)
    monkeypatch.setattr("workers.runner.serve_with_api", fake_serve_with_api)
    monkeypatch.setenv("APP_HOST", "127.0.0.1")
    monkeypatch.setenv("APP_PORT", "8001")

    monkeypatch.delenv("SKILL_WORKER_ENABLED", raising=False)
    main.main()
    assert calls == [("uvicorn", ("app.api:app", "127.0.0.1", 8001))]

    calls.clear()
    monkeypatch.setenv("SKILL_WORKER_ENABLED", "true")
    main.main()
    assert calls == [("workers", ("127.0.0.1", 8001))]
