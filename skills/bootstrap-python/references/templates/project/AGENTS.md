# AGENTS.md — {{TITLE}}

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
5. **Tick the status.** Mark the implemented FRs `- [x]` in `specs/README.md`, in the same change.

Pure chores (formatting, typos, dependency bumps) may skip step 1.

## What this project is

{{DESCRIPTION}}

## Project structure

- `{{PACKAGE}}/` — application package (`{{PACKAGE}}/__main__.py` is the CLI entry point)
{{#API}}
- `{{PACKAGE}}/api.py` — HTTP routes (FastAPI); Swagger UI at `/api`
{{/API}}
- `tests/` — pytest suite
- `docs/architecture-{{PROJECT_NAME}}.md` — component diagram (C4 dependency view); keep it current
- `start.sh` — start / stop the project (command comes from `pyproject.toml`)
- `memory/constitution.md` — principles every spec/plan must comply with
- `specs/` — spec kit (`_templates/` + `NNN-<feature>/` folders)
- `AGENTS.md` — agent guidance (this file); `CLAUDE.md` imports it

## Commands

```bash
uv sync --extra dev          # install
uv run {{PROJECT_NAME}}       # run
uv run --extra dev pytest    # test
./start.sh [start|stop|restart|status|logs] [--fg] [--all]   # start / stop locally
```

The start command is the first `[project.scripts]` entry in `pyproject.toml`; `start.sh` reads
it from there. Change how the project starts by editing `pyproject.toml`, never `start.sh`.
Agents: use `./start.sh start` / `./start.sh stop` (background, pid in `.run/app.pid`) and
read `.run/app.log`; use `--fg` only for one-shot runs. `start.sh` logs each step (`.env`
load, `uv sync`, docker compose, launch) with timestamps, creates `.env` from `.env.example`
if missing, and prints the served URLs after starting. `restart` restarts only the app —
pass `--all` to also bounce the docker compose stack. When `.env` sets `DOCKER_PATH`, `start` /
`stop` also bring that docker compose stack up / stop it (`--no-docker` to skip).
{{#API}}

## HTTP API & Swagger

`uv run {{PROJECT_NAME}}` / `./start.sh start` serve `{{PACKAGE}}.api:app` (uvicorn) on
`APP_HOST`:`APP_PORT` (default `127.0.0.1`:`{{PORT}}`); the startup banner in `.run/app.log`
lists the URLs:

- Swagger UI: `http://localhost:{{PORT}}/api` (`/` redirects here)
- ReDoc: `http://localhost:{{PORT}}/redoc` · OpenAPI JSON: `http://localhost:{{PORT}}/openapi.json`
- Health: `http://localhost:{{PORT}}/health`

Rules: every route is spec-first (FR id in its docstring), typed with pydantic models (they are
the Swagger schemas), tagged, and covered by a `TestClient` test in `tests/`. Keep Swagger at
`/api`; if you move it, update `{{PACKAGE}}/__main__.py` (banner), `README.md` and this file in
the same change. Check a new route renders in Swagger before calling it done.

Adding a feature's routes (the pattern to follow):

1. **One controller module per feature** — `{{PACKAGE}}/<feature>_api.py` with an `APIRouter`
   (prefix + tags) and an `install(app)` that includes it and registers its exception handlers;
   call it from `{{PACKAGE}}/api.py`. Add its tag to `openapi_tags` there.
2. **Usable from Swagger** — give request bodies `Body(openapi_examples=...)` (one example per
   common case) and add a test that sends every example, so they never go stale.
3. **Errors** — map domain exceptions to HTTP codes in one place (404 / 409 / 400, 503 when a
   downstream is unreachable) with a single pydantic error body declared in `responses=`.
4. **Downstreams stay optional** — connect to databases / peer services lazily through a
   FastAPI dependency (`Depends(get_x)`), never at import or startup, so the service and
   `/health` stay up while a downstream is down. Tests swap it with
   `app.dependency_overrides[get_x]` and an in-memory fake.
{{/API}}

## Architecture doc — keep it current (mandatory)

`docs/architecture-{{PROJECT_NAME}}.md` is the component diagram of this project (C4 dependency view).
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
feature and requirement — never in this file. Keep this file to agent guidance; when a change
lands, tick its FRs there in the same change.
