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

### Agent skill / CLI

`skill/scheduler-api/` is an agent skill (works for humans too) that drives this API from the
shell — list, create with calendar-style flags, toggle, run, soft delete / restore, executions:

```bash
skill/scheduler-api/scripts/scheduler-api.sh list --status all
skill/scheduler-api/scripts/scheduler-api.sh create --name "Weekly report" --workflow ReportWorkflow \
    --task-queue reports --weekly mon,wed --at 09:30 --tz Europe/Paris --dry-run
skill/scheduler-api/scripts/scheduler-api.sh executions weekly-report
```

Base URL from `SCHEDULER_API_URL` (default `http://localhost:8000`). Details:
`skill/scheduler-api/references/usage.md`; tests: `skill/scheduler-api/scripts/scheduler-api.sh --test`.
Link it into your agent's skills directory to use it as a skill.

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
app/                 # application package
app/api.py           # HTTP routes (FastAPI) — Swagger UI at /api
app/schedule_api.py  # schedule controller (spec 004)
skill/scheduler-api/ # agent skill: drive the API from the CLI (SKILL.md, scripts/, references/)
tests/               # pytest suite
memory/constitution.md  # governing principles (the compliance gate)
specs/               # spec kit: spec → plan → tasks
docs/                # architecture-scheduler.md: component diagram (dependencies & infra)
start.sh             # start / stop (command from pyproject [project.scripts])
```
