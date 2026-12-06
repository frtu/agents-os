"""Worker bootstrap gate — spec 006 FR-6 / AC-6.

The flag decides whether a worker is constructed. ``/health`` staying up is
covered by tests/test_api.py.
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
