"""Catch-all dynamic skill workflows (spec 006 FR-1/2/4/5/7, spec 007 FR-1/6).

One dynamic workflow handles every workflow type on the queues the worker polls
(spec 006 FR-1). The first argument is the skill name; the second is the request
object (spec 006 FR-2).

In simple mode (no remote agent folders configured), `SkillWorkflow` executes
`execute_skill` identically to spec 006. When remote folders are configured
(spec 007 FR-6), `RoutableSkillWorkflow` adds routing of `executor == "router"`
to the `router` activity while leaving all other executors unchanged.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import timedelta
from typing import Any, NoReturn

from temporalio import workflow
from temporalio.common import RawValue, RetryPolicy
from temporalio.exceptions import ApplicationError

# Must stay above SKILL_LLM_TIMEOUT. workers/llm.py rejects timeouts >= this value.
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


async def _run_dynamic(args: Sequence[RawValue], *, enable_router: bool) -> dict:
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
    activity_name = "router" if (enable_router and executor == "router") else "execute_skill"
    return await workflow.execute_activity(
        activity_name,
        args=[executor, params],
        start_to_close_timeout=_START_TO_CLOSE,
        retry_policy=_RETRY,
    )


@workflow.defn(dynamic=True)
class SkillWorkflow:
    """Simple-mode catch-all dynamic workflow (spec 006 FR-1, spec 007 FR-2)."""

    @workflow.run
    async def run(self, args: Sequence[RawValue]) -> dict:
        return await _run_dynamic(args, enable_router=False)


@workflow.defn(dynamic=True)
class RoutableSkillWorkflow:
    """Catch-all dynamic workflow with `router` activity enabled (spec 007 FR-6)."""

    @workflow.run
    async def run(self, args: Sequence[RawValue]) -> dict:
        return await _run_dynamic(args, enable_router=True)
