# Developer Guide — Principles & Tips

Engineering principles, architecture invariants, and practical tips distilled from the Scheduler
specs (`001`–`008`), implementation plans, and codebase. Read [`README.md`](../README.md) first
for setup, configuration, and usage, and [`docs/scheduler-architecture.md`](scheduler-architecture.md)
for the C4 component view.

---

## 1. Spec-First & Layered Architecture Principles

- **Spec before code (Constitution Principle 1).** Every behavioural change starts in
  `specs/NNN-<feature>/spec.md` with numbered, testable `FR-N` requirements and Acceptance
  Criteria (`AC-N`), before writing code.
  - `spec.md` describes **what** and **why** (no tech stack, libraries, or file layout).
  - `plan.md` describes **how** (architecture, data/interfaces, alternatives, risks, Constitution Check).
  - Code cites the spec id in comments/docstrings (e.g. `# spec 008 FR-3`).
  - Tests map directly to requirement ids (e.g. `test_..._fr3`).
  - Implementation status lives **only** in [`specs/README.md`](../specs/README.md).
  - When a later spec supersedes or restructures an earlier one, add an explicit amendment note
    in the earlier spec (see spec 007 amending spec 006).
- **Keep layers cleanly separated:**
  - `app/temporal_schedule_client.py` (spec 002): low-level Temporal Schedule SDK wrapper
    (backfill, raw update, readiness, execution log).
  - `app/schedule_manager.py` + `app/schedule_models.py` (spec 003): calendar-invite domain
    models, conflict guard, and reversible soft delete (`DELETED-<id>`).
  - `app/schedule_api.py` + `app/api.py` (spec 004): thin FastAPI REST controller + error mapping
    + Swagger UI at `/api`.
  - `scheduler_client/` (spec 005): standalone client SDK — **stdlib only, Python ≥ 3.9, never
    imports `app`**.
  - `skills/scheduler-management/` (spec 005): generic CLI runner over `scheduler_client` — zero HTTP or
    route knowledge of its own.
  - `workers/` (specs 006–008): decoupled Temporal worker package (dynamic workflows, LLM / bash /
    router activities, agent-folder discovery, standalone CLI). `app/__main__.py` delegates to
    `workers.runner` **only** when `SKILL_WORKER_ENABLED` is truthy.

---

## 2. Temporal Development Tips & Gotchas

### Determinism & Sandbox Hygiene

- **No I/O in workflows.** `SkillWorkflow` / `RoutableSkillWorkflow` (`workers/workflows.py`)
  must remain 100% deterministic and replayable: never read files (`workers.json`, `.env`,
  `AGENTS.md`), inspect env vars, or make network calls inside workflow code. All I/O belongs in
  activities or worker startup.
- **Keep HTTP libraries out of workflow imports.** `workers/activities.py` imports `workers.llm`
  (and therefore `httpx2`) lazily inside `SkillActivityExecutor.run` so Temporal's workflow
  sandbox never attempts to import `httpx2` when loading `workers/`. Preserve this pattern when
  adding new executors or libraries.

### Strict Timeout Hierarchy

Inner execution timeouts **must stay strictly below** Temporal's activity `start_to_close_timeout`
so the executor cleanly classifies errors and kills subprocesses before Temporal cancels the
activity:

| Executor | Inner timeout | Temporal `start_to_close` | Retry policy |
| --- | --- | --- | --- |
| LLM (`execute_skill` / `router`) | `SKILL_LLM_TIMEOUT` (default `120s`, validated `< 300s` in `workers/llm.py`) | `300s` (`_START_TO_CLOSE` in `workers/workflows.py`) | 5 attempts, `1s × 2.0`, max `60s` |
| Bash (`execute_bash`) | Request `timeout` (default `240s`, capped at `3300s` in `workers/bash.py`) | `3600s` (`_BASH_START_TO_CLOSE` in `workers/workflows.py`) | 2 attempts, `30s × 2.0` |

Why bash has fewer retries: a long-running script (up to ~55 min) retrying 5 times would tie up a
worker for hours. Tune retry policies per workload class, never blindly share one retry policy.

### Deterministic Two-Bucket Failure Taxonomy

Every executor failure must map to one of two `temporalio.exceptions.ApplicationError` types so
Temporal retry behaviour and Temporal UI diagnostics are unambiguous:

- **`BusinessException` (`non_retryable=True`)** — fail immediately, never retry:
  - Malformed `(executor, params)` workflow arguments
  - Missing/invalid config (`SKILL_LLM_BASE_URL` unset, invalid `SKILL_LLM_TIMEOUT`)
  - Disabled opt-in gate (`SKILL_BASH_ENABLED` unset)
  - Bad bash request (`command` & `script` both set/missing, missing file, bad `cwd`/`args`/`timeout`)
  - HTTP `4xx` from the LLM endpoint
  - Non-zero exit code from a bash command/script
- **`TechnicalException` (retryable)** — retry with backoff until `maximum_attempts`:
  - HTTP `5xx`, connection/network errors, timeouts from the LLM endpoint
  - Non-JSON or non-object LLM responses, or router JSON missing a non-empty `task_queue`
  - Bash timeout or subprocess spawn failure
  - Unexpected executor exceptions

### Subprocess Cleanup (`bash` Executor)

- Spawn child processes in a new session (`start_new_session=True` in `workers/bash.py`) and kill
  the **entire process group** (`os.killpg(proc.pid, signal.SIGKILL)`) on timeout so grandchildren
  (e.g. a `.sh` script spawning `whisper` or `ffmpeg`) are never left orphaned.
- Bound returned `stdout_tail` / `stderr_tail` (`2000` chars) so workflow history payloads stay
  small in Temporal.

### Temporal Schedule Quirks (Specs 002 & 003)

- **Visibility is eventually consistent.** `list_schedules` and `TemporalScheduledById` queries
  may lag slightly behind a recent create/delete; conflict detection can miss a schedule created
  milliseconds earlier.
- **Soft delete is a two-step gRPC rewrite.** Deleting `<id>` creates a paused copy named
  `DELETED-<id>` (or `DELETED-<id>-<UTC timestamp>` on collision) storing the original definition
  and prior active state in the action memo key `schedule_manager`, then deletes the original
  (rolling back the copy if deleting the original fails).
- **Shared history on id reuse.** Temporal links workflow executions to schedules via the
  `TemporalScheduledById` search attribute. If a new schedule reuses a soft-deleted schedule's
  original id, their execution histories merge.
- **Unmanaged schedules.** Schedules created outside `ScheduleManager` are still listed
  (`managed=False`, `name=id`, no recurrence) and never trigger same-trigger conflicts.
- **Max runs & Active Storage.** Schedules with `max_runs` may be automatically removed by
  Temporal once the last run finishes. Every schedule is backed by an internal workflow and uses
  Active Storage until deleted.
- **Calendar limitations.** Temporal calendars (and cron) cannot express "every N weeks/months"
  or "last weekday of the month"; `monthly_weekday` supports weeks `1`–`4`, and monthly days
  `29`–`31` skip shorter months.

---

## 3. HTTP API, Client SDK & Skill Runner Tips

- **Lazy Temporal connect for availability.** `ManagerProvider` (`app/schedule_api.py`) connects
  to Temporal on the first schedule request — never at startup — so uvicorn and `/health` stay
  up while Temporal is down, returning `503 temporal_unavailable` and retrying on the next call.
  Workers use the same non-blocking retry pattern (`_connect_temporal` in `workers/runner.py`).
- **Swagger & route hygiene.** Every route uses Pydantic request/response models (which double
  as Swagger schemas), carries an explicit OpenAPI tag, cites its FR id in its docstring, and
  keeps Swagger at `/api` (`/` redirects). Verify new routes render cleanly in `/api`.
- **SDK zero-dependency rule.** `scheduler_client/` must stay Python ≥ 3.9, standard library
  only, and never import from `app/` or `workers/`. Tools like `skills/scheduler-management/` import it
  directly from disk without installing the server's dependencies.
- **Keep API & SDK locked together.** Any route, query param, model field, or error code change
  in `app/schedule_api.py` must update `scheduler_client/` in the same change.
  `tests/test_scheduler_client.py` is the contract test running the real SDK against the real
  FastAPI app.
- **Zero-HTTP skill runner.** `skills/scheduler-management/scripts/scheduler_api.py` dynamically inspects
  `SchedulerClient` methods and signatures; never hard-code HTTP paths or duplicate endpoint logic
  there. Adding a method to `SchedulerClient` exposes it in `--help` automatically.

---

## 4. Worker Config, Packaging & Security Tips

- **Preserve simple mode by default.** When `workers.json` is absent or `"agents": []`,
  `WorkersConfig.is_simple_mode` is `True`: the local worker registers `SkillWorkflow` +
  `execute_skill` + `execute_bash` (no `router` activity, no system-prompt injection for LLM
  calls). Keep spec-006 behaviour untouched in simple mode.
- **Keep config parsing dependency-free.** `.env` parsing (`parse_dotenv`) and `SKILL.md` YAML
  frontmatter parsing (`_parse_frontmatter` in `workers/config.py`) use stdlib intentionally —
  avoid pulling in `python-dotenv` or `PyYAML` unless genuinely needed.
- **Task-queue precedence (remote agent folders):**
  1. Remote folder's `.env` (`SKILL_TASK_QUEUES`, else `SKILL_TASK_QUEUE`)
  2. `"task_queue"` in `workers.json`
  3. Local `SKILL_TASK_QUEUES` (default `skills`)
- **Keep `scheduler` first in `pyproject.toml [project.scripts]`.** `start.sh` derives the start
  command by reading the **first** key under `[project.scripts]` (`scheduler = "app.__main__:main"`).
  Always keep `scheduler-worker` and any future scripts below it (`tests/test_start_script.py`
  guards this).
- **Structured logging without leaks.** Worker and workflow events emit one JSON object per line
  (`{"event": ..., "executor": ..., "queue": ..., "workflow_id": ...}`). Never log API keys,
  `.env` values, raw LLM prompts/responses, or bash commands/outputs. The only allowed snippet is
  a truncated (`≤ 500` char) stderr tail inside a non-zero bash exit `BusinessException` message
  for Temporal UI debugging.
- **Security boundaries:**
  - The HTTP API has **no authentication** and binds `127.0.0.1` by default — do not expose
    `APP_HOST=0.0.0.0` without adding auth first.
  - `SKILL_BASH_ENABLED` runs commands as the worker's OS user with **no sandbox** — keep it off
    by default and only enable it when everyone who can schedule work on that queue is trusted.

---

## 5. Testing Patterns & Tips

- **Schedule API tests (no Temporal needed):** Override `get_manager` via
  `app.dependency_overrides[get_manager]` using the in-memory fake in `tests/fake_temporal.py`.
- **Client SDK tests:**
  - Use `RecordingTransport` for dry-run / request-shape assertions without a server.
  - Contract tests in `tests/test_scheduler_client.py` wire `SchedulerClient` to FastAPI's
    `TestClient` so schema drift fails immediately.
- **LLM adapter & activity tests:**
  - Pass a mock `httpx2.AsyncBaseTransport` to `LlmAdapter(..., transport=...)` for HTTP status,
    timeout, and payload tests.
  - Monkeypatch `workers.llm.adapter_factory` to stub LLM calls inside activities. Note that
    `resolve_adapter()` checks whether `adapter_factory` was patched before applying folder `.env`
    overrides, so monkeypatching works cleanly across both simple and multi-agent tests.
- **Workflow & executor tests:**
  - Use Temporal's `WorkflowEnvironment.start_time_skipping()` in a `scope="module"` pytest
    fixture (see `tests/test_skill_workflow.py`, `tests/test_bash_executor.py`) to amortize test
    server startup. The time-skipping test server binary is downloaded once on first run.
- **Run both test suites before finishing:**
  ```bash
  uv run --extra dev pytest
  python3 -m unittest discover -s skills/scheduler-management/scripts -p 'test_*.py'
  ```
- **Live E2E tests** (opt-in against a running local Temporal stack via `./start.sh start`):
  ```bash
  SCHEDULER_E2E=1 uv run --extra dev pytest
  ```
