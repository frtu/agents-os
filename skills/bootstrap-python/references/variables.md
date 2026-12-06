# bootstrap-python — variables

Every value the skill needs before it renders a project. **Gate:** the agent MUST resolve
every **ask** variable — from the request or conversation context, or by asking — before the
script runs. A default is only a *suggested answer*, never a silent fallback.

`test_bootstrap_python.py` checks that every `{{PLACEHOLDER}}` and every `{{#FLAG}}` section 
used in the templates is listed here; add a row whenever a template gains a new one.

## Variables

| Variable | Placeholder | CLI flag | Kind | Suggested default | Rule |
| --- | --- | --- | --- | --- | --- |
| Target folder | — | `target` (positional) | ask | current directory, if empty | Absolute path; created if missing |
| Project name | `{{PROJECT_NAME}}` | `--name` | ask | target folder name | kebab-case: `^[a-z][a-z0-9]*(-[a-z0-9]+)*$` |
| Package | `{{PACKAGE}}` | `--package` | ask | `app` (or `auto` → `my_tool`) | lowercase identifier: `^[a-z_][a-z0-9_]*$` |
| Description | `{{DESCRIPTION}}` | `--description` | ask | — (`TODO: one-line description` only if the user says to leave it) | One line; goes into pyproject, README, AGENTS.md |
| Python version | `{{PYTHON_VERSION}}` | `--python` | ask | `3.13` | `requires-python = ">=…"`, plan template |
| HTTP API (Swagger) | `{{#API}}` / `{{^API}}` sections | `--api` / `--no-api` | ask | `--api` (yes) | Yes: FastAPI + uvicorn service, Swagger UI at `/api`, ReDoc `/redoc`, OpenAPI `/openapi.json`, `/health`; no: plain CLI, no dependencies |
| HTTP port | `{{PORT}}` | `--port` | ask (only with `--api`) | `8000` | Integer 1–65535; default `APP_PORT` in `.env.example` and the documented Swagger URL `http://localhost:<port>/api` |
| Docker path | `{{DOCKER_PATH}}` | `--docker-path` | ask | empty (no docker) | Folder with a `docker-compose.yml`, relative to the project root (e.g. `../docker/<stack>`); written to `.env.example` as `DOCKER_PATH` |
| Docker UI port line | `{{DOCKER_UI_PORT_LINE}}` | — | derived | `DOCKER_UI_PORT=8080` when `--docker-path` is set, commented out otherwise | Rendered into `.env.example` as the stack's web UI port; `./start.sh start` prints it as the Docker UI URL. Not asked |
| Title | `{{TITLE}}` | — | derived | `my-tool` → `My Tool` | From the project name; not asked |
| Date | `{{DATE}}` | `--date` | derived | today (from context) | ISO `YYYY-MM-DD`; spec + constitution ratification |

**Kinds:** *ask* = must come from context or the user; *derived* = computed, shown in the
summary but never asked.

## Resolve, then ask once

1. **From context.** Fill each *ask* variable the request or conversation states or clearly
   implies (e.g. "bootstrap `~/git/scheduler`" gives target and name; "like project X" does
   **not** give a description).
2. **Ask for the rest in a single round** — one question per missing variable, the suggested
   default first as `(Recommended)`:

   | Variable | Question |
   | --- | --- |
   | Target folder | Which folder should the project be created in? |
   | Project name | What kebab-case project name? (default: `<folder>`) |
   | Package | What import package name? (`app` / `<name_with_underscores>`) |
   | Description | What one-line description should the project carry? |
   | Python version | Which minimum Python version? (`3.13` / `3.12`) |
   | HTTP API | Should the project expose an HTTP API with Swagger UI at `/api`? (yes / no, CLI only) |
   | HTTP port | Which local port should it listen on? (`8000`) — skip when there is no API |
   | Docker path | Should `./start.sh` also start a docker compose stack? (none / `../docker/<stack>`) |

3. **Validate** against the *Rule* column. On a bad value, re-ask only that variable.
4. **Confirm** by showing the resolved table (all ten rows, including derived), then run
   the script. Skip the confirmation only when every *ask* value came verbatim from the user.
