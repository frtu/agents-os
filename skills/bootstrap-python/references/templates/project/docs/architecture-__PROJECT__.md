# {{TITLE}} — component diagram

> Bootstrapped on {{DATE}}; kept current by agents (see `AGENTS.md` → *Architecture doc*). Evidence paths are relative to the repo root. ⚠ marks components inferred without code.

<!--
How to maintain this file (agents and humans):
- Read dependencies in C4 order, inside-out:
  1. Infra middleware with a DIRECT connection: database, cache, message queue, object storage,
     search, workflow engine. One row each, with the driver/SDK and the config key that wires it.
  2. Downstream components reached over RPC: peer services and cloud APIs (HTTP, gRPC, SDK).
  3. Upstream callers and triggers; then cross-cutting (auth, observability, CI/CD, local stack).
- Same change, same commit: adding a dependency, client, env var or DOCKER_PATH stack updates
  the diagram, a table row and its evidence (repo-relative paths in backticks, `path:line` for
  values). No row without evidence; a guess is ⚠ and goes in the last section.
- Names (tables, topics, queues, env vars, images) are copied exactly, in backticks.
- Never write secret values: key names and mechanisms only.
- Full refresh from the code: run the /architecture-reverse-engineering skill on this repo; it
  keeps these headings and gates the result.
-->

## Summary

{{DESCRIPTION}}

TODO: 3–5 sentences — what the service does, who calls it (or what triggers it), what it
depends on (direct middleware first, then RPC downstreams), and how it runs (`./start.sh`).

## Component diagram

```mermaid
flowchart TB
    subgraph UP["Upstream — callers & triggers"]
        operator(["Operator / agent: ./start.sh"])
{{#API}}
        http_client(["HTTP clients: browser (Swagger UI), scripts"])
{{/API}}
    end
    subgraph SVC["{{TITLE}}"]
        cli(["uv run {{PROJECT_NAME}}"])
{{#API}}
        api["{{PACKAGE}}.api:app (FastAPI, uvicorn :{{PORT}})"]
{{/API}}
    end
    subgraph DOWN["Downstream — direct middleware, then RPC peers"]
        none_yet["None yet — add stores, queues, peers here"]
    end

    operator -->|"start / stop / status"| cli
{{^API}}
    cli -.->|"add one labelled edge per dependency"| none_yet
{{/API}}
{{#API}}
    cli -->|"uvicorn.run"| api
    http_client -->|"HTTP: /api (Swagger), /openapi.json, /health"| api
    api -.->|"add one labelled edge per dependency"| none_yet
{{/API}}

    classDef service fill:#dbeafe,stroke:#1d4ed8
    classDef upstream fill:#dcfce7,stroke:#15803d
    classDef downstream fill:#fef9c3,stroke:#a16207
    classDef crosscut fill:#f3e8ff,stroke:#7e22ce
    classDef inferred fill:#fee2e2,stroke:#b91c1c,stroke-dasharray:5 5
{{^API}}
    class cli service
    class operator upstream
{{/API}}
{{#API}}
    class cli,api service
    class operator,http_client upstream
{{/API}}
    class none_yet downstream
```

## Flows in a nutshell

1. Operator → `./start.sh start` → (docker compose stack, if `DOCKER_PATH` is set) → `uv run {{PROJECT_NAME}}`.
{{#API}}
2. HTTP client → `GET /api` (Swagger UI), `/openapi.json`, `/health` → `{{PACKAGE}}.api:app` → JSON response.
{{/API}}

## Components and evidence

Order: direct middleware → RPC downstreams → the service → upstream → cross-cutting.

| Component | Layer | Kind | What flows | Auth | Evidence |
| --- | --- | --- | --- | --- | --- |
| Direct middleware (database / queue / cache / …) | middleware | none yet | — | — | `pyproject.toml` |
| RPC downstream peers | downstream | none yet | — | — | `pyproject.toml` |
| {{TITLE}} CLI | service | CLI entry point | `[project.scripts]` entry | none | `pyproject.toml`, `{{PACKAGE}}/__main__.py` |
{{#API}}
| {{TITLE}} HTTP API | service | FastAPI app served by uvicorn on `APP_HOST`:`APP_PORT` | REST JSON; Swagger UI `/api`, ReDoc `/redoc`, OpenAPI `/openapi.json`, `/health` | none yet | `{{PACKAGE}}/api.py`, `{{PACKAGE}}/__main__.py`, `.env.example` |
{{/API}}
| Operator / agent | upstream | human or coding agent | `./start.sh` commands | none (local shell) | `start.sh` |
{{#API}}
| HTTP clients | upstream | browser (Swagger UI), scripts, peer services | HTTP requests to the routes in `{{PACKAGE}}/api.py` | none yet | `{{PACKAGE}}/api.py` |
{{/API}}
| Local docker compose stack | cross-cutting | local infra (dev) | `docker compose up -d` / `stop` in `DOCKER_PATH` (empty = none) | none | `.env.example`, `start.sh` |

## Runtime specs

| Spec | Value | Evidence |
| --- | --- | --- |
| Python | `>={{PYTHON_VERSION}}` | `pyproject.toml` |
| Build backend | `hatchling` | `pyproject.toml` |
{{^API}}
| Runtime dependencies | none yet | `pyproject.toml` |
{{/API}}
{{#API}}
| Web framework / server | `fastapi>=0.115.0`, `uvicorn[standard]>=0.30` | `pyproject.toml` |
| Listen address | `APP_HOST` (default `127.0.0.1`), `APP_PORT` (default `{{PORT}}`) | `.env.example`, `{{PACKAGE}}/__main__.py` |
{{/API}}
| Package manager / runner | uv (`uv sync`, `uv run`) | `start.sh` |
| Schema migrations | none owned here | `pyproject.toml` |

## Components not defined in this repo

| Component | Clue | Evidence | Confidence |
| --- | --- | --- | --- |
| None found | — | — | — |
