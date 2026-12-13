# AGENTS.md — Scheduler

Machine-oriented instructions for AI coding agents (Claude Code, Codex, Cursor, …) working in this
repo. `CLAUDE.md` imports this file.

## Session Start — Load the Scheduler Skill

At the start of every session, read
[`skills/scheduler-management/SKILL.md`](skills/scheduler-management/SKILL.md) and keep it loaded.
Use it (its generic runner `skills/scheduler-management/scripts/scheduler_api.py` over
`scheduler_client`) for any request to list, create, modify, pause/resume, run, delete/restore, or
inspect schedules and their executions. Do not call the HTTP API directly when the skill covers it.
The skill is for **operating** schedules; editing the scheduler's code still follows the
spec-first workflow below.

## Required Reading Order

Do not duplicate or guess setup, config, or usage details — read the canonical repo docs first:

1. [`README.md`](README.md) — project overview, setup, environment variables, commands, usage, and layout.
2. [`docs/dev-guide.md`](docs/dev-guide.md) — engineering principles, Temporal/FastAPI/SDK/worker invariants, gotchas, and testing recipes.
3. [`docs/scheduler-architecture.md`](docs/scheduler-architecture.md) — C4 component diagram and evidence table.
4. [`memory/constitution.md`](memory/constitution.md) — ratified non-negotiable principles (compliance gate).
5. [`specs/README.md`](specs/README.md) — spec kit index and the **only** implementation-status tracker.

## Workflow — Spec-First (Mandatory)

Ratified as Constitution **Principle 1** (`memory/constitution.md`). Every change to application
behaviour (features, behavioural fixes, API/CLI changes) MUST follow this sequence:

1. **Spec first.** Add or update `specs/NNN-<feature>/spec.md` (and `plan.md` / `tasks.md` when
   scope warrants) with numbered, testable **FR-N** requirements and **Acceptance Criteria**
   before writing code. If the change touches a principle, amend `memory/constitution.md` with a
   version bump.
2. **Implement.** Satisfy the spec and cite the spec id in comments/docstrings (e.g. `# spec 008 FR-3`).
3. **Test.** Land tests linked to spec ids (e.g. `test_..._fr3`). Run **both** test suites before
   calling work done:
   - `uv run --extra dev pytest`
   - `python3 -m unittest discover -s skills/scheduler-management/scripts -p 'test_*.py'`
4. **Keep in sync.** If implementation forces a design change, update the spec — never let spec,
   code, and tests drift.
5. **Tick status.** Mark implemented FRs `- [x]` in [`specs/README.md`](specs/README.md) in the
   same change. Never track implementation status in this file or `README.md`.

Pure non-behavioural chores (formatting, typos, dependency bumps, doc syncs) may skip step 1.

## Mandatory Cross-File Contracts & Invariants

Check every invariant below whenever you touch the corresponding area (see `docs/dev-guide.md` for
the full rationale and patterns):

- **HTTP API ↔ Client SDK ↔ Skill CLI:**
  - Every route in `app/api.py` / `app/schedule_api.py` is spec-first (FR id in docstring), typed
    with Pydantic models, tagged, verified to render in Swagger (`/api`), and covered by a
    `TestClient` test (`app.dependency_overrides[get_manager]` with `tests/fake_temporal.py`).
  - Keep Swagger at `/api`; if moved, update `app/__main__.py`, `README.md`, and this rule together.
  - Any route/model/error change in `app/schedule_api.py` MUST update `scheduler_client/` in the
    same change (`tests/test_scheduler_client.py` is the contract test).
  - `scheduler_client/` MUST remain **standard library only**, Python ≥ 3.9, and NEVER import `app`
    or `workers`.
  - `skills/scheduler-management/scripts/scheduler_api.py` MUST remain a generic runner over
    `scheduler_client` with no HTTP/route logic of its own.
- **Startup & Packaging (`start.sh` / `pyproject.toml`):**
  - `start.sh` reads the **first** `[project.scripts]` entry in `pyproject.toml` (`scheduler`).
    Change how the app starts in `pyproject.toml`, never `start.sh`, and always keep `scheduler`
    first (`tests/test_start_script.py` enforces this).
- **Workers (`workers/`):**
  - Keep `workers/` decoupled from `app/`; `app/__main__.py` delegates iff `SKILL_WORKER_ENABLED`
    is truthy.
  - Keep workflow code deterministic (no I/O, no top-level `httpx2` imports in workflow-sandboxed
    paths). Preserve simple mode when `workers.json` is absent or `"agents": []`.
  - Keep inner timeouts strictly below Temporal `start_to_close_timeout` (LLM `< 300s`, bash
    `≤ 3300s < 3600s`) and classify every failure as `BusinessException` (non-retryable) or
    `TechnicalException` (retryable).
- **Observability & Secrets:**
  - Never write secret values into docs, tests, or git. Structured worker logs (`json.dumps`) MUST
    omit API keys, `.env` values, raw prompts/payloads, and bash commands/outputs.
- **Docs sync:**
  - Update `README.md` and `.env.example` whenever env vars, CLI flags, or usage surfaces change.
  - Update `docs/dev-guide.md` when introducing new architectural invariants, pitfalls, or testing
    patterns.

## Architecture Doc — Keep Current (Mandatory)

Update [`docs/scheduler-architecture.md`](docs/scheduler-architecture.md) **in the same change**
whenever you add or remove an external touchpoint:

1. **Direct middleware first** — database, cache, queue, object storage, search, or workflow
   engine: driver/SDK in `pyproject.toml`, config/env key, owned vs shared.
2. **Then RPC downstreams** — peer services and cloud APIs (HTTP, gRPC, SDK): base URL/env key and
   auth mechanism.
3. **Then upstream callers / triggers and cross-cutting** (auth issuer, observability, CI/CD,
   `DOCKER_PATH` compose stack).

Each change updates the Mermaid diagram (node + labelled edge), one *Components and evidence* row
citing repo-relative paths in backticks (`path:line`), and *Runtime specs* if pins change. Mark
unverified inferences with `⚠` in *Components not defined in this repo*. Never write secrets. For a
full refresh from code, run the `/architecture-reverse-engineering` skill.

## Agent Runtime Rules

- Prefer `./start.sh start` / `./start.sh stop` (background, pid in `.run/app.pid`, output in
  `.run/app.log`); use `--fg` only for one-shot runs.
- Remember `./start.sh stop` / `restart` runs `stop-kill-port-8000.sh` (`kill -9` on port 8000) and
  `./start.sh restart` leaves the `DOCKER_PATH` stack alone unless `--all` is passed.
- Pass `--no-docker` when you only need to start/stop the Python app without touching Docker.
