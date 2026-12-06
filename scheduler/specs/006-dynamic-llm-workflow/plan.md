# Implementation Plan: Dynamic LLM workflow (catch-all executor)

**Feature ID:** `006-dynamic-llm-workflow` · **Spec:** [`spec.md`](spec.md)
**Status:** Approved
**Created:** 2026-12-06 · **Last Updated:** 2026-12-06

> Describes **how**. Reference requirements (FR-1, AC-2) instead of restating them.

## Constitution Check

- [x] P1 Spec-first — spec.md has FR-N + AC before code; tests cite FR ids

## Technical Context

- **Language / runtime:** Python 3.13 (uv)
- **Key libraries:** `temporalio` (worker + dynamic workflow + retry), `httpx2` (already a dev dep;
  moved to a runtime dep — the LLM adapter runs in the app process, not tests)
- **Dependencies on other features:** 002 (Temporal client config); none for code paths

## Architecture Overview

```mermaid
flowchart LR
    sched[Temporal Schedule / any starter] -->|any workflow type, args (executor, params)| queue[Task queue SKILL_TASK_QUEUES]
    queue --> worker[app.skill_workflow: worker process]
    worker -->|activity: execute_skill| llm[LLM endpoint SKILL_LLM_BASE_URL]
```

- `app/skill_workflow.py` — `SkillWorkflow` decorated `@workflow.defn(dynamic=True)`, run method
  takes `Sequence[RawValue]`. The worker registers it as the **dynamic fallback**
  (`temporalio.worker._workflow` maps unknown workflow types to it), so any workflow type name
  executes (FR-1). `workflow.info().workflow_type` stays available for FR-7 logging.
- `app/llm.py` — thin httpx2 adapter `LlmAdapter.complete(skill, params) -> dict` speaking
  OpenAI-style `POST {base_url}/chat/completions`; raises `LlmBusinessError` (4xx, config missing)
  or `LlmTechnicalError` (5xx, connect/timeout, non-JSON-object body) (FR-3, FR-4).
- Classification bridge (FR-4): the activity maps
  - `LlmBusinessError` → `temporalio.exceptions.ApplicationError(type="BusinessException",
    non_retryable=True)`
  - `LlmTechnicalError` → `ApplicationError(type="TechnicalException")` (retryable)
  - unexpected → `ApplicationError(type="TechnicalException")` (retryable, fail-after-retries)
  The activity is started with `start_to_close=300s, retry=initial 1s × 2.0, max 60s, max_attempts 5`
  — technical failures retry in-server, business failures never do (FR-5).
- The dynamic workflow body itself is deterministic: decode args, validate shape, run the activity,
  return the dict. Malformed args raise the business `ApplicationError` directly (FR-2).
- `app/__main__.py` — when `SKILL_WORKER_ENABLED` is truthy, run `asyncio.run(serve_with_worker())`:
  the uvicorn app in a task, the worker beside it; SIGTERM cancels both (FR-6). Env keys documented
  in `.env.example`.

## Components

| Component | File | Role |
| --- | --- | --- |
| Dynamic workflow | `app/skill_workflow.py` | catch-all executor (FR-1, FR-2) |
| Skill activity | `app/skill_workflow.py` | durable LLM call + classification (FR-4, FR-5) |
| LLM adapter | `app/llm.py` | HTTP call, business/technical errors (FR-3, FR-4) |
| Worker bootstrap | `app/__main__.py` | opt-in alongside the API (FR-6) |

## Data & Interfaces

- Env: `SKILL_WORKER_ENABLED`, `SKILL_TASK_QUEUES` (csv, default `skills`),
  `SKILL_LLM_BASE_URL`, `SKILL_LLM_API_KEY`, `SKILL_LLM_MODEL` (default `gpt-4o-mini`),
  `SKILL_LLM_TIMEOUT` (seconds, default `120`).
- Activity return / workflow return: the LLM `message.content` **parsed as a JSON object** (`dict`).
- Error `type` strings (visible in the Temporal UI): `BusinessException`, `TechnicalException`.

## Alternatives Considered

- One named workflow per skill — rejected: requires registration per skill; dynamic covers all.
- LLM call inside the workflow body — rejected: workflow code must be deterministic/replayable.
- `ApplicationError` without `type=` and distinguish by message — rejected: FR-4/AC-7 require the
  class to be traceable from the failure type.

## Risks & Mitigations

- LLM latency > activity timeout → timeout is technical → retried; `SKILL_LLM_TIMEOUT` bounds the
  HTTP call below the activity timeout.
- Dynamic workflow changes are global (it handles every type on the queue) — queue membership is
  the blast radius; keep skills on their own queue (`skills`).

## Rollout / Sequencing

1. `app/llm.py` + unit tests (mock transport) — FR-3/FR-4.
2. `app/skill_workflow.py` + activity/workflow unit tests (workflow.run in Env) — FR-1/2/4/5.
3. Bootstrap wiring + env docs — FR-6/FR-7.
4. Opt-in e2e against the local Temporal (`SCHEDULER_E2E=1`) — AC-1..AC-7.
