# AGENTS.md — Scheduler

Guidance for AI coding agents (Claude Code, Codex, Cursor, …) working in this repo. Read this first, then the spec kit.

## Workflow — spec-first (mandatory)

Ratified as Constitution **Principle 1** (`memory/constitution.md`). Every change to application behaviour starts in `specs/` before any code:

1. **Spec first.** Add or update `specs/NNN-<feature>/spec.md` (and `plan.md` / `tasks.md`
   when scope warrants) with numbered, testable **FR-N** requirements and **Acceptance
   Criteria**. If it touches a principle, amend `memory/constitution.md` (with a version bump).
2. **Then code.** Implement to satisfy the spec; cite the spec id in comments (e.g. `spec 001 FR-2`).
3. **Then tests.** Every behavioural change lands with tests linked to its spec id
   (e.g. `test_..._fr2`). Run `uv run --extra dev pytest` before calling it done.
4. **Keep them in sync.** If implementation forces a design change, update the spec.
5. **Tick the status.** Mark the implemented FRs `- [x]` in `specs/README.md`.

Pure chores (formatting, typos, dependency bumps) may skip step 1.

## What this project is

TODO

## Project structure

- `app/` — application package (`app/__main__.py` is the CLI entry point; delegates to `workers/` iff `SKILL_WORKER_ENABLED` is set)
- `app/api.py` — HTTP routes (FastAPI); Swagger UI at `/api`; schedule routes in `app/schedule_api.py`
- `workers/` — Temporal worker package (specs 006 & 007): dynamic workflows (`workflows.py`),
  activities + `router` (`activities.py`), bash executor (`bash.py`, spec 008), LLM adapter (`llm.py`),
  local/remote agent folder config (`config.py`), runner & standalone CLI (`runner.py`, `__main__.py`)
- `tests/` — pytest suite
- `scheduler_client/` — client SDK for the HTTP API (spec 005). **Standard library only** and never imports `app`: the skill imports it without installing anything. A route change in `app/schedule_api.py` updates the SDK in the same change (`tests/test_scheduler_client.py` is the contract test)
- `skill/scheduler-api/` — agent skill: `SKILL.md` + one generic runner (`scripts/scheduler_api.py <method> [args]`) over `scheduler_client`; no HTTP or API knowledge of its own — new SDK methods show up in its `--help` automatically
- `skill/router/` — route-only skill (`SKILL.md`, spec 007) used by the `router` activity when remote agent folders are configured in `workers.json` (`workers.example.json` is the template)
- `docs/architecture-scheduler.md` — component diagram (C4 dependency view); keep it current
- `start.sh` — start / stop the project (command comes from `pyproject.toml`)
- `memory/constitution.md` — principles every spec/plan must comply with
- `specs/` — spec kit (`_templates/` + `NNN-<feature>/` folders)
- `AGENTS.md` — agent guidance (this file); `CLAUDE.md` imports it

## Commands

```bash
uv sync --extra dev          # install
uv run scheduler             # run HTTP API (+ local worker if SKILL_WORKER_ENABLED)
uv run scheduler-worker --dir /path/to/agent  # run standalone activity worker in any agent folder
uv run --extra dev pytest    # test
SCHEDULER_E2E=1 uv run --extra dev pytest   # + live tests against the local Temporal
python3 -m unittest discover -s skill/scheduler-api/scripts -p 'test_*.py'   # agent skill tests
./start.sh [start|stop|restart|status|logs] [--fg]   # start / stop locally
```

The start command is the first `[project.scripts]` entry in `pyproject.toml`; `start.sh` reads
it from there. Change how the project starts by editing `pyproject.toml`, never `start.sh`.
Agents: use `./start.sh start` / `./start.sh stop` (background, pid in `.run/app.pid`) and
read `.run/app.log`; use `--fg` only for one-shot runs. When `.env` sets `DOCKER_PATH`, `start` /
`stop` also bring that docker compose stack up / stop it (`--no-docker` to skip).
`./start.sh stop` (and `restart`) also runs `stop-kill-port-8000.sh`, which force-kills whatever
still holds port 8000 (`kill -9`; a no-op when the port is free).

## HTTP API & Swagger

`uv run scheduler` / `./start.sh start` serve `app.api:app` (uvicorn) on
`APP_HOST`:`APP_PORT` (default `127.0.0.1`:`8000`); the startup banner in `.run/app.log`
lists the URLs:

- Swagger UI: `http://localhost:8000/api` (`/` redirects here)
- ReDoc: `http://localhost:8000/redoc` · OpenAPI JSON: `http://localhost:8000/openapi.json`
- Health: `http://localhost:8000/health`

Rules: every route is spec-first (FR id in its docstring), typed with pydantic models (they are
the Swagger schemas), tagged, and covered by a `TestClient` test in `tests/`. Keep Swagger at
`/api`; if you move it, update `app/__main__.py` (banner), `README.md` and this file in
the same change. Check a new route renders in Swagger before calling it done. Schedule routes
(spec 004) live in `app/schedule_api.py`; tests override `get_manager` with the in-memory
fake in `tests/fake_temporal.py`.

## Architecture doc — keep it current (mandatory)

`docs/architecture-scheduler.md` is the component diagram of this project (C4 dependency view).
Update it **in the same change** whenever you add or remove an external touchpoint:

1. **Direct middleware first** — a database, cache, message queue, object storage, search or
   workflow engine the code connects to: driver/SDK in `pyproject.toml`, the config/env key that
   wires it, owned vs shared (migrations here = owned).
2. **Then RPC downstreams** — peer services and cloud APIs (HTTP, gRPC, SDK): base URL/env key
   and the auth mechanism.
3. **Then upstream callers / triggers and cross-cutting** (auth issuer, observability, CI/CD,
   the `DOCKER_PATH` compose stack).

Each change touches the Mermaid diagram (node + labelled edge), one *Components and evidence*
row citing repo-relative paths in backticks (`path:line` for values), and *Runtime specs* when a
pin changes. A guess is ⚠ and goes in *Components not defined in this repo*. Copy names exactly;
never write secret values. For a full refresh from the code, run the
`/architecture-reverse-engineering` skill on this repo (it keeps the headings and gates the doc).

## Implementation status

Tracked **only** in [`specs/README.md`](specs/README.md) as `- [ ]` / `- [x]` tick boxes per
feature and requirement — never in this file. When a change lands, tick its FRs there in the
same change.
