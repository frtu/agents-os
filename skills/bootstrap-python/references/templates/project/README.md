# {{TITLE}}

{{DESCRIPTION}}

## Getting started

```bash
uv sync --extra dev
uv run {{PROJECT_NAME}}
uv run --extra dev pytest
```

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
./start.sh restart
./start.sh --help
```

`.env` is loaded before start when present (variables already set in the shell win); the pid
and log go to `.run/` (git-ignored).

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
tests/                       # pytest suite
memory/constitution.md       # governing principles (the compliance gate)
specs/                       # spec kit: spec → plan → tasks
docs/architecture-{{PROJECT_NAME}}.md  # component diagram: dependencies & infra
start.sh                     # start / stop (command from pyproject [project.scripts])
AGENTS.md                    # agent guidance (CLAUDE.md imports it)
```
