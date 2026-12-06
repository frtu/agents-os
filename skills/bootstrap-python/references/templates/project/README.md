# {{TITLE}}

{{DESCRIPTION}}

## Getting started

```bash
uv sync --extra dev
uv run {{PROJECT_NAME}}
uv run --extra dev pytest
```
{{#API}}

## HTTP API & Swagger

`uv run {{PROJECT_NAME}}` (or `./start.sh start`) serves the FastAPI app in `{{PACKAGE}}/api.py`
with uvicorn and prints the URLs on startup (`./start.sh logs` shows them when run in the background):

| What | URL |
| --- | --- |
| **Swagger UI** (try every route from the browser) | <http://localhost:{{PORT}}/api> |
| ReDoc | <http://localhost:{{PORT}}/redoc> |
| OpenAPI schema (JSON) | <http://localhost:{{PORT}}/openapi.json> |
| Health (liveness) | <http://localhost:{{PORT}}/health> |

`/` redirects to the Swagger UI. Host and port come from `APP_HOST` / `APP_PORT` (defaults
`127.0.0.1` / `{{PORT}}`), set in `.env` or the shell:

```bash
APP_PORT=9000 ./start.sh start    # Swagger at http://localhost:9000/api
```

Every route added to `{{PACKAGE}}/api.py` shows up in Swagger automatically, with its pydantic
request/response models as schemas. `APP_HOST=0.0.0.0` exposes the service beyond this machine;
there is no auth yet, so add it first.
{{/API}}

## Start / stop

`./start.sh` runs the project locally with [uv](https://docs.astral.sh/uv/). The start command
is **not** in the script: it is the first entry under `[project.scripts]` in `pyproject.toml`
(`{{PROJECT_NAME}} = "{{PACKAGE}}.__main__:main"` → `uv run {{PROJECT_NAME}}`). Change it there.

```bash
./start.sh                # = start: uv sync, then run in the background
./start.sh start --fg     # run in the foreground (Ctrl-C to stop)
./start.sh status         # running? (exit 1 when not)
./start.sh logs           # follow .run/app.log
./start.sh stop           # SIGTERM, then SIGKILL after $STOP_TIMEOUT (10s)
./start.sh restart        # app only; add --all to also bounce the docker stack
./start.sh --help
```

Every command logs what it does with timestamps (`.env` load, `uv sync`, docker compose,
launch). `.env` is created from `.env.example` on first run if missing; then it is loaded
before start (variables already set in the shell win); the pid and log go to `.run/`
(git-ignored). After a start, `start.sh` prints the URLs the app serves.

### Docker compose dependency (optional)

Set `DOCKER_PATH` in `.env` to a folder holding a `docker-compose.yml` (relative to this
project, e.g. `DOCKER_PATH=../docker/<stack>`). Then `./start.sh start` runs `docker compose up -d`
there before the app, `./start.sh stop` runs `docker compose stop` after it, and
`./start.sh status` lists the stack's services. Leave it empty for no docker; use `--no-docker`
to skip it for one run.

```bash
cp .env.example .env      # activates DOCKER_PATH from the example
```

## Layout

```text
{{PACKAGE}}/                  # application package
{{#API}}
{{PACKAGE}}/api.py            # HTTP routes (FastAPI) — Swagger UI at /api
{{/API}}
tests/                       # pytest suite
memory/constitution.md       # governing principles (the compliance gate)
specs/                       # spec kit: spec → plan → tasks
docs/architecture-{{PROJECT_NAME}}.md  # component diagram: dependencies & infra
start.sh                     # start / stop (command from pyproject [project.scripts])
AGENTS.md                    # agent guidance (CLAUDE.md imports it)
```
