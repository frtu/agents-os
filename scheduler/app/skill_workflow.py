"""Catch-all skill workflow and its LLM activity (spec 006).

One dynamic workflow handles every workflow type on the queues the worker polls
(FR-1). The first argument is the skill name; the second is the request object
(FR-2). The LLM call is an activity so retries survive worker restarts (FR-5).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import timedelta
from typing import Any, NoReturn

from temporalio import activity, workflow
from temporalio.common import RawValue, RetryPolicy
from temporalio.exceptions import ApplicationError

# Must stay above SKILL_LLM_TIMEOUT. app/llm.py rejects timeouts >= this value.
_START_TO_CLOSE = timedelta(seconds=300)
_RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(seconds=60),
    maximum_attempts=5,
)


def _business(message: str) -> NoReturn:
    raise ApplicationError(message, type="BusinessException", non_retryable=True)


def _event(logger: Any, event: str, **fields: Any) -> None:
    """One JSON object per line (spec 006 FR-7). Callers must not pass secrets or payloads."""
    logger.info(json.dumps({"event": event, **fields}))


def _decode(args: Sequence[RawValue]) -> tuple[str, dict]:
    """spec 006 FR-2. The skill comes from the first argument, never the workflow type."""
    if len(args) != 2:
        _business("expected exactly two arguments: executor and params")
    converter = workflow.payload_converter()
    try:
        executor = converter.from_payload(args[0].payload)
        params = converter.from_payload(args[1].payload)
    except Exception:
        _business("arguments could not be decoded")
    if not isinstance(executor, str) or executor == "":
        _business("executor must be a non-empty string")
    if not isinstance(params, dict):
        _business("params must be a JSON object")
    return executor, params


@activity.defn(name="execute_skill")
async def execute_skill(skill: str, params: dict) -> dict:
    """Durable LLM call. Business failures do not retry; technical ones do (spec 006 FR-4, FR-5)."""
    info = activity.info()
    fields = {"executor": skill, "queue": info.task_queue, "workflow_id": info.workflow_id}
    _event(activity.logger, "llm_attempt_started", **fields)
    try:
        # Imported here so the workflow sandbox never loads httpx2.
        from app.llm import LlmBusinessError, LlmTechnicalError, adapter_factory

        result = await adapter_factory().complete(skill, params)
    except LlmBusinessError as exc:
        _event(activity.logger, "llm_attempt_failed", classification="BusinessException", **fields)
        raise ApplicationError(str(exc), type="BusinessException", non_retryable=True) from None
    except LlmTechnicalError as exc:
        _event(activity.logger, "llm_attempt_failed", classification="TechnicalException", **fields)
        raise ApplicationError(str(exc), type="TechnicalException") from None
    except Exception:
        _event(activity.logger, "llm_attempt_failed", classification="TechnicalException", **fields)
        raise ApplicationError("unexpected executor error", type="TechnicalException") from None
    _event(activity.logger, "llm_attempt_finished", **fields)
    return result


@workflow.defn(dynamic=True)
class SkillWorkflow:
    """Fallback for every workflow type on the polled queues (spec 006 FR-1)."""

    @workflow.run
    async def run(self, args: Sequence[RawValue]) -> dict:
        info = workflow.info()
        base = {"queue": info.task_queue, "workflow_id": info.workflow_id}
        try:
            executor, params = _decode(args)
        except ApplicationError:
            _event(workflow.logger, "request_received", executor="", **base)
            _event(
                workflow.logger,
                "llm_attempt_failed",
                executor="",
                classification="BusinessException",
                **base,
            )
            raise
        _event(workflow.logger, "request_received", executor=executor, **base)
        # Same task queue as the workflow. Uncaught activity errors keep their
        # ApplicationError type, so a starter retry policy still sees business
        # failures as non-retryable (spec 006 FR-4, FR-5).
        return await workflow.execute_activity(
            execute_skill,
            args=[executor, params],
            start_to_close_timeout=_START_TO_CLOSE,
            retry_policy=_RETRY,
        )
