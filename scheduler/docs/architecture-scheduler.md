# Scheduler — component diagram

> Reverse-engineered from the code at 07c2e02 (working tree) on 2026-11-29; skill worker and LLM endpoint added with spec 006, split into `workers/` with agent-folder discovery and `router` skill in spec 007 on 2026-12-06, and opt-in `bash` executor added in spec 008 on 2026-12-12. Evidence paths are relative to the repo root. ⚠ marks components inferred without code.

## Summary

Scheduler is a local FastAPI service (`uv run scheduler` → uvicorn serving `app.api:app`,
`app/__main__.py`) that manages Temporal Schedules. Its REST controller `app/schedule_api.py`
(spec 004) exposes the high-level `ScheduleManager` (spec 003, pydantic models in
`app/schedule_models.py`) over HTTP, with Swagger UI at `/api`; the manager sits on the schedule
utility `app/temporal_schedule_client.py` (spec 002). Temporal workers live in the dedicated
`workers/` package (spec 007): when `SKILL_WORKER_ENABLED` is set in `.env`, `app/__main__.py`
activates `workers.runner:serve_with_api` alongside uvicorn. By default (**simple mode** — no
`workers.json` or empty `agents`), it polls `SKILL_TASK_QUEUES` (default `skills`) as a single
local block matching spec 006. When `workers.json` (`WORKERS_CONFIG`) configures remote agent
folders, the local worker adds the route-only `router` activity (`skills/router/SKILL.md`) on top
for discovery/routing, while each remote agent folder can run its own standalone activity worker
via `uv run scheduler-worker --dir <folder>` (`workers/__main__.py`), reading that folder's `.env`
(task-queue override, else local fallback), `AGENTS.md`, and `skills/`. Dependencies are read in
C4 order, inside-out: **infra middleware with a direct connection** (database, queue, cache) —
none; then **downstream components over RPC** — the Temporal frontend (gRPC, `TEMPORAL_ADDRESS`,
`.env.example:14`), which `start.sh` starts as a local docker compose stack through `DOCKER_PATH`
(`.env.example:11`), and, when a worker runs, an OpenAI-style LLM endpoint (HTTP,
`SKILL_LLM_BASE_URL`, bearer `SKILL_LLM_API_KEY`). **Upstream**, any HTTP client — typically a
browser on Swagger UI — calls the API on `APP_HOST`:`APP_PORT` (default `127.0.0.1:8000`, no auth).

## Component diagram

```mermaid
flowchart TB
    subgraph UP["Upstream — callers & triggers"]
        operator(["Operator / agent: ./start.sh"])
        http_client(["HTTP client / browser on Swagger UI (/api)"])
        skill_cli(["Agent / human: scheduler-management skill CLI"])
        sdk_client["scheduler_client SDK (stdlib, in this repo)"]
    end
    subgraph SVC["Scheduler (app/)"]
        cli(["uv run scheduler"])
        core["app.__main__:main (uvicorn)"]
        api["app.api: FastAPI app (/api, /redoc, /openapi.json, /health)"]
        controller["app.schedule_api: schedule controller (/schedules, /executions)"]
        manager["app.schedule_manager: ScheduleManager"]
        sched_client["app.temporal_schedule_client: TemporalScheduleClient"]
    end
    subgraph WRK["Temporal Workers (workers/)"]
        worker_runner["workers.runner: local worker (SkillWorkflow + execute_skill + execute_bash + optional router)"]
        worker_cfg["workers.config: workers.json, .env, AGENTS.md, skills/ discovery"]
        router_skill["skills/router/SKILL.md (route-only catalog skill)"]
        agent_cli(["uv run scheduler-worker --dir <agent>"])
        agent_worker["workers.runner: standalone activity worker (execute_skill + execute_bash + named activity)"]
        llm_adapter["workers.llm: LlmAdapter"]
        bash_exec["workers.bash: execute_bash (opt-in SKILL_BASH_ENABLED)"]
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
    core -->|"SKILL_WORKER_ENABLED: delegates to serve_with_api()"| worker_runner
    http_client -->|"HTTP/JSON REST, no auth (APP_HOST:APP_PORT, default 127.0.0.1:8000)"| api
    skill_cli -->|"imports (SCHEDULER_API_SDK_PATH, default the repo root)"| sdk_client
    sdk_client -->|"HTTP/JSON REST (SCHEDULER_API_URL, default http://localhost:8000)"| api
    api -->|"include_router (schedule_api.install)"| controller
    controller -->|"Depends(get_manager): lazy connect, 503 while Temporal is down"| manager
    compose -.->|"starts containers"| temporal
    manager -->|"calls (create / update / toggle / soft delete via re-create / executions)"| sched_client
    sched_client -->|"gRPC: Schedule CRUD, backfill, describe, list_workflows (TEMPORAL_ADDRESS / TEMPORAL_NAMESPACE, no auth locally)"| temporal
    worker_runner -->|"reads WORKERS_CONFIG / workers.json"| worker_cfg
    worker_runner -.->|"when remotes configured: loads router prompt"| router_skill
    worker_runner -->|"gRPC poll local SKILL_TASK_QUEUES (TEMPORAL_ADDRESS / TEMPORAL_NAMESPACE)"| temporal
    worker_runner -->|"LLM completions"| llm_adapter
    worker_runner -.->|"executor == bash (SKILL_BASH_ENABLED)"| bash_exec
    agent_cli -->|"run_agent_worker(--dir)"| agent_worker
    agent_worker -->|"loads folder .env, AGENTS.md, skills/"| worker_cfg
    agent_worker -->|"gRPC poll remote folder task_queue"| temporal
    agent_worker -->|"LLM completions with AGENTS.md + SKILL.md context"| llm_adapter
    agent_worker -.->|"executor == bash (SKILL_BASH_ENABLED)"| bash_exec
    llm_adapter -->|"HTTP POST {SKILL_LLM_BASE_URL}/chat/completions, Bearer SKILL_LLM_API_KEY"| llm
    temporal -->|"persistence & visibility (not a direct scheduler connection)"| temporal_db

    classDef service fill:#dbeafe,stroke:#1d4ed8
    classDef worker fill:#e0f2fe,stroke:#0369a1
    classDef upstream fill:#dcfce7,stroke:#15803d
    classDef downstream fill:#fef9c3,stroke:#a16207
    classDef crosscut fill:#f3e8ff,stroke:#7e22ce
    classDef inferred fill:#fee2e2,stroke:#b91c1c,stroke-dasharray:5 5
    class cli,core,api,controller,manager,sched_client service
    class worker_runner,worker_cfg,router_skill,agent_cli,agent_worker,llm_adapter,bash_exec worker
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
6. Local skill run (only when `SKILL_WORKER_ENABLED` is set): `app/__main__.py` delegates to `workers.runner:serve_with_api`. In **simple mode** (no `workers.json` or empty `agents`), it polls `SKILL_TASK_QUEUES` with `SkillWorkflow` + `execute_skill` identically to spec 006. When remote agent folders are configured in `workers.json`, it layers `RoutableSkillWorkflow` + the route-only `router` activity on top; invoking `("router", {...})` reads the catalog of all local & remote agents/activities and returns `{"task_queue", "agent", "activity", "reason"}` without dispatching.
7. Remote agent activity worker: `uv run scheduler-worker --dir <agent_folder>` (`workers/__main__.py`) loads that folder's `.env` (task-queue override, else local fallback), `AGENTS.md`, and `skills/*/SKILL.md`, and polls its resolved task queue with `execute_skill` + the folder's named/described activity, injecting `AGENTS.md` + matching `SKILL.md` into LLM calls.
8. Operator → `./start.sh stop` → stops the app (SIGTERM, then SIGKILL) → `docker compose stop` on the stack.

## Components and evidence

Ordered as the C4 dependency read: middleware with a direct connection first, then RPC downstreams, then the service and workers, then callers and tooling.

| Component | Layer | Kind | What flows | Auth | Evidence |
| --- | --- | --- | --- | --- | --- |
| Direct middleware (database / queue / cache) | middleware | none found | — (no driver or connection config; Temporal is an RPC peer) | none found | `pyproject.toml:7` |
| Temporal server (frontend) | downstream | RPC peer (gRPC, Temporal Python SDK) | Schedule CRUD, backfill, trigger, describe, list schedules / workflows; local & standalone worker polls | none locally; `tls=` / `api_key=` passthrough on `connect()` for Temporal Cloud | `pyproject.toml:11`, `.env.example:14`, `app/temporal_schedule_client.py:221`, `workers/runner.py:83` |
| LLM endpoint | downstream | RPC peer (HTTP, httpx2) | `POST {SKILL_LLM_BASE_URL}/chat/completions` with optional `system` context (`AGENTS.md` + `SKILL.md` / router catalog) and `user` skill/params JSON; result is `message.content` JSON object | Bearer `SKILL_LLM_API_KEY` (omitted when unset) | `pyproject.toml:9`, `.env.example:31`, `workers/llm.py:81`, `workers/llm.py:130` |
| HTTP client / Swagger UI | upstream | browser or any HTTP client | REST JSON on `/schedules`, `/executions`; docs at `/api`, `/redoc`, `/openapi.json`; `/health` | none (binds `127.0.0.1` by default; `APP_HOST=0.0.0.0` exposes it) | `app/api.py:37`, `app/api.py:52`, `.env.example:5`, `.env.example:6` |
| scheduler-management skill CLI | upstream | agent skill + generic runner in this repo | `scheduler_api.py <SDK method> [args]` → JSON, `--dry-run`; every call through the SDK | none (API has no auth) | `skills/scheduler-management/SKILL.md`, `skills/scheduler-management/scripts/scheduler_api.py` |
| scheduler_client SDK | upstream | client library in this repo (spec 005, stdlib only) | one method per REST route; typed results and errors; pluggable transport | none (API has no auth) | `scheduler_client/client.py`, `scheduler_client/transport.py`, `pyproject.toml:29`, `tests/test_scheduler_client.py` |
| FastAPI app | service | HTTP service (uvicorn) | mounts the schedule controller; `/` redirects to `/api` | none | `pyproject.toml:8`, `pyproject.toml:12`, `app/__main__.py:61`, `app/api.py:43`, `app/api.py:47` |
| Schedule controller | service | REST controller (spec 004) | 13 routes over `ScheduleManager`; error mapping 404 / 409 / 400 / 422 / 503 / 502; lazy Temporal connect | none | `app/schedule_api.py:94`, `app/schedule_api.py:212`, `app/schedule_api.py:342`, `app/schedule_api.py:363` |
| ScheduleManager | service | library (spec 003) | high-level READ / CREATE / MODIFY / TOGGLE / SOFT DELETE (`DELETED-<id>`) / executions; name + recurrence stored in the action memo key `schedule_manager` | inherits the client's | `app/schedule_manager.py`, `app/schedule_models.py` |
| Scheduler entry point | service | CLI → HTTP server, optional worker gate | `scheduler = "app.__main__:main"`; prints docs URLs, runs uvicorn on `APP_HOST`:`APP_PORT`; delegates to `workers.runner:serve_with_api` iff `SKILL_WORKER_ENABLED` is truthy | none | `pyproject.toml:21`, `app/__main__.py:50`, `app/__main__.py:55`, `app/__main__.py:61` |
| Temporal workers (`workers/`) | worker | Temporal worker package (specs 006–008) | `SkillWorkflow` / `RoutableSkillWorkflow`, `execute_skill`, `execute_bash`, named agent activities, and route-only `router` activity; simple mode by default, router layered on top when `workers.json` lists remotes | inherits the Temporal client (none locally) | `pyproject.toml:22`, `pyproject.toml:29`, `workers/workflows.py:88`, `workers/workflows.py:108`, `workers/workflows.py:117`, `workers/activities.py:166`, `workers/activities.py:201`, `workers/runner.py:41`, `workers/runner.py:109` |
| Bash executor (`workers/bash.py`) | worker | opt-in local subprocess activity (spec 008) | runs `command` or `.sh` `script` with `args`/`cwd`/`timeout` (≤ 3300s, process-group kill on timeout) when `executor == "bash"` and `SKILL_BASH_ENABLED` is truthy; returns exit code + 2000-char tails | OS user (no sandbox; opt-in via `SKILL_BASH_ENABLED`) | `.env.example:38`, `workers/bash.py:35`, `workers/bash.py:158`, `workers/workflows.py:88`, `workers/runner.py:55` |
| Agent folder config & discovery | worker | local JSON + filesystem discovery (spec 007) | reads `WORKERS_CONFIG` (`workers.json`), per-folder `.env` (task-queue override else local fallback), `AGENTS.md`, `skills/*/SKILL.md` frontmatter into an `ActivityDescriptor` catalog | none (local filesystem) | `.env.example:27`, `workers.example.json`, `workers/config.py:56`, `workers/config.py:242`, `workers/config.py:274`, `workers/config.py:330` |
| Router skill (`skills/router/`) | worker | agent skill definition (spec 007 FR-6) | instructs the LLM how to pick `{task_queue, agent, activity, reason}` from the catalog without dispatching | none | `skills/router/SKILL.md`, `workers/activities.py:69` |
| Standalone worker CLI | worker | CLI → agent-folder activity worker (spec 007 FR-7) | `scheduler-worker = "workers.__main__:main"` (`--dir`, `--mode activity\|full`, `--config`, `--list-activities`) | inherits Temporal & LLM config from folder `.env` / env | `pyproject.toml:22`, `workers/__main__.py:18`, `workers/__main__.py:49`, `workers/runner.py:158` |
| Operator / agent | upstream | human or coding agent | `start` / `stop` / `restart` / `status` / `logs` commands; `uv run scheduler-worker` | none (local shell) | `start.sh`, `README.md`, `AGENTS.md` |
| `start.sh` | cross-cutting | local process manager | app pid .run/app.pid, log .run/app.log (runtime files); start command read from `[project.scripts]` | none | `start.sh:58`, `start.sh:78`, `start.sh:140` |
| docker compose stack | cross-cutting | local infra (dev) | `docker compose up -d` / `stop` / `ps` in the folder `DOCKER_PATH` points to (`../docker/temporal`) | none | `.env.example:11`, `start.sh:112`, `start.sh:118`, `start.sh:175` |
| uv | cross-cutting | build & run tool | `uv sync`, `uv run` | none | `start.sh:78`, `pyproject.toml:25` |

## Runtime specs

| Spec | Value | Evidence |
| --- | --- | --- |
| Python | `>=3.13` | `pyproject.toml:6` |
| Build backend | `hatchling` (packages: `app`, `scheduler_client`, `workers`) | `pyproject.toml:25`, `pyproject.toml:29` |
| Web framework / server | `fastapi>=0.115.0` (locked 0.165.0), `uvicorn[standard]>=0.30` (locked 0.55.0) | `pyproject.toml:8`, `pyproject.toml:12`, `uv.lock` |
| Runtime dependencies | `temporalio>=1.37.0` (locked 1.37.0), `pydantic>=2.14.4` (locked 2.14.4), `httpx2>=0.1` (locked 2.16.2; LLM adapter and FastAPI `TestClient`) | `pyproject.toml:9`, `pyproject.toml:10`, `pyproject.toml:11`, `uv.lock` |
| Dev / test dependencies | `pytest>=8.0.0` | `pyproject.toml:17` |
| HTTP bind | `APP_HOST=127.0.0.1`, `APP_PORT=8000`; Swagger UI at `/api` | `.env.example:5`, `.env.example:6`, `app/api.py:37` |
| Package manager / runner | uv (`uv sync`, `uv run`) | `start.sh:78`, `README.md` |
| Container image | none (no Dockerfile; runs on the host via uv) | `pyproject.toml`, `start.sh` |
| Local infra dependency | docker compose folder from `DOCKER_PATH` (`../docker/temporal`) | `.env.example:11` |
| Schema migrations | none owned here | `pyproject.toml` |
| Observability | stdout/stderr (uvicorn access log) to `.run/app.log`; skill executions log one JSON object per event (no API key, no payloads) | `start.sh:140`, `app/__main__.py:54`, `workers/workflows.py:38`, `workers/activities.py:48` |

## Components not defined in this repo

| Component | Clue | Evidence | Confidence |
| --- | --- | --- | --- |
| ⚠ Temporal persistence DB — transitive, not a direct connection | The compose stack outside this repo (`../docker/temporal`) runs Temporal on a SQL store; scheduler never connects to it — Temporal owns it | `.env.example:11` | low |
| ⚠ Remote agent folders & their standalone worker processes | `workers.json` (`WORKERS_CONFIG`) points to external agent directories (`path`, optional `.env`, `AGENTS.md`, `skills/`); the local process reads them only for routing discovery while each remote folder runs its own `scheduler-worker --dir <folder>` process | `workers.example.json`, `workers/config.py:330`, `workers/runner.py:158` | high |
| ⚠ Workers for unpolled task queues | With `SKILL_WORKER_ENABLED` unset, nothing in this repo polls. With it set, the local process polls only `SKILL_TASK_QUEUES`; schedules on other queues stay pending until a matching standalone worker polls them | `workers/config.py:28`, `workers/config.py:47`, `app/schedule_models.py` | high |
