# Scheduler — component diagram

> Reverse-engineered from the code at 7256b29 (working tree) on 2026-11-29. Evidence paths are relative to the repo root. ⚠ marks components inferred without code.

## Summary

Scheduler is a freshly bootstrapped Python CLI. Its only behaviour today is printing its version
(`app/__main__.py:7`); it has no runtime dependencies (`pyproject.toml:7`), no API surface and no
callers. Dependencies are read in C4 order, inside-out: **infra middleware with a direct
connection** (database, queue, cache) — none yet; then **downstream components over RPC** — a
Temporal server is the intended one. `start.sh` starts it as a local docker compose stack
through `DOCKER_PATH` (`.env.example:6`), but no Temporal SDK or client exists in the code yet.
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
    end
    subgraph DOWN["Downstream — RPC peers & middleware"]
        temporal["⚠ Temporal server (frontend, gRPC)"]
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
    core -.->|"⚠ intended: workflow RPC — no client yet"| temporal
    temporal -->|"persistence & visibility (not a direct scheduler connection)"| temporal_db

    classDef service fill:#dbeafe,stroke:#1d4ed8
    classDef upstream fill:#dcfce7,stroke:#15803d
    classDef downstream fill:#fef9c3,stroke:#a16207
    classDef crosscut fill:#f3e8ff,stroke:#7e22ce
    classDef inferred fill:#fee2e2,stroke:#b91c1c,stroke-dasharray:5 5
    class cli,core service
    class operator upstream
    class start_sh,compose,uv crosscut
    class temporal,temporal_db inferred
```

## Flows in a nutshell

1. Operator → `./start.sh start` → `docker compose up -d` in `DOCKER_PATH` → uv sync → `uv run scheduler` in the background (pid and log in `.run/`).
2. `uv run scheduler` → `app.__main__:main` → prints the version and exits (no I/O, no network).
3. Operator → `./start.sh stop` → stops the app (SIGTERM, then SIGKILL) → `docker compose stop` on the stack.
4. ⚠ Intended, not wired: scheduler → Temporal server over gRPC (workflow / activity RPC); Temporal → its own persistence DB.

## Components and evidence

Ordered as the C4 dependency read: middleware with a direct connection first, then RPC downstreams, then the service and its tooling.

| Component | Layer | Kind | What flows | Auth | Evidence |
| --- | --- | --- | --- | --- | --- |
| Direct middleware (database / queue / cache) | middleware | none found | — (`dependencies = []`; no driver, client or connection config) | none found | `pyproject.toml:7`, `app/__main__.py` |
| RPC downstream peers | downstream | none wired | — (no SDK, base URL or channel in code; Temporal is ⚠ below) | none found | `pyproject.toml:7`, `app/__init__.py` |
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
| Runtime dependencies | none (`dependencies = []`) | `pyproject.toml:7` |
| Dev / test dependencies | `pytest>=8.0.0` | `pyproject.toml:11` |
| Package manager / runner | uv (`uv sync`, `uv run`) | `start.sh:78`, `README.md` |
| Container image | none (no Dockerfile; runs on the host via uv) | `pyproject.toml`, `start.sh` |
| Local infra dependency | docker compose folder from `DOCKER_PATH` (`../docker/temporal`) | `.env.example:6` |
| Schema migrations | none owned here | `pyproject.toml:7` |
| Observability | stdout/stderr to `.run/app.log` only | `start.sh:140` |

## Components not defined in this repo

| Component | Clue | Evidence | Confidence |
| --- | --- | --- | --- |
| ⚠ Temporal server (frontend, gRPC) — RPC downstream | `DOCKER_PATH` points to `../docker/temporal`, which `start.sh` brings up before the app; no Temporal SDK in `dependencies`, no client, no address env var in code | `.env.example:6`, `start.sh:112`, `pyproject.toml:7` | medium |
| ⚠ Temporal persistence DB — transitive, not a direct connection | The compose stack outside this repo (`../docker/temporal`) runs Temporal on a SQL store; scheduler never connects to it — Temporal owns it | `.env.example:6` | low |
| ⚠ Drift: docs vs code | `README.md` and `AGENTS.md` describe the docker compose dependency as active, while the code has no Temporal client yet: the stack starts, but nothing in the app uses it | `README.md`, `AGENTS.md`, `app/__main__.py:7` | high |
