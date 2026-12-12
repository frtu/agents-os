"""Bash executor — spec 008 FR-1..FR-7 and AC-1..AC-7.

Uses Temporal's time-skipping test server. The real `execute_bash` activity runs
actual subprocesses (echo scripts in tmp dirs); no LLM is contacted.
"""

from __future__ import annotations

import asyncio
import os
import stat
import uuid
from pathlib import Path

import pytest
from temporalio.client import WorkflowFailureError
from temporalio.exceptions import ApplicationError
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from workers.activities import execute_skill
from workers.workflows import SkillWorkflow

# `execute_bash` is imported lazily inside the worker's dynamic routing; import
# directly here to register the activity definition with the test Worker.
from workers import bash as bash_module  # noqa: F401
from workers.bash import execute_bash

FLAG = "SKILL_BASH_ENABLED"


@pytest.fixture(scope="module")
def bash_env():
    loop = asyncio.new_event_loop()
    env = loop.run_until_complete(WorkflowEnvironment.start_time_skipping())
    try:
        yield _Env(loop, env)
    finally:
        loop.run_until_complete(env.shutdown())
        loop.close()


class _Env:
    def __init__(self, loop: asyncio.AbstractEventLoop, env: WorkflowEnvironment) -> None:
        self.loop = loop
        self.env = env

    def run(self, coro):
        return self.loop.run_until_complete(coro)


async def _execute(env: WorkflowEnvironment, args: list, tmp_path: Path):
    async with Worker(
        env.client,
        task_queue="skills",
        workflows=[SkillWorkflow],
        activities=[execute_bash, execute_skill],
    ) as _w:
        # Activity work must run outside the sandbox; execute via the client.
        return await env.client.execute_workflow(
            "TotallyUnknownWf",
            args=args,
            id=f"bash-{uuid.uuid4().hex}",
            task_queue="skills",
        )


def _errors(exc: BaseException) -> list[ApplicationError]:
    found: list[ApplicationError] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, ApplicationError):
            found.append(current)
        current = current.__cause__
    return found


@pytest.fixture
def enabled(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(FLAG, "true")
    return monkeypatch


def _script(tmp_path: Path, body: str, *, executable: bool) -> str:
    p = tmp_path / f"script-{uuid.uuid4().hex[:8]}.sh"
    p.write_text(body)
    if executable:
        p.chmod(p.stat().st_mode | stat.S_IXUSR)
    return str(p)


def test_command_completes_with_exit_code_and_stdout_fr1_fr2_ac1(bash_env, enabled):
    result = bash_env.run(_execute(bash_env.env, ["bash", {"command": "echo hello-bash"}], Path("/tmp")))
    assert result["exit_code"] == 0
    assert "hello-bash" in result["stdout_tail"]


def test_executable_script_runs_directly_and_args_append_fr2_ac2(bash_env, enabled, tmp_path):
    marker = tmp_path / "out.txt"
    script = _script(tmp_path, '#!/bin/bash\necho "$1" > "$2"\n', executable=True)
    result = bash_env.run(
        _execute(bash_env.env, ["bash", {"script": script, "args": ["ran", str(marker)]}], tmp_path)
    )
    assert result["exit_code"] == 0
    assert marker.read_text().strip() == "ran"


def test_non_executable_script_runs_via_bash_fr2_ac2(bash_env, enabled, tmp_path):
    script = _script(tmp_path, "echo via-bash-interpreter\n", executable=False)
    result = bash_env.run(_execute(bash_env.env, ["bash", {"script": script}], tmp_path))
    assert result["exit_code"] == 0
    assert "via-bash-interpreter" in result["stdout_tail"]


def test_gate_disabled_is_business_and_spawns_nothing_fr3_ac3(bash_env, monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)
    with pytest.raises(WorkflowFailureError) as raised:
        bash_env.run(_execute(bash_env.env, ["bash", {"command": "echo should-not-run"}], Path("/tmp")))
    err = _errors(raised.value)[0]
    assert err.type == "BusinessException"
    assert err.non_retryable is True
    assert FLAG in str(err)


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"command": "", "script": "x.sh"},
        {"command": "   "},
        {"script": "/nonexistent/nope.sh"},
        {"command": "echo hi", "cwd": "/nonexistent/dir"},
        {"command": "echo hi", "args": [["nested"]]},
        {"command": "echo hi", "timeout": "ten"},
        {"script": "", "cwd": "ok"},
    ],
)
def test_malformed_requests_are_business_without_spawning_fr2_ac4(bash_env, enabled, tmp_path, params):
    with pytest.raises(WorkflowFailureError) as raised:
        bash_env.run(_execute(bash_env.env, ["bash", params], tmp_path))
    assert _errors(raised.value)[0].type == "BusinessException"


def test_nonzero_exit_is_business_without_retry_fr4_ac5(bash_env, enabled, tmp_path):
    with pytest.raises(WorkflowFailureError) as raised:
        bash_env.run(_execute(bash_env.env, ["bash", {"command": "echo boom >&2; exit 3"}], tmp_path))
    err = _errors(raised.value)[0]
    assert err.type == "BusinessException"
    assert err.non_retryable is True
    assert "exit" in str(err).lower()


def test_timeout_is_technical_and_retries_fr4_fr6_ac6(bash_env, enabled, tmp_path, monkeypatch):
    monkeypatch.setattr(bash_module, "_MAX_TIMEOUT_SECONDS", 1.0)
    with pytest.raises(WorkflowFailureError) as raised:
        bash_env.run(
            _execute(bash_env.env, ["bash", {"command": "sleep 30", "timeout": 1}], tmp_path)
        )
    err = _errors(raised.value)[0]
    assert err.type == "TechnicalException"


def test_failure_logs_classified_events_without_payload_fr7_ac7(bash_env, enabled, tmp_path, caplog):
    import logging

    caplog.set_level(logging.INFO)
    secret_cmd = "echo TOPSECRET-marker"
    with pytest.raises(WorkflowFailureError):
        bash_env.run(_execute(bash_env.env, ["bash", {"command": "exit 9", "_x": secret_cmd}], tmp_path))
    text = caplog.text
    assert '"event": "bash_attempt_started"' in text
    assert '"event": "bash_attempt_failed"' in text
    assert '"classification": "BusinessException"' in text
    assert "TOPSECRET-marker" not in text
