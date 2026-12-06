# Scheduler

TODO: what this project is and why it exists.

## Getting started

```bash
uv sync --extra dev
uv run scheduler
uv run --extra dev pytest
```

## HTTP API & Swagger

`uv run scheduler` (or `./start.sh start`) serves the FastAPI app in `app/api.py`
with uvicorn and prints the URLs on startup (`./start.sh logs` shows them when run in the background):

| What | URL |
| --- | --- |
| **Swagger UI** (try every route from the browser) | <http://localhost:8000/api> |
| ReDoc | <http://localhost:8000/redoc> |
| OpenAPI schema (JSON) | <http://localhost:8000/openapi.json> |
| Health (liveness) | <http://localhost:8000/health> |

`/` redirects to the Swagger UI. Host and port come from `APP_HOST` / `APP_PORT` (defaults
`127.0.0.1` / `8000`), set in `.env` or the shell:

```bash
APP_PORT=9000 ./start.sh start    # Swagger at http://localhost:9000/api
```

Every route added to `app/api.py` shows up in Swagger automatically, with its pydantic
request/response models as schemas. `APP_HOST=0.0.0.0` exposes the service beyond this machine;
there is no auth yet, so add it first.

### Schedule routes (spec 004)

The Temporal schedules are managed from Swagger (`app/schedule_api.py`). The create endpoint
ships examples (weekly, monthly on the 2nd Tuesday, weekdays, interval, yearly, once, cron):
pick one in **Try it out** and send it.

| Method & path | What |
| --- | --- |
| `GET /schedules?status=active\|inactive\|all` | List (soft-deleted never listed) |
| `GET /schedules/deleted` | List soft-deleted (`DELETED-<id>`) |
| `GET /schedules/{id}` | Get one |
| `POST /schedules?force=false` | Create (409 on a similar schedule unless `force`) |
| `PATCH /schedules/{id}?force=false` | Modify the fields sent |
| `POST /schedules/{id}/activate` · `/deactivate` · `PUT /schedules/{id}/active` | Toggle |
| `POST /schedules/{id}/run` | Run now (202) |
| `DELETE /schedules/{id}?reason=` | Soft delete → `DELETED-<id>` |
| `POST /schedules/{id}/restore?active=` | Restore |
| `GET /schedules/{id}/executions` · `GET /executions` | Recent runs, upcoming, `next_run` |

Errors: 404 `not_found`, 409 `conflict` (with `conflicts`) / `deleted`, 400 `rejected`,
422 validation, 503 `temporal_unavailable` (the service and `/health` stay up while Temporal is down).

### Client SDK (spec 005)

`scheduler_client/` is a Python client for the schedule API — standard library only
(Python ≥ 3.9), it never imports the service, so any tool can use it without the server's
dependencies (it is also in the wheel):

```python
from scheduler_client import SchedulerClient, ConflictError, recurrence as r

client = SchedulerClient()                      # $SCHEDULER_API_URL or http://localhost:8000
s = client.create(name="Board pack", workflow="BoardPackWorkflow", task_queue="reports",
                  recurrence=r.monthly_weekday(2, "tue", "08:00"), timezone="Europe/Paris")
print(s.id, s.next_run)                         # typed: next_run is an aware datetime
report = client.executions(s.id)                # report.last.status, report.next_run, …
client.soft_delete(s.id, reason="replaced")     # → DELETED-board-pack
```

Errors are typed (`NotFoundError`, `ConflictError` with `.conflicts`, `DeletedError`,
`InvalidRequestError`, `TemporalUnavailableError`, `ServiceUnreachableError`, all
`SchedulerError`). The transport is pluggable (`RecordingTransport` for dry runs and tests).

### Agent skill / CLI

`skill/scheduler-api/` is an agent skill (works for humans too): `SKILL.md` plus one generic
runner that calls any `SchedulerClient` method and prints JSON — no HTTP code of its own:

```bash
R="python3 skill/scheduler-api/scripts/scheduler_api.py"
$R --help                                  # lists the SDK methods and signatures
$R list status=all
$R --dry-run create name="Weekly report" workflow=ReportWorkflow task_queue=reports \
   'recurrence={"kind":"weekly","days":["mon","wed"],"at":"09:30"}' timezone=Europe/Paris
$R executions weekly-report limit=10
```

Base URL from `SCHEDULER_API_URL` (default `http://localhost:8000`). Tests:
`python3 -m unittest discover -s skill/scheduler-api/scripts -p 'test_*.py'`.
Link it into your agent's skills directory to use it as a skill.

### Skill workers & router (specs 006 & 007)

Temporal workers live in `workers/`. Off by default: set `SKILL_LLM_*` and activate
`SKILL_WORKER_ENABLED=true` (also `1` / `yes` / `on`) so `./start.sh start` polls Temporal
beside the API. Queues come from `SKILL_TASK_QUEUES` (default `skills`).

- **Simple mode (default):** When `workers.json` (`WORKERS_CONFIG`) is absent or has `"agents": []`,
  it runs as a single local block identical to spec 006 — no `router` activity or extra workers.
- **Multi-agent & `router` mode:** Copy `workers.example.json` to `workers.json` to reference
  remote agent folders (each may contain `.env` for a `SKILL_TASK_QUEUES` override else local
  fallback, `AGENTS.md`, and `skills/*/SKILL.md`). The local worker layers the route-only `router`
  activity (`skill/router/SKILL.md`) on top to return `{"task_queue", "agent", "activity", "reason"}`,
  while each remote agent folder runs its own standalone activity worker:

```bash
SKILL_WORKER_ENABLED=true SKILL_LLM_BASE_URL=http://localhost:4000/v1 ./start.sh start
uv run scheduler-worker --dir ../my-agent                # standalone activity worker for an agent folder
uv run scheduler-worker --mode full --list-activities    # inspect discovered routing catalog
```

`SKILL_LLM_BASE_URL` is joined with `/chat/completions` (include `/v1` yourself when the gateway
needs it). Optional: `SKILL_LLM_API_KEY` (Bearer), `SKILL_LLM_MODEL`,
`SKILL_LLM_TIMEOUT` (default 120 seconds, must be under 300). A schedule created as usual, with
`args: ["weekly-report", {"region": "eu"}]` and `task_queue: "skills"`, is enough to fire a run.
With the flag unset, the API behaves as before and nothing polls.

## Start / stop

`./start.sh` runs the project locally with [uv](https://docs.astral.sh/uv/). The start command
is **not** in the script: it is the first entry under `[project.scripts]` in `pyproject.toml`
(`scheduler = "app.__main__:main"` → `uv run scheduler`). Change it there.

```bash
./start.sh                # = start: uv sync, then run in the background
./start.sh start --fg     # run in the foreground (Ctrl-C to stop)
./start.sh status         # running? (exit 1 when not)
./start.sh logs           # follow .run/app.log
./start.sh stop           # SIGTERM, then SIGKILL after $STOP_TIMEOUT (10s)
./start.sh restart
./start.sh --help
```

`.env` is loaded before start when present (variables already set in the shell win); the pid
and log go to `.run/` (git-ignored).

### Docker compose dependency (optional)

Set `DOCKER_PATH` in `.env` to a folder holding a `docker-compose.yml` (relative to this
project, e.g. `DOCKER_PATH=../docker/temporal`). Then `./start.sh start` runs `docker compose up -d`
there before the app, `./start.sh stop` runs `docker compose stop` after it, and
`./start.sh status` lists the stack's services. Leave it empty for no docker; use `--no-docker`
to skip it for one run.

```bash
cp .env.example .env      # activates DOCKER_PATH from the example
```

## Layout

```text
app/                 # HTTP service package (FastAPI) — Swagger UI at /api
app/api.py           # HTTP routes (FastAPI) — Swagger UI at /api
app/schedule_api.py  # schedule controller (spec 004)
workers/             # Temporal worker package: workflows, activities, router, LLM adapter, standalone CLI (specs 006 & 007)
scheduler_client/    # client SDK for the API (stdlib only, spec 005)
skill/scheduler-api/ # agent skill: drive the API from the CLI via the SDK (SKILL.md, scripts/, references/)
skill/router/        # route-only agent skill for routing requests across agent task queues (spec 007)
workers.example.json # optional template for referencing remote agent folders (simple mode when absent)
tests/               # pytest suite
memory/constitution.md  # governing principles (the compliance gate)
specs/               # spec kit: spec → plan → tasks
docs/                # architecture-scheduler.md: component diagram (dependencies & infra)
start.sh             # start / stop (command from pyproject [project.scripts])
```
