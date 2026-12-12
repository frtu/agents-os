# Scheduler

A local **Temporal Schedule service** and **modular agent worker runtime**:

- **HTTP Schedule API & Swagger UI** (`app/`, specs 002–004): create, modify, toggle, run now,
  soft-delete/restore, and inspect Temporal Schedules using calendar-invite recurrences
  ("every Mon & Wed at 09:30", "2nd Tuesday of the month", intervals, cron).
- **Zero-dependency Python Client SDK** (`scheduler_client/`, spec 005) and **Agent Skill CLI**
  (`skills/scheduler-management/`): typed programmatic and CLI access with dry-run support and no server
  dependencies.
- **Opt-in Temporal Workers** (`workers/`, specs 006–008): a catch-all dynamic workflow executing
  `(executor, params)` requests via an OpenAI-compatible LLM endpoint, opt-in local shell scripts
  (`bash` executor), and multi-agent routing (`router` skill across external agent folders).

> **For developers & coding agents:** See [`docs/dev-guide.md`](docs/dev-guide.md) for engineering
> principles, Temporal/SDK gotchas, and testing patterns,
> [`docs/scheduler-architecture.md`](docs/scheduler-architecture.md) for the component diagram, and
> [`AGENTS.md`](AGENTS.md) for AI agent rules.

---

## Prerequisites & Setup

- **Python** ≥ 3.13 (the standalone `scheduler_client/` SDK supports Python ≥ 3.9, stdlib only)
- **[uv](https://docs.astral.sh/uv/)** package manager
- **Docker** (optional — only needed if `DOCKER_PATH` points to a local Temporal `docker-compose.yml`)

```bash
cp .env.example .env         # optional: ./start.sh auto-creates .env from .env.example if missing
uv sync --extra dev          # install runtime + test dependencies
./start.sh start             # starts DOCKER_PATH stack (if set) + HTTP API in the background
./start.sh logs              # inspect startup banner & logs (.run/app.log)
```

For a foreground one-shot run without `start.sh`:

```bash
uv run scheduler
```

---

## Configuration

`.env` is loaded automatically by `./start.sh` (variables already set in the shell take precedence).
See [`.env.example`](.env.example) for a ready-to-copy template.

### HTTP Service & Temporal

| Variable | Default | Description |
| --- | --- | --- |
| `APP_HOST` | `127.0.0.1` | Bind host for uvicorn. `0.0.0.0` exposes the API beyond localhost — **no auth yet**, add auth first. |
| `APP_PORT` | `8000` | Bind port for uvicorn. |
| `TEMPORAL_ADDRESS` | `localhost:7233` | Temporal frontend gRPC address (`host:port`). |
| `TEMPORAL_NAMESPACE` | `default` | Temporal namespace. |

### Local Runner & Docker (`start.sh`)

| Variable | Default | Description |
| --- | --- | --- |
| `DOCKER_PATH` | *(unset; `../docker/temporal` in `.env.example`)* | Folder holding a `docker-compose.yml` (relative to repo root) started/stopped alongside the app. Leave empty for no Docker. |
| `DOCKER_UI_PORT` | *(unset; `8080` in `.env.example`)* | Port of the compose stack's web UI (e.g. Temporal UI), printed on startup. |
| `APP_CMD` | `uv run <first [project.scripts] entry>` | Override the start command for one run. |
| `STOP_TIMEOUT` | `10` | Seconds to wait after `SIGTERM` before `SIGKILL`. |

### Client SDK & Agent Skill CLI

| Variable | Default | Description |
| --- | --- | --- |
| `SCHEDULER_API_URL` | `http://localhost:8000` | Base URL used by `SchedulerClient()` and `scheduler_api.py` (overridden by `--url`). |
| `SCHEDULER_API_SDK_PATH` | *(repo root)* | Path containing `scheduler_client/` when `skills/scheduler-management/` is copied outside this repo. |

### Workers, LLM, Router & Bash Executor

| Variable | Default | Description |
| --- | --- | --- |
| `SKILL_WORKER_ENABLED` | *(off)* | Set to `true` / `1` / `yes` / `on` so `uv run scheduler` / `./start.sh start` polls Temporal beside the HTTP API. |
| `SKILL_TASK_QUEUES` | `skills` | Comma-separated Temporal task queues to poll (`SKILL_TASK_QUEUE` also accepted in agent `.env`). |
| `WORKERS_CONFIG` | `workers.json` | Optional JSON file referencing remote agent folders. Absent or `"agents": []` runs **simple mode**. |
| `SKILL_LLM_BASE_URL` | *(unset)* | OpenAI-compatible base URL; worker POSTs `{SKILL_LLM_BASE_URL}/chat/completions` (include `/v1` when required). |
| `SKILL_LLM_API_KEY` | *(unset)* | Optional Bearer token sent in `Authorization` header. |
| `SKILL_LLM_MODEL` | `gpt-4o-mini` | Model name sent to the LLM endpoint. |
| `SKILL_LLM_TIMEOUT` | `120` | HTTP timeout in seconds; must be `> 0` and `< 300` (activity timeout). |
| `SKILL_BASH_ENABLED` | *(off)* | Set to `true` / `1` / `yes` / `on` to enable the `bash` executor (spec 008). **No sandbox** — commands run as the worker's OS user. |
| `SCHEDULER_E2E` | *(off)* | Set to `1` when running `pytest` to include live E2E tests against local Temporal. |

---

## Start / Stop (`start.sh`)

`./start.sh` manages the local app (and optional `DOCKER_PATH` compose stack) with `uv`. The start
command comes from the **first** entry under `[project.scripts]` in `pyproject.toml`
(`scheduler = "app.__main__:main"` → `uv run scheduler`).

```bash
./start.sh                  # = start: uv sync, docker compose up -d (if set), run in background
./start.sh start --fg       # run in foreground (Ctrl-C to stop, no pid file)
./start.sh start --skip-sync --no-docker
./start.sh status           # app status (exit 1 when stopped) + docker compose ps
./start.sh logs             # follow .run/app.log
./start.sh stop             # SIGTERM → SIGKILL, runs stop-kill-port-8000.sh, docker compose stop
./start.sh restart          # restart app only (keeps Docker stack running)
./start.sh restart --all    # restart both app and Docker compose stack
./start.sh --help
```

PID and log files live in `.run/` (git-ignored).

---

## Usage

### 1. HTTP API & Swagger (spec 004)

`uv run scheduler` / `./start.sh start` serves `app.api:app` via uvicorn:

| Surface | URL (default) |
| --- | --- |
| **Swagger UI** (`/` redirects here) | <http://localhost:8000/api> |
| ReDoc | <http://localhost:8000/redoc> |
| OpenAPI JSON | <http://localhost:8000/openapi.json> |
| Health (liveness) | <http://localhost:8000/health> |

The `POST /schedules` endpoint includes ready-to-send Swagger examples (weekly, monthly on 2nd
Tuesday, weekdays, interval, yearly, once, cron).

| Method & Path | Purpose |
| --- | --- |
| `GET /schedules?status=active\|inactive\|all` | List schedules (default `active`; soft-deleted never listed) |
| `GET /schedules/deleted` | List soft-deleted schedules (`DELETED-<id>`) |
| `GET /schedules/{id}` | Get one schedule (soft-deleted included) |
| `POST /schedules?force=false` | Create schedule (`201`; `409` on same name or same workflow+trigger unless `force=true`) |
| `PATCH /schedules/{id}?force=false` | Partial update (only fields sent change) |
| `POST /schedules/{id}/activate` · `/deactivate` · `PUT /schedules/{id}/active` | Toggle active state |
| `POST /schedules/{id}/run` | Trigger one run immediately (`202`) |
| `DELETE /schedules/{id}?reason=` | Soft delete → paused `DELETED-<id>` (restorable, history preserved) |
| `POST /schedules/{id}/restore?active=` | Restore from `DELETED-<id>` (or original id if unique) |
| `GET /schedules/{id}/executions` · `GET /executions` | Recent runs (newest first), upcoming runs, `next_run` |

**Supported recurrences** (`timezone` is any IANA zone, default `UTC`):
`once`, `daily` (optional `weekdays_only`), `weekly` (`days`, `at`), `monthly` (`day`, `at` — days
29–31 skip shorter months), `monthly_weekday` (`week` 1–4, `weekday`, `at`), `yearly` (`month`,
`day`, `at`), `interval` (`every`, e.g. `"PT15M"`), and `cron` (`expression`).
*Not expressible in Temporal calendars or cron:* "every N weeks/months" and "last weekday of the
month".

**Errors:** `404 not_found`, `409 conflict` (carries `conflicts`) / `deleted`, `400 rejected`,
`422` validation, `502 temporal_error`, `503 temporal_unavailable` (the service and `/health` stay
up while Temporal is down and reconnect lazily on the next request).

### 2. Python Client SDK (spec 005)

`scheduler_client/` is standard-library-only (Python ≥ 3.9), never imports `app`, and is included
in the package wheel:

```python
from scheduler_client import SchedulerClient, ConflictError, recurrence as r

client = SchedulerClient()                      # $SCHEDULER_API_URL or http://localhost:8000
s = client.create(
    name="Board pack",
    workflow="BoardPackWorkflow",
    task_queue="reports",
    recurrence=r.monthly_weekday(2, "tue", "08:00"),
    timezone="Europe/Paris",
)
print(s.id, s.next_run)                         # typed: next_run is a timezone-aware datetime
report = client.executions(s.id)                # report.runs, report.upcoming, report.next_run
client.soft_delete(s.id, reason="replaced")     # → DELETED-board-pack
```

Typed errors (`NotFoundError`, `ConflictError` with `.conflicts`, `DeletedError`,
`InvalidRequestError`, `TemporalUnavailableError`, `ServiceUnreachableError`, all subclassing
`SchedulerError`). Transport is pluggable (e.g. `RecordingTransport` for dry runs and tests).

### 3. Agent Skill / CLI (`skills/scheduler-management/`)

A generic CLI runner over `scheduler_client` that prints JSON (`{"ok": true, "data": ...}`) with
zero HTTP logic of its own — link `skills/scheduler-management/` into your agent's skills directory to use
it as an agent skill:

```bash
R="python3 skills/scheduler-management/scripts/scheduler_api.py"
$R --help                                  # lists every SDK method and signature
$R health
$R list status=all
$R --dry-run create name="Weekly report" workflow=ReportWorkflow task_queue=reports \
   'recurrence={"kind":"weekly","days":["mon","wed"],"at":"09:30"}' timezone=Europe/Paris
$R executions weekly-report limit=10
```

### 4. Temporal Workers: LLM, Router & Bash Executor (specs 006–008)

Workers are **off by default**. Enable them alongside the API with `SKILL_WORKER_ENABLED=true`:

```bash
SKILL_WORKER_ENABLED=true SKILL_LLM_BASE_URL=http://localhost:4000/v1 ./start.sh start
```

#### Request Contract & Failure Taxonomy

The catch-all dynamic workflow handles **any** workflow type name on the polled queue(s). Every
run takes exactly two arguments:

```json
["<executor>", {"...": "request context object"}]
```

- The first argument selects the executor (never the workflow type name):
  - `"bash"` → local shell executor (`execute_bash`, spec 008; requires `SKILL_BASH_ENABLED=true`)
  - `"router"` → route-only catalog selector (`router`, spec 007; enabled only when remote folders are configured)
  - any other non-empty string → LLM skill executor (`execute_skill`, specs 006–007)
- Failures are classified deterministically in Temporal:
  - **`BusinessException` (non-retryable):** malformed args, missing config, disabled gate, HTTP `4xx`, non-zero bash exit.
  - **`TechnicalException` (retryable):** HTTP `5xx`, network/timeout, non-JSON-object LLM output, missing `task_queue` from `router`, bash timeout or spawn failure.

#### Simple Mode vs. Multi-Agent & `router` Mode (spec 007)

- **Simple mode (default):** When `workers.json` (`WORKERS_CONFIG`) is absent or has `"agents": []`,
  the local worker runs as a single block polling `SKILL_TASK_QUEUES` — no `router` activity and no
  extra system prompt.
- **Multi-agent & `router` mode:** Copy [`workers.example.json`](workers.example.json) to
  `workers.json` and list remote agent folders (`path`, optional `name`, `description`, `task_queue`):
  - Each agent folder may contain `.env`, `AGENTS.md`, and `skills/*/SKILL.md` (or `skill/*/SKILL.md`).
  - Task-queue precedence for remote folders: remote `.env` (`SKILL_TASK_QUEUES` / `SKILL_TASK_QUEUE`)
    → `workers.json` `task_queue` → local `SKILL_TASK_QUEUES` (default `skills`).
  - The local worker adds the route-only `router` activity (`skills/router/SKILL.md`), which reads
    the catalog of all local + remote agents/skills and returns
    `{"task_queue", "agent", "activity", "reason"}` without dispatching.
  - Each remote agent folder runs its own standalone worker process, injecting its `AGENTS.md` and
    matching `SKILL.md` as system context into LLM calls:

```bash
uv run scheduler-worker --dir ../my-agent                # standalone activity worker (default mode)
uv run scheduler-worker --dir ../my-agent --mode full    # workflow + activity worker
uv run scheduler-worker --mode full --list-activities    # inspect discovered routing catalog JSON
```

#### Bash Executor (spec 008)

Opt-in local shell execution via `SKILL_BASH_ENABLED=true`. Pass `executor="bash"` with a params
object containing **either** `command` or `script` (never both), plus optional `args`, `cwd`, and
`timeout` (default `240s`, capped at `3300s` — process group is killed on timeout):

```json
// Script mode (executable .sh runs directly; non-executable runs via bash)
["bash", {"script": "/path/to/job.sh", "args": ["--out", "/tmp/out"], "cwd": "/path/to", "timeout": 600}]

// Inline command mode
["bash", {"command": "echo hello"}]
```

Completes with `{"exit_code": 0, "stdout_tail": "...", "stderr_tail": "...", "duration_seconds": 0.12}`
(tails truncated to 2000 chars). Without `SKILL_BASH_ENABLED`, requests fail immediately as a
`BusinessException` and nothing is spawned.

---

## Testing

```bash
uv run --extra dev pytest                                                  # unit & contract tests
python3 -m unittest discover -s skills/scheduler-management/scripts -p 'test_*.py' # agent skill tests (stdlib)
SCHEDULER_E2E=1 uv run --extra dev pytest                                  # + live Temporal E2E tests
```

---

## Project Layout & Docs

```text
app/                        # HTTP service package (FastAPI) — Swagger UI at /api
  __main__.py               # CLI entry point (`uv run scheduler`), optional worker gate
  api.py                    # FastAPI app (/api, /redoc, /openapi.json, /health)
  schedule_api.py           # Schedule REST controller (spec 004)
  schedule_manager.py       # High-level calendar schedules & soft delete (spec 003)
  schedule_models.py        # Pydantic recurrence & schedule models (spec 003)
  temporal_schedule_client.py # Low-level Temporal Schedule SDK wrapper (spec 002)
workers/                    # Temporal worker package (specs 006–008)
  workflows.py              # Catch-all dynamic workflows (SkillWorkflow, RoutableSkillWorkflow)
  activities.py             # LLM skill execution, named agent activities, router activity
  bash.py                   # Opt-in shell executor activity (spec 008)
  llm.py                    # OpenAI-compatible HTTP adapter (httpx2)
  config.py                 # workers.json, .env, AGENTS.md, and SKILL.md discovery
  runner.py                 # API-embedded & standalone worker runners
  __main__.py               # Standalone CLI (`uv run scheduler-worker`)
scheduler_client/           # Client SDK for the HTTP API (stdlib only, Python ≥ 3.9, spec 005)
skills/scheduler-management/ # Agent skill & generic CLI runner over scheduler_client
skills/router/              # Route-only skill prompt for multi-agent routing (spec 007)
docs/
  dev-guide.md              # Engineering principles, Temporal/SDK gotchas & testing tips
  scheduler-runtime.md      # Runtime activity & class diagrams (schedule → queue → worker → bash)
  scheduler-architecture.md # C4 component diagram & evidence table
specs/                      # Spec kit (specs/README.md tracks all FR implementation status)
memory/constitution.md      # Ratified project principles (compliance gate)
tests/                      # Pytest suite (unit, contract, time-skipping Temporal, E2E)
start.sh                    # Local process & optional docker compose manager
workers.example.json        # Template for multi-agent routing config
.env.example                # Environment variable template
AGENTS.md                   # Machine-oriented instructions for AI coding agents
```
