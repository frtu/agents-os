# Feature Specification: Dynamic LLM workflow (catch-all executor)

**Feature ID:** `006-dynamic-llm-workflow`
**Status:** Approved (amended by [`007-agent-workers-router`](../007-agent-workers-router/spec.md))
**Created:** 2026-12-06 · **Last Updated:** 2026-12-06

> **Amendment (spec 007):** The worker, workflow, activity, and LLM adapter move from `app/` into
> the dedicated `workers/` package. When no remote agent folders are configured (**simple mode**),
> runtime behaviour remains identical to this specification.

> Describes **what** and **why**, never **how**. No tech stack, code, or file layout — those belong in `plan.md`.

## Summary

The scheduler starts Temporal workflows that name a **skill** (e.g. a report pack, a weekly digest).
Today nothing polls those task queues: runs stay pending forever (see the ⚠ note in
`docs/scheduler-architecture.md`). This feature adds a **single dynamic workflow** that catches
**every** workflow type on the queues it polls, plus one **worker process** that runs it.

The first workflow argument identifies the executor: a **workflow name** or a **skill name**
(aliases of the same executor). The second argument is **one request object** carrying all context
data. Executing a request means calling an **LLM** with the skill name and the parameter object and
returning the LLM response as JSON.

Failures are classified in exactly two buckets: **BusinessException** — the executor must not be
retried (e.g. an HTTP 4xx from the LLM, a rejected request) — and **TechnicalException** — the
executor may be retried (e.g. an HTTP 5xx, a network error, an unexpected executor bug).

## Goals

- Any workflow name is executable without registering a class per type (catch-all via a dynamic
  workflow that the worker falls back to for unknown workflow types).
- One uniform request shape everywhere: `(executor, request_object)`.
- LLM-backed execution with a JSON response contract.
- Deterministic failure taxonomy — business vs technical — that maps to "fail now" vs "retry".
- Operational control: workers are opt-in (`SKILL_WORKER_ENABLED`), the task queues they poll and
  the LLM endpoint they call are configured, not hard-coded.

## Non-Goals

- Any LLM features beyond plain text-in/JSON-out completion calls (no tools, no streaming).
- Skill discovery/registry: the executor accepts any name; the LLM endpoint owns skill semantics.
- The existing schedule CRUD API (specs 002–005) is unchanged.
- Multi-tenant auth or rate limiting of the LLM endpoint.

## User Scenarios

- **Scenario 1 — scheduled skill run:** A schedule created via spec 004 starts
  `WeeklyReportWorkflow` with args `("weekly-report", {...context})` on queue `skills`. A running
  worker picks it up, calls the LLM with skill `weekly-report` and the context, and completes with
  the LLM's JSON response.
- **Scenario 2 — workflow-name alias:** The same schedule names the workflow
  `WeeklyReport` while the skill is `weekly-report`; the executor uses the **first argument** as the
  skill name, so the alias still executes correctly.
- **Scenario 3 — bad request:** The LLM endpoint answers `422` (the context misses a required
  field). The run fails immediately as a business error; the schedule's next run still fires on
  time.
- **Scenario 4 — LLM outage:** The endpoint answers `503` or the connection drops. The run fails
  the attempt as a technical error and is retried with backoff until it succeeds or the retry
  policy gives up.
- **Scenario 5 — worker off:** With `SKILL_WORKER_ENABLED` unset, `./start.sh start` serves the
  HTTP API exactly as before (specs 001–005 behaviour unchanged).

## Functional Requirements

- **FR-1 — Catch-all workflow.** The system MUST register exactly one workflow that Temporal
  dispatches to for **any** workflow type name on its task queue (a dynamic workflow), so calls to
  unregistered workflow names execute instead of failing with "not registered".
- **FR-2 — Request shape.** The workflow MUST accept exactly two arguments:
  1. executor id — the workflow name **or** skill name (aliases of the same executor); the
     executor MUST resolve the skill from this first argument, never from the workflow type name;
  2. one request parameter object with all context data (a JSON-able mapping).
  Extra/missing arguments are a **BusinessException**.
- **FR-3 — LLM execution.** For each request the executor MUST call the configured LLM endpoint
  with (a) the skill name and (b) the request parameter object, and MUST complete with the LLM
  response as JSON (an object). A response that is not a JSON object is a **TechnicalException**
  (the endpoint misbehaved).
- **FR-4 — Exception classification.** Every failure MUST be classified as exactly one of:
  - **BusinessException** — do **not** retry, fail the workflow. Covers LLM endpoint client errors
    (HTTP 4xx), a request that does not satisfy FR-2, and a missing/misconfigured LLM endpoint.
  - **TechnicalException** — retry the workflow attempt with backoff. Covers LLM endpoint server
    errors (HTTP 5xx), connection failures/timeouts, malformed or non-JSON responses, and any
    unexpected executor error.
  Temporal MUST be told which class applies, so business failures end the run for good while
  technical failures are retried by the server per the started retry policy.
- **FR-5 — Durable call.** The LLM call MUST run as a retryable Temporal **activity** (not inside
  the workflow body), so attempts, backoff and heartbeats survive worker restarts; the activity
  retry policy must give up eventually (no infinite retry).
- **FR-6 — Worker bootstrap.** `./start.sh start` MAY additionally run a worker polling the
  configured task queue(s) iff `SKILL_WORKER_ENABLED` is set; the HTTP API behaviour is unchanged.
  Without it nothing polls and the feature is off. Queues come from `SKILL_TASK_QUEUES`, the LLM
  endpoint from `SKILL_LLM_BASE_URL` (+ optional `SKILL_LLM_API_KEY`, `SKILL_LLM_MODEL`,
  `SKILL_LLM_TIMEOUT`).
- **FR-7 — Observability.** Each execution MUST log (structured, one line per event): request
  received (executor, queue, workflow id), LLM attempt started, finished, and the classification of
  any failure — without logging secret values (API keys) or full request/response payloads by
  default.

## Key Entities

- **SkillRequest** — `{executor: str, params: object}`; `executor` is the workflow/skill name.
- **BusinessException / TechnicalException** — the two failure classes of FR-4; technical ones
  carry the classification into the failure visible in the Temporal UI.
- **LLM adapter** — the configured endpoint + model + auth; raises business/technical errors per
  FR-4 so callers need no HTTP knowledge.

## Constraints & Assumptions

- The LLM speaks an OpenAI-style chat-completions HTTP API (`POST {base_url}/chat/completions`);
  that is the only integration assumed.
- LLM calls can take minutes; the activity timeout must exceed the endpoint timeout.
- Temporal workflow code must be deterministic → all I/O belongs in the activity (FR-5).
- Workers may run in the same process as the API (single box) — composition over new services.

## Acceptance Criteria

- [ ] AC-1 A workflow started with an unknown workflow type name (e.g. `TotallyUnknownWf`) on a
      polled queue executes via the dynamic workflow and completes with the LLM's JSON.
- [ ] AC-2 Args `(skill_name, {…})` and `(workflow_alias, {…})` both execute with the LLM receiving
      the **first argument** as skill name (FR-2).
- [ ] AC-3 An HTTP 4xx from the LLM endpoint fails the workflow without retrying (business).
- [ ] AC-4 An HTTP 5xx / connection error retries the activity with backoff and fails with a
      technical error after the retry policy gives up (or succeeds on a later attempt).
- [ ] AC-5 A non-JSON-object LLM response is classified technical (FR-3).
- [ ] AC-6 With `SKILL_WORKER_ENABLED` unset, the API starts and `/health` is 200; nothing polls.
- [ ] AC-7 Every failure visible in the Temporal UI is traceable to business vs technical by its
      error type (FR-4, FR-7).

## Open Questions

- Should executed requests/responses be persisted for audit (new spec when needed)?
- Concurrency limits per queue (worker tuning) — defaults are fine for now.

## Review Checklist

- [x] No implementation details leaked into this spec.
- [x] Every requirement is testable.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with `memory/constitution.md` (P1 spec-first; this file precedes the code).
