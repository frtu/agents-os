# Scheduler — component diagram

> Reverse-engineered from the code at 07c2e02 (working tree) on 2026-11-29; skill worker and LLM endpoint added with spec 006 on 2026-12-06. Evidence paths are relative to the repo root. ⚠ marks components inferred without code.

## Summary

Scheduler is a local FastAPI service (`uv run scheduler` → uvicorn serving `app.api:app`,
`app/__main__.py`) that manages Temporal Schedules. Its REST controller `app/schedule_api.py`
(spec 004) exposes the high-level `ScheduleManager` (spec 003, pydantic models in
`app/schedule_models.py`) over HTTP, with Swagger UI at `/api`; the manager sits on the schedule
utility `app/temporal_schedule_client.py` (spec 002). Dependencies are read in C4 order,
inside-out: **infra middleware with a direct connection** (database, queue, cache) — none; then
**downstream components over RPC** — the Temporal frontend (gRPC, `TEMPORAL_ADDRESS`,
`.env.example:14`), which `start.sh` starts as a local docker compose stack through `DOCKER_PATH`
(`.env.example:11`), and, when `SKILL_WORKER_ENABLED` is set, an OpenAI-style LLM endpoint
(HTTP, `SKILL_LLM_BASE_URL`, bearer `SKILL_LLM_API_KEY`). **Upstream**, any HTTP client — typically a browser on Swagger UI — calls the
API on `APP_HOST`:`APP_PORT` (default `127.0.0.1:8000`, no auth). It runs locally with `uv` via
`./start.sh`, which launches the `[project.scripts]` entry from `pyproject.toml`. The same process
polls `SKILL_TASK_QUEUES` (default `skills`) only when the skill worker is enabled.

## Component diagram

```mermaid
flowchart TB
    subgraph UP["Upstream — callers & triggers"]
        operator(["Operator / agent: ./start.sh"])
        http_client(["HTTP client / browser on Swagger UI (/api)"])
        skill_cli(["Agent / human: scheduler-api skill CLI"])
        sdk_client["scheduler_client SDK (stdlib, in this repo)"]
    end
    subgraph SVC["Scheduler"]
        cli(["uv run scheduler"])
        core["app.__main__:main (uvicorn)"]
        api["app.api: FastAPI app (/api, /redoc, /openapi.json, /health)"]
        controller["app.schedule_api: schedule controller (/schedules, /executions)"]
        manager["app.schedule_manager: ScheduleManager"]
        sched_client["app.temporal_schedule_client: TemporalScheduleClient"]
        skill_worker["app.skill_workflow: SkillWorkflow + execute_skill"]
    end
    subgraph DOWN["Downstream — RPC peers & middleware"]
        temporal["Temporal server (frontend, gRPC)"]
        llm["LLM endpoint (OpenAI chat completions)"]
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
    core -->|"uvicorn on APP_HOST:APP_PORT"| api
    core -->|"SKILL_WORKER_ENABLED: one Worker per SKILL_TASK_QUEUES"| skill_worker
    http_client -->|"HTTP/JSON REST, no auth (APP_HOST:APP_PORT, default 127.0.0.1:8000)"| api
    skill_cli -->|"imports (SCHEDULER_API_SDK_PATH, default the repo root)"| sdk_client
    sdk_client -->|"HTTP/JSON REST (SCHEDULER_API_URL, default http://localhost:8000)"| api
    api -->|"include_router (schedule_api.install)"| controller
    controller -->|"Depends(get_manager): lazy connect, 503 while Temporal is down"| manager
    compose -.->|"starts containers"| temporal
    manager -->|"calls (create / update / toggle / soft delete via re-create / executions)"| sched_client
    sched_client -->|"gRPC: Schedule CRUD, backfill, describe, list_workflows (TEMPORAL_ADDRESS / TEMPORAL_NAMESPACE, no auth locally)"| temporal
    skill_worker -->|"gRPC poll workflows and activities (TEMPORAL_ADDRESS / TEMPORAL_NAMESPACE)"| temporal
    skill_worker -->|"HTTP POST {SKILL_LLM_BASE_URL}/chat/completions, Bearer SKILL_LLM_API_KEY"| llm
    temporal -->|"persistence & visibility (not a direct scheduler connection)"| temporal_db

    classDef service fill:#dbeafe,stroke:#1d4ed8
    classDef upstream fill:#dcfce7,stroke:#15803d
    classDef downstream fill:#fef9c3,stroke:#a16207
    classDef crosscut fill:#f3e8ff,stroke:#7e22ce
    classDef inferred fill:#fee2e2,stroke:#b91c1c,stroke-dasharray:5 5
    class cli,core,api,controller,manager,sched_client,skill_worker service
    class operator,http_client,skill_cli,sdk_client upstream
    class start_sh,compose,uv crosscut
    class temporal,llm downstream
    class temporal_db inferred
```

## Flows in a nutshell

1. Operator → `./start.sh start` → `docker compose up -d` in `DOCKER_PATH` → uv sync → `uv run scheduler` in the background (pid and log in `.run/`) → uvicorn serves `app.api:app`; the banner lists the Swagger URL.
2. Browser → `http://localhost:8000/api` (Swagger UI) → e.g. `POST /schedules` → controller → `ScheduleManager.create` → `TemporalScheduleClient` → Temporal frontend over gRPC → schedule created → 201 with the schedule view.
3. Soft delete: `DELETE /schedules/{id}` → manager re-creates the schedule paused as `DELETED-<id>` and deletes the original (two gRPC calls; rolled back if the delete fails).
4. Executions: `GET /schedules/{id}/executions` → `describe` + `list_workflows` on `TemporalScheduledById` → recent runs, upcoming runs, `next_run`.
5. Temporal down: the first schedule call fails to connect → 503 `temporal_unavailable`; `/health` stays 200; the next call retries the connection.
6. Skill run (only when `SKILL_WORKER_ENABLED` is set): a schedule or any starter starts any workflow type with args `(executor, params)` on a polled queue → `SkillWorkflow` → activity `execute_skill` → `POST {SKILL_LLM_BASE_URL}/chat/completions` → the workflow result is the assistant JSON object. With the flag unset, nothing polls and those runs stay pending.
7. Operator → `./start.sh stop` → stops the app (SIGTERM, then SIGKILL) → `docker compose stop` on the stack.

## Components and evidence

Ordered as the C4 dependency read: middleware with a direct connection first, then RPC downstreams, then the service, its callers and its tooling.

| Component | Layer | Kind | What flows | Auth | Evidence |
| --- | --- | --- | --- | --- | --- |
| Direct middleware (database / queue / cache) | middleware | none found | — (no driver or connection config; Temporal is an RPC peer) | none found | `pyproject.toml:7` |
| Temporal server (frontend) | downstream | RPC peer (gRPC, Temporal Python SDK) | Schedule CRUD, backfill, trigger, describe, list schedules / workflows; skill-worker polls | none locally; `tls=` / `api_key=` passthrough on `connect()` for Temporal Cloud | `pyproject.toml:11`, `.env.example:14`, `app/temporal_schedule_client.py:221`, `app/__main__.py:108` |
| LLM endpoint | downstream | RPC peer (HTTP, httpx2) | `POST {SKILL_LLM_BASE_URL}/chat/completions` with a skill/params user message; result is `message.content` as a JSON object | Bearer `SKILL_LLM_API_KEY` (omitted when unset) | `pyproject.toml:9`, `.env.example:27`, `app/llm.py:113`, `app/llm.py:125` |
| HTTP client / Swagger UI | upstream | browser or any HTTP client | REST JSON on `/schedules`, `/executions`; docs at `/api`, `/redoc`, `/openapi.json`; `/health` | none (binds `127.0.0.1` by default; `APP_HOST=0.0.0.0` exposes it) | `app/api.py:37`, `app/api.py:52`, `.env.example:5`, `.env.example:6` |
| scheduler-api skill CLI | upstream | agent skill + generic runner in this repo | `scheduler_api.py <SDK method> [args]` → JSON, `--dry-run`; every call through the SDK | none (API has no auth) | `skill/scheduler-api/SKILL.md`, `skill/scheduler-api/scripts/scheduler_api.py` |
| scheduler_client SDK | upstream | client library in this repo (spec 005, stdlib only) | one method per REST route; typed results and errors; pluggable transport | none (API has no auth) | `scheduler_client/client.py`, `scheduler_client/transport.py`, `pyproject.toml:28`, `tests/test_scheduler_client.py` |
| FastAPI app | service | HTTP service (uvicorn) | mounts the schedule controller; `/` redirects to `/api` | none | `pyproject.toml:8`, `pyproject.toml:12`, `app/__main__.py:79`, `app/api.py:43`, `app/api.py:47` |
| Schedule controller | service | REST controller (spec 004) | 13 routes over `ScheduleManager`; error mapping 404 / 409 / 400 / 422 / 503 / 502; lazy Temporal connect | none | `app/schedule_api.py:94`, `app/schedule_api.py:212`, `app/schedule_api.py:342`, `app/schedule_api.py:363` |
| ScheduleManager | service | library (spec 003) | high-level READ / CREATE / MODIFY / TOGGLE / SOFT DELETE (`DELETED-<id>`) / executions; name + recurrence stored in the action memo key `schedule_manager` | inherits the client's | `app/schedule_manager.py`, `app/schedule_models.py` |
| Skill worker | service | Temporal worker (spec 006), opt-in | dynamic `SkillWorkflow` for every workflow type on `SKILL_TASK_QUEUES` (default `skills`); activity `execute_skill` | inherits the Temporal client (none locally) | `app/skill_workflow.py:80`, `app/skill_workflow.py:55`, `app/__main__.py:38`, `app/__main__.py:44` |
| Scheduler entry point | service | CLI → HTTP server, optional worker | `scheduler = "app.__main__:main"`; prints the docs URLs, runs uvicorn on `APP_HOST`:`APP_PORT` (default `127.0.0.1`:`8000`); with `SKILL_WORKER_ENABLED` also polls | none | `pyproject.toml:21`, `app/__main__.py:28`, `app/__main__.py:77`, `app/__main__.py:79` |
| Operator / agent | upstream | human or coding agent | `start` / `stop` / `restart` / `status` / `logs` commands | none (local shell) | `start.sh`, `README.md`, `AGENTS.md` |
| `start.sh` | cross-cutting | local process manager | app pid .run/app.pid, log .run/app.log (runtime files); start command read from `[project.scripts]` | none | `start.sh:58`, `start.sh:78`, `start.sh:140` |
| docker compose stack | cross-cutting | local infra (dev) | `docker compose up -d` / `stop` / `ps` in the folder `DOCKER_PATH` points to (`../docker/temporal`) | none | `.env.example:11`, `start.sh:112`, `start.sh:118`, `start.sh:175` |
| uv | cross-cutting | build & run tool | `uv sync`, `uv run` | none | `start.sh:78`, `pyproject.toml:24` |

## Runtime specs

| Spec | Value | Evidence |
| --- | --- | --- |
| Python | `>=3.13` | `pyproject.toml:6` |
| Build backend | `hatchling` | `pyproject.toml:24`, `pyproject.toml:25` |
| Web framework / server | `fastapi>=0.115.0` (locked 0.165.0), `uvicorn[standard]>=0.30` (locked 0.55.0) | `pyproject.toml:8`, `pyproject.toml:12`, `uv.lock` |
| Runtime dependencies | `temporalio>=1.37.0` (locked 1.37.0), `pydantic>=2.14.4` (locked 2.14.4), `httpx2>=0.1` (locked 2.16.2; LLM adapter and FastAPI `TestClient`) | `pyproject.toml:9`, `pyproject.toml:10`, `pyproject.toml:11`, `uv.lock` |
| Dev / test dependencies | `pytest>=8.0.0` | `pyproject.toml:17` |
| HTTP bind | `APP_HOST=127.0.0.1`, `APP_PORT=8000`; Swagger UI at `/api` | `.env.example:5`, `.env.example:6`, `app/api.py:37` |
| Package manager / runner | uv (`uv sync`, `uv run`) | `start.sh:78`, `README.md` |
| Container image | none (no Dockerfile; runs on the host via uv) | `pyproject.toml`, `start.sh` |
| Local infra dependency | docker compose folder from `DOCKER_PATH` (`../docker/temporal`) | `.env.example:11` |
| Schema migrations | none owned here | `pyproject.toml` |
| Observability | stdout/stderr (uvicorn access log) to `.run/app.log`; skill executions log one JSON object per event (no API key, no payloads) | `start.sh:140`, `app/__main__.py:75`, `app/skill_workflow.py:33` |

## Components not defined in this repo

| Component | Clue | Evidence | Confidence |
| --- | --- | --- | --- |
| ⚠ Temporal persistence DB — transitive, not a direct connection | The compose stack outside this repo (`../docker/temporal`) runs Temporal on a SQL store; scheduler never connects to it — Temporal owns it | `.env.example:11` | low |
| ⚠ Workers for task queues this process does not poll | With `SKILL_WORKER_ENABLED` set, this repo polls only `SKILL_TASK_QUEUES` (default `skills`). Schedules on any other queue still stay pending until some other worker picks them up. With the flag unset, nothing in this repo polls | `app/__main__.py:38`, `app/__main__.py:44`, `app/schedule_models.py` | high |
