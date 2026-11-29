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

Pure chores (formatting, typos, dependency bumps) may skip step 1.

## What this project is

{{DESCRIPTION}}

## Project structure

- `{{PACKAGE}}/` — application package (`{{PACKAGE}}/__main__.py` is the CLI entry point)
- `tests/` — pytest suite
- `start.sh` — start / stop the project (command comes from `pyproject.toml`)
- `memory/constitution.md` — principles every spec/plan must comply with
- `specs/` — spec kit (`_templates/` + `NNN-<feature>/` folders)
- `AGENTS.md` — agent guidance (this file); `CLAUDE.md` imports it

## Commands

```bash
uv sync --extra dev          # install
uv run {{PROJECT_NAME}}       # run
uv run --extra dev pytest    # test
./start.sh [start|stop|restart|status|logs] [--fg]   # start / stop locally
```

The start command is the first `[project.scripts]` entry in `pyproject.toml`; `start.sh` reads
it from there. Change how the project starts by editing `pyproject.toml`, never `start.sh`.
Agents: use `./start.sh start` / `./start.sh stop` (background, pid in `.run/app.pid`) and
read `.run/app.log`; use `--fg` only for one-shot runs. When `.env` sets `DOCKER_PATH`, `start` /
`stop` also bring that docker compose stack up / stop it (`--no-docker` to skip).

## Current status

Bootstrapped skeleton — no features yet.
