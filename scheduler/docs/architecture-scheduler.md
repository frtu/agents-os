# Scheduler — component diagram

> Reverse-engineered from the code at 7256b29 (working tree) on 2026-11-29. Evidence paths are relative to the repo root. ⚠ marks components inferred without code.

## Summary

Scheduler is a Python project whose CLI only prints its version (`app/__main__.py:7`); its runtime
dependencies are the Temporal Python SDK (`pyproject.toml:9`) and pydantic (`pyproject.toml:8`).
The high-level `app/schedule_manager.py` (spec 003, pydantic models in `app/schedule_models.py`)
sits on the schedule utility `app/temporal_schedule_client.py` (spec 002). Dependencies are read in C4 order, inside-out: **infra middleware with a direct
connection** (database, queue, cache) — none yet; then **downstream components over RPC** — the
Temporal frontend (gRPC, `TEMPORAL_ADDRESS`, `.env.example:9`), which `start.sh` starts as a local
docker compose stack through `DOCKER_PATH` (`.env.example:6`). The CLI does not call the client yet.
It runs locally with `uv` via `./start.sh`, which launches the `[project.scripts]` entry from
`pyproject.toml`.

## Component diagram

```mermaid
flowchart TB
    subgraph UP["Upstream — callers & triggers"]
        operator(["Operator / agent: ./start.sh"])
    end
    subgraph SVC["Scheduler"]
        cli(["uv run scheduler"])
        core["app.__main__:main"]
        manager["app.schedule_manager: ScheduleManager"]
        sched_client["app.temporal_schedule_client: TemporalScheduleClient"]
    end
    subgraph DOWN["Downstream — RPC peers & middleware"]
        temporal["Temporal server (frontend, gRPC)"]
        temporal_db[("⚠ Temporal persistence DB (owned by Temporal)")]
    end
    subgraph XC["Cross-cutting — local runtime & tooling"]
        start_sh["start.sh (start / stop / status)"]
        compose["docker compose stack: DOCKER_PATH"]
        uv["uv (sync + run)"]
    end

    operator -->|"start / stop / status"| start_sh
    start_sh -.->|"docker compose up -d / stop / ps"| compose
    start_sh -.->|"uv sync, uv run"| uv
    uv -->|"runs [project.scripts] entry"| cli
    cli -->|"calls main()"| core
    compose -.->|"starts containers"| temporal
    manager -->|"calls (create / update / toggle / soft delete via re-create / executions)"| sched_client
    sched_client -->|"gRPC: Schedule CRUD, backfill, describe, list_workflows (TEMPORAL_ADDRESS / TEMPORAL_NAMESPACE, no auth locally)"| temporal
    temporal -->|"persistence & visibility (not a direct scheduler connection)"| temporal_db

    classDef service fill:#dbeafe,stroke:#1d4ed8
    classDef upstream fill:#dcfce7,stroke:#15803d
    classDef downstream fill:#fef9c3,stroke:#a16207
    classDef crosscut fill:#f3e8ff,stroke:#7e22ce
    classDef inferred fill:#fee2e2,stroke:#b91c1c,stroke-dasharray:5 5
    class cli,core,manager,sched_client service
    class operator upstream
    class start_sh,compose,uv crosscut
    class temporal downstream
    class temporal_db inferred
```

## Flows in a nutshell

1. Operator → `./start.sh start` → `docker compose up -d` in `DOCKER_PATH` → uv sync → `uv run scheduler` in the background (pid and log in `.run/`).
2. `uv run scheduler` → `app.__main__:main` → prints the version and exits (no I/O, no network).
3. Operator → `./start.sh stop` → stops the app (SIGTERM, then SIGKILL) → `docker compose stop` on the stack.
4. Library call (not yet from the CLI): `TemporalScheduleClient.connect()` → Temporal frontend over gRPC → create / describe / list / update / pause / trigger / backfill / delete schedules; execution log via `describe` + `list_workflows` on `TemporalScheduledById`. Temporal → its own persistence DB.

## Components and evidence

Ordered as the C4 dependency read: middleware with a direct connection first, then RPC downstreams, then the service and its tooling.

| Component | Layer | Kind | What flows | Auth | Evidence |
| --- | --- | --- | --- | --- | --- |
| Direct middleware (database / queue / cache) | middleware | none found | — (no driver or connection config; Temporal is an RPC peer) | none found | `pyproject.toml:7`, `app/__main__.py` |
| Temporal server (frontend) | downstream | RPC peer (gRPC, Temporal Python SDK) | Schedule CRUD, backfill, trigger, describe, list schedules / workflows | none locally; `tls=` / `api_key=` passthrough on `connect()` for Temporal Cloud | `pyproject.toml:9`, `.env.example:9`, `app/temporal_schedule_client.py:221` |
| ScheduleManager | service | library (spec 003) | high-level READ / CREATE / MODIFY / TOGGLE / SOFT DELETE (`DELETED-<id>`) / executions; name + recurrence stored in the action memo key `schedule_manager` | inherits the client's | `app/schedule_manager.py`, `app/schedule_models.py` |
| Scheduler CLI | service | CLI entry point | `scheduler = "app.__main__:main"`; prints the version | none | `pyproject.toml:15`, `app/__main__.py:6`, `app/__main__.py:7` |
| Operator / agent | upstream | human or coding agent | `start` / `stop` / `restart` / `status` / `logs` commands | none (local shell) | `start.sh`, `README.md`, `AGENTS.md` |
| `start.sh` | cross-cutting | local process manager | app pid `.run/app.pid`, log `.run/app.log`; start command read from `[project.scripts]` | none | `start.sh:58`, `start.sh:78`, `start.sh:140` |
| docker compose stack | cross-cutting | local infra (dev) | `docker compose up -d` / `stop` / `ps` in the folder `DOCKER_PATH` points to (`../docker/temporal`) | none | `.env.example:6`, `start.sh:112`, `start.sh:118`, `start.sh:175` |
| uv | cross-cutting | build & run tool | `uv sync`, `uv run` | none | `start.sh:78`, `pyproject.toml:18` |

## Runtime specs

| Spec | Value | Evidence |
| --- | --- | --- |
| Python | `>=3.13` | `pyproject.toml:6` |
| Build backend | `hatchling` | `pyproject.toml:18`, `pyproject.toml:19` |
| Runtime dependencies | `temporalio>=1.37.0` (locked 1.37.0), `pydantic>=2.14.4` (locked 2.14.4) | `pyproject.toml:8`, `pyproject.toml:9`, `uv.lock` |
| Dev / test dependencies | `pytest>=8.0.0` | `pyproject.toml:11` |
| Package manager / runner | uv (`uv sync`, `uv run`) | `start.sh:78`, `README.md` |
| Container image | none (no Dockerfile; runs on the host via uv) | `pyproject.toml`, `start.sh` |
| Local infra dependency | docker compose folder from `DOCKER_PATH` (`../docker/temporal`) | `.env.example:6` |
| Schema migrations | none owned here | `pyproject.toml` |
| Observability | stdout/stderr to `.run/app.log` only | `start.sh:140` |

## Components not defined in this repo

| Component | Clue | Evidence | Confidence |
| --- | --- | --- | --- |
| ⚠ Temporal persistence DB — transitive, not a direct connection | The compose stack outside this repo (`../docker/temporal`) runs Temporal on a SQL store; scheduler never connects to it — Temporal owns it | `.env.example:6` | low |
| ⚠ Drift: client not wired to the CLI | `ScheduleManager` / `TemporalScheduleClient` exist, but `main()` never calls them: the stack starts with the app, yet the app makes no Temporal RPC at runtime | `app/__main__.py:7`, `app/temporal_schedule_client.py` | high |
