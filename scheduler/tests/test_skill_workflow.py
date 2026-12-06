"""Dynamic skill workflow — spec 006 FR-1, FR-2, FR-4, FR-5, FR-7 and AC-1..AC-5.

Uses Temporal's time-skipping test server (downloaded on first run). The activity
is the real one; ``adapter_factory`` is replaced so no LLM is contacted.
"""

from __future__ import annotations

import asyncio
import logging
import uuid

import pytest
from temporalio.client import WorkflowFailureError
from temporalio.exceptions import ActivityError, ApplicationError, RetryState
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Worker

from workers.activities import execute_skill
from workers.llm import LlmBusinessError, LlmTechnicalError
from workers.workflows import SkillWorkflow

PAYLOAD = "payload-marker-9f3"
RESULT = "result-marker-9f3"
SECRET = "super-secret-key"


class Scripted:
    def __init__(self, outcome: object) -> None:
        self.outcome = outcome
        self.calls: list = []

    async def complete(self, skill: str, params: dict) -> dict:
        self.calls.append((skill, dict(params)))
        if isinstance(self.outcome, Exception):
            raise type(self.outcome)(str(self.outcome))
        return self.outcome  # type: ignore[return-value]


class _Env:
    def __init__(self, loop: asyncio.AbstractEventLoop, env: WorkflowEnvironment) -> None:
        self.loop = loop
        self.env = env

    def run(self, coro):
        return self.loop.run_until_complete(coro)


@pytest.fixture(scope="module")
def skill_env():
    loop = asyncio.new_event_loop()
    env = loop.run_until_complete(WorkflowEnvironment.start_time_skipping())
    try:
        yield _Env(loop, env)
    finally:
        loop.run_until_complete(env.shutdown())
        loop.close()


def _patch(monkeypatch: pytest.MonkeyPatch, scripted: Scripted) -> None:
    monkeypatch.setattr("workers.llm.adapter_factory", lambda: scripted)
    monkeypatch.setenv("SKILL_LLM_API_KEY", SECRET)


async def _execute(env: WorkflowEnvironment, workflow: str, args: list, scripted: Scripted):
    async with Worker(
        env.client,
        task_queue="skills",
        workflows=[SkillWorkflow],
        activities=[execute_skill],
    ):
        return await env.client.execute_workflow(
            workflow,
            args=args,
            id=f"skill-{uuid.uuid4().hex}",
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


def _activity(exc: BaseException) -> ActivityError | None:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, ActivityError):
            return current
        current = current.__cause__
    return None


def _fail(skill_env: _Env, monkeypatch: pytest.MonkeyPatch, scripted: Scripted, args: list, workflow: str = "TotallyUnknownWf"):
    _patch(monkeypatch, scripted)

    async def _go():
        with pytest.raises(WorkflowFailureError) as raised:
            await _execute(skill_env.env, workflow, args, scripted)
        return raised.value

    return skill_env.run(_go())


def test_unknown_workflow_type_completes_with_llm_json_fr1_ac1(skill_env, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    scripted = Scripted({RESULT: True, "summary": "ok"})
    _patch(monkeypatch, scripted)
    result = skill_env.run(_execute(skill_env.env, "TotallyUnknownWf", ["weekly-report", {"region": "eu", "marker": PAYLOAD}], scripted))
    assert result[RESULT] is True
    assert scripted.calls == [("weekly-report", {"region": "eu", "marker": PAYLOAD})]
    text = caplog.text
    assert '"event": "request_received"' in text
    assert '"event": "llm_attempt_started"' in text
    assert '"event": "llm_attempt_finished"' in text
    assert "weekly-report" in text
    assert PAYLOAD not in text
    assert RESULT not in text
    assert SECRET not in text


def test_skill_is_the_first_argument_not_the_workflow_type_fr2_ac2(skill_env, monkeypatch):
    scripted = Scripted({"ok": True})
    _patch(monkeypatch, scripted)
    skill_env.run(_execute(skill_env.env, "WeeklyReport", ["weekly-report", {"k": 1}], scripted))
    assert scripted.calls == [("weekly-report", {"k": 1})]


@pytest.mark.parametrize(
    "args",
    [
        ["only-skill"],
        ["skill", {"a": 1}, "extra"],
        [],
        ["" , {"a": 1}],
        [{"not": "a string"}, {"a": 1}],
        ["skill", ["not", "an", "object"]],
        ["skill", "a-string"],
    ],
)
def test_malformed_args_are_business_and_not_executed_fr2(skill_env, monkeypatch, args):
    scripted = Scripted({"ok": True})
    err = _fail(skill_env, monkeypatch, scripted, args)
    assert _errors(err)[0].type == "BusinessException"
    assert _errors(err)[0].non_retryable is True
    assert scripted.calls == []
    assert _activity(err) is None


def test_http_4xx_does_not_retry_fr4_ac3(skill_env, monkeypatch):
    scripted = Scripted(LlmBusinessError("LLM endpoint returned HTTP 422"))
    err = _fail(skill_env, monkeypatch, scripted, ["weekly-report", {"region": "eu"}])
    assert _errors(err)[0].type == "BusinessException"
    activity_err = _activity(err)
    assert activity_err is not None
    assert activity_err.retry_state == RetryState.NON_RETRYABLE_FAILURE
    assert len(scripted.calls) == 1


def test_http_5xx_retries_then_fails_technical_fr4_ac4(skill_env, monkeypatch):
    scripted = Scripted(LlmTechnicalError("LLM endpoint returned HTTP 503"))
    err = _fail(skill_env, monkeypatch, scripted, ["weekly-report", {}])
    assert _errors(err)[0].type == "TechnicalException"
    activity_err = _activity(err)
    assert activity_err is not None
    assert activity_err.retry_state == RetryState.MAXIMUM_ATTEMPTS_REACHED
    assert len(scripted.calls) == 5


def test_non_object_content_is_technical_fr3_ac5(skill_env, monkeypatch):
    scripted = Scripted(LlmTechnicalError("LLM message content is not a JSON object"))
    err = _fail(skill_env, monkeypatch, scripted, ["weekly-report", {"marker": PAYLOAD}])
    assert _errors(err)[0].type == "TechnicalException"
    assert len(scripted.calls) == 5
    assert PAYLOAD not in str(err)


def test_unexpected_executor_error_is_technical_fr4(skill_env, monkeypatch):
    scripted = Scripted(RuntimeError("boom"))
    err = _fail(skill_env, monkeypatch, scripted, ["weekly-report", {}])
    assert _errors(err)[0].type == "TechnicalException"
    assert "unexpected executor error" in str(_errors(err)[0])
    assert len(scripted.calls) == 5


def test_failure_logs_classification_without_payload_fr7(skill_env, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    scripted = Scripted(LlmBusinessError("LLM endpoint returned HTTP 422"))
    _fail(skill_env, monkeypatch, scripted, ["weekly-report", {"marker": PAYLOAD}])
    text = caplog.text
    assert '"classification": "BusinessException"' in text
    assert PAYLOAD not in text
    assert SECRET not in text
