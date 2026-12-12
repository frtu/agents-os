# Spec Kit — Scheduler

Specification documents for building the scheduler, following the GitHub Spec-Kit flow:
**constitution → spec → plan → tasks**.

```text
memory/constitution.md       # ratified, versioned principles — the compliance gate
specs/
├── _templates/              # spec / plan / tasks meta-templates
└── NNN-<feature>/
    ├── spec.md              # WHAT and WHY (no tech)
    ├── plan.md              # HOW (architecture, stack, Constitution Check)
    └── tasks.md             # ordered build steps
```

## Adding a feature

1. Copy `_templates/spec-template.md` to `specs/NNN-<short-name>/spec.md` (next free number).
2. Once the spec is reviewed, add `plan.md` and `tasks.md` from the templates.
3. Later features win over earlier ones on conflict; note the amendment in the earlier spec.

## Features — implementation status

This list is the **single place** that tracks implementation status (never `AGENTS.md`).
Tick a requirement `- [x]` when its code **and** linked tests (`test_..._frN`) have landed and
`uv run --extra dev pytest` passes; tick the feature when all its requirements are ticked.
Add a feature here in the same change that adds its `spec.md`.

- [ ] **001 — [scheduler](001-scheduler/spec.md)** — feature placeholder, no requirements yet
- [x] **002 — [temporal-schedule-client](002-temporal-schedule-client/spec.md)** — `app/temporal_schedule_client.py`
  - [x] FR-1 connect from `TEMPORAL_ADDRESS` / `TEMPORAL_NAMESPACE`
  - [x] FR-2 create schedule (action, spec, policy, state, trigger-immediately, initial backfill)
  - [x] FR-3 describe / exists
  - [x] FR-4 list schedules / ids
  - [x] FR-5 update (callback + spec / args / policy shortcuts)
  - [x] FR-6 pause / unpause
  - [x] FR-7 trigger
  - [x] FR-8 delete
  - [x] FR-9 backfill with validation
  - [x] FR-10 execution log + workflow executions
  - [x] FR-11 upcoming runs + readiness status
- [x] **003 — [schedule-manager](003-schedule-manager/spec.md)** — `app/schedule_manager.py`, `app/schedule_models.py`
  - [x] FR-1 validated request models
  - [x] FR-2 calendar-style recurrences + raw cron fallback
  - [x] FR-3 read: active / inactive / all, deleted listed separately
  - [x] FR-4 create: name → id, duplicate guard, `force`
  - [x] FR-5 modify by id
  - [x] FR-6 toggle active
  - [x] FR-7 run now
  - [x] FR-8 soft delete → `DELETED-<id>`
  - [x] FR-9 deleted schedules are inert
  - [x] FR-10 restore
  - [x] FR-11 executions + upcoming runs, overview

- [x] **004 — [schedule-api](004-schedule-api/spec.md)** — `app/schedule_api.py`, mounted in `app/api.py`
  - [x] FR-1 Swagger UI at `/api`, ReDoc, OpenAPI, `/health`, `/` redirect
  - [x] FR-2 read: list (status filter), list deleted, get
  - [x] FR-3 create (`force`, Swagger examples)
  - [x] FR-4 modify (PATCH)
  - [x] FR-5 toggle (activate / deactivate / set active)
  - [x] FR-6 run now
  - [x] FR-7 soft delete (DELETE) / restore
  - [x] FR-8 executions + overview
  - [x] FR-9 error mapping (404 / 409 / 400 / 422 / 503 / 502)
  - [x] FR-10 starts without Temporal; lazy, retried connect

- [x] **005 — [client-sdk](005-client-sdk/spec.md)** — `scheduler_client/` (used by `skills/scheduler-management/`)
  - [x] FR-1 stdlib only, Python ≥ 3.9, never imports `app`
  - [x] FR-2 one method per API operation
  - [x] FR-3 typed results (aware datetimes, raw JSON kept)
  - [x] FR-4 recurrence helpers with validation
  - [x] FR-5 typed errors per API error code + unreachable
  - [x] FR-6 base URL arg / `SCHEDULER_API_URL` / default; timeout
  - [x] FR-7 update sends only given fields (None clears)
  - [x] FR-8 pluggable transport (dry run, tests)
  - [x] FR-9 contract test against the real app

- [x] **006 — [dynamic-llm-workflow](006-dynamic-llm-workflow/spec.md)** — `workers/workflows.py`, `workers/activities.py`, `workers/llm.py` *(moved from `app/` in spec 007)*
  - [x] FR-1 catch-all dynamic workflow (any workflow type on the polled queues)
  - [x] FR-2 two-argument request shape `(executor, params)`; malformed args are business
  - [x] FR-3 LLM execution returns a JSON object; non-object answers are technical
  - [x] FR-4 BusinessException (4xx, bad request, missing config) vs TechnicalException (5xx, network, malformed, unexpected)
  - [x] FR-5 durable retryable activity with finite retry policy
  - [x] FR-6 opt-in worker bootstrap (`SKILL_WORKER_ENABLED`, `SKILL_TASK_QUEUES`, `SKILL_LLM_*`)
  - [x] FR-7 structured logging without secrets or payloads

- [x] **007 — [agent-workers-router](007-agent-workers-router/spec.md)** — `workers/`, `skills/router/`
  - [x] FR-1 split worker & LLM adapter into `workers/`; `app/__main__.py` activates iff `SKILL_WORKER_ENABLED`
  - [x] FR-2 local JSON config (`workers.json` / `WORKERS_CONFIG`); simple-mode single local block by default
  - [x] FR-3 remote folder loading: `.env` task queue override (else local fallback), `AGENTS.md`, `skills/`
  - [x] FR-4 named & described activities (`name`, `description`, `task_queue`, `skills`) catalog
  - [x] FR-5 agent & skill context (`AGENTS.md` + `SKILL.md`) injected in LLM calls (simple mode unchanged)
  - [x] FR-6 `router` skill & activity added only when remote folders are configured (route-only JSON)
  - [x] FR-7 standalone activity worker CLI runnable in any agent folder

- [x] **008 — [bash-executor](008-bash-executor/spec.md)** — `workers/bash.py`, routing in `workers/workflows.py`
  - [x] FR-1 executor id `bash` routes to the shell activity; other executors unchanged
  - [x] FR-2 request shape: exactly one of `command` / `script`, optional `args`, `cwd`, `timeout`
  - [x] FR-3 opt-in gate `SKILL_BASH_ENABLED`; disabled → business error, nothing spawned
  - [x] FR-4 business (bad request, gate, non-zero exit) vs technical (timeout, spawn failure)
  - [x] FR-5 durable activity under the same finite retry policy
  - [x] FR-6 timeout bound (`timeout`, capped by `SKILL_BASH_TIMEOUT`, process killed)
  - [x] FR-7 structured logs without command/output payloads

### Backlog — not yet specced

- [ ] Authentication before exposing the API beyond localhost (open question in spec 004)
