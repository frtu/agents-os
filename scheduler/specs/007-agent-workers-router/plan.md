# Implementation Plan: Modular Agent Workers & Router

**Feature ID:** `007-agent-workers-router` · **Spec:** [`spec.md`](spec.md)
**Status:** Approved
**Created:** 2026-12-06 · **Last Updated:** 2026-12-06

> Describes **how**. Reference requirements (FR-1, AC-2) instead of restating them.

## Constitution Check

- [x] P1 Spec-first — `spec.md` defines FR-1..FR-7 and AC-1..AC-7 before any code is written;
      every behavioural test will reference its FR/AC id.

## Technical Context

- **Language / runtime:** Python 3.13 (`uv`, `hatchling`)
- **Key libraries:** `temporalio>=1.37.0`, `httpx2>=0.1` (no new runtime dependencies; `.env` and
  `SKILL.md` frontmatter parsed with stdlib)
- **Dependencies on other features:**
  - `002-temporal-schedule-client` (`TemporalSettings.from_env()` for Temporal address/namespace)
  - `006-dynamic-llm-workflow` (superseded in layout by the `workers/` split; simple mode keeps
    100% of spec 006 runtime semantics)

## Architecture Overview

```mermaid
flowchart TB
    subgraph localProc [Local Scheduler Process]
        appMain["app.__main__:main (uvicorn)"]
        gate{"SKILL_WORKER_ENABLED?"}
        runner["workers.runner:serve_with_api"]
        localWorker["Temporal Worker on local SKILL_TASK_QUEUES"]
        wf["SkillWorkflow (dynamic)"]
        execAct["execute_skill (local block)"]
        routerAct["router activity (only if remotes configured)"]
    end

    subgraph discovery [Local Config & Router Skill]
        cfg["workers.json (WORKERS_CONFIG)"]
        rSkill["skills/router/SKILL.md"]
    end

    subgraph remoteProc [Standalone Remote Agent Process]
        cli["workers.__main__ --dir path/to/agent"]
        remWorker["Temporal Activity Worker on remote task_queue"]
        remActs["execute_skill + named agent activity"]
        remFiles["remote .env, AGENTS.md, skills/*/SKILL.md"]
    end

    temporal["Temporal Server (gRPC)"]
    llm["LLM Endpoint (SKILL_LLM_BASE_URL)"]

    appMain --> gate
    gate -->|"true"| runner
    runner --> localWorker
    localWorker --> wf
    localWorker --> execAct
    localWorker -.->|"when remotes non-empty"| routerAct
    cfg -.->|"catalog discovery"| routerAct
    rSkill -.-> routerAct
    localWorker -->|"poll local queue"| temporal
    execAct --> llm
    routerAct -->|"returns RoutingDecision JSON"| llm

    cli --> remWorker
    remFiles --> remWorker
    remWorker --> remActs
    remWorker -->|"poll remote queue (override or local fallback)"| temporal
    remActs -->|"system: AGENTS.md + SKILL.md"| llm
```

### Key Design Decisions

1. **Clean package split (`app/` → `workers/`):**
   - Move `app/llm.py` → `workers/llm.py` and `app/skill_workflow.py` → `workers/workflows.py` +
     `workers/activities.py`. Delete `app/llm.py` and `app/skill_workflow.py`.
   - `app/__main__.py` imports `workers.runner` lazily (or delegates `worker_enabled` /
     `task_queues` / `serve_with_api`), keeping `app/` free of Temporal worker internals (FR-1).
   - `pyproject.toml` adds `"workers"` to `[tool.hatch.build.targets.wheel] packages` and adds
     `scheduler-worker = "workers.__main__:main"` **second** under `[project.scripts]` so
     `scheduler = "app.__main__:main"` stays first for `./start.sh`.

2. **Simple mode vs Remote-configured mode (FR-2, FR-6):**
   - `workers.config.load_workers_config()` reads `WORKERS_CONFIG` (default `workers.json` in the
     local working/project directory).
   - If the file is missing or `"agents"` is empty, `WorkersConfig.is_simple_mode` is `True`:
     - Only the single `local` `AgentFolder` exists.
     - Local Temporal worker registers `workflows=[SkillWorkflow]` and
       `activities=[local_execute_skill]` — no `router` activity, no extra activities, no
       injected system prompt unless the local block explicitly opts in.
   - If `"agents"` has one or more remote folders, `WorkersConfig.is_simple_mode` is `False`:
     - Local Temporal worker keeps `SkillWorkflow` + `local_execute_skill` and **adds** the
       `router` activity (`name="router"`) on top.
     - Local process does **not** poll remote task queues; remote folders run standalone workers.

3. **Folder loading & `.env` task-queue precedence (FR-3, FR-4):**
   - `parse_dotenv(path)` reads `KEY=VALUE` lines (supporting `#` comments, optional `export `,
     single/double quotes; never logging values).
   - Task queue for a remote folder resolves in order:
     1. Remote `.env` `SKILL_TASK_QUEUES` (first/all CSV entries) or `SKILL_TASK_QUEUE`
     2. Optional `"task_queue"` field in `workers.json`
     3. Local `SKILL_TASK_QUEUES` (default `skills`)
   - Skills are discovered from `<folder>/skills/*/SKILL.md` (and `<folder>/skill/*/SKILL.md` so
     this repository's own `skill/` layout works too). YAML frontmatter `name` and `description`
     are parsed with stdlib string handling (supporting single-line and folded/block `>` / `|`
     scalars).
   - Every agent block and activity exposes an `ActivityDescriptor(name, description, task_queue,
     agent, skills)`.

4. **LLM context injection (FR-5):**
   - `LlmAdapter.complete(skill, params, *, system_prompt: str | None = None)` prepends
     `{"role": "system", "content": system_prompt}` only when `system_prompt` is truthy.
   - For a folder-scoped `SkillActivityExecutor`:
     - In simple mode with no folder context requested, `system_prompt` is `None` (exact spec-006
       single user message).
     - When `AGENTS.md` and/or a matching `SKILL.md` exist in the active agent folder, they are
       combined into `system_prompt` so the LLM references them directly.

5. **`router` skill & route-only activity (FR-6):**
   - `skills/router/SKILL.md` instructs the LLM to pick the matching target from the provided JSON
     catalog and respond with `{"task_queue": "...", "agent": "...", "activity": "...", "reason": "..."}`.
   - `make_router_activity(config, router_skill_path)` registers `@activity.defn(name="router")`
     with `description` metadata. When invoked (either via `SkillWorkflow` with `executor="router"`
     or directly as an activity), it loads `skills/router/SKILL.md` + `config.catalog()`, invokes
     the LLM, verifies `task_queue` is a non-empty string (else raises `TechnicalException`), and
     returns the JSON object without dispatching.

6. **Standalone agent-folder CLI (FR-7):**
   - `python -m workers` / `uv run scheduler-worker`:
     - `--dir <path>` (default `.`): target agent folder.
     - `--mode activity|full` (default `activity`): `activity` runs an activity-only worker
       registering `execute_skill` + the folder's named activity (`name` & `description`); `full`
       also registers `SkillWorkflow` (and `router` if remotes are configured).
     - `--config <path>`: optional path to `workers.json`.
     - `--list-activities`: prints the discovered catalog JSON and exits (helpful for debugging
       and operator inspection).

## Components

| Component | File | Role |
| --- | --- | --- |
| Package exports | `workers/__init__.py` | Public worker symbols |
| LLM adapter | `workers/llm.py` | OpenAI chat-completions client with optional `system_prompt` (FR-1, FR-5) |
| Config & discovery | `workers/config.py` | `workers.json`, `.env` parser, `AGENTS.md` + `SKILL.md` loader, catalog (FR-2, FR-3, FR-4) |
| Activities & router | `workers/activities.py` | `@described_activity`, `SkillActivityExecutor`, `execute_skill`, named agent activity, `router` activity (FR-4, FR-5, FR-6) |
| Dynamic workflow | `workers/workflows.py` | `SkillWorkflow` routing `"router"` → `"router"` activity and all others → `"execute_skill"` (FR-1, FR-6) |
| Worker runner | `workers/runner.py` | `worker_enabled`, `task_queues`, `serve_with_api`, `run_agent_worker` (FR-1, FR-2, FR-7) |
| Standalone CLI | `workers/__main__.py` | CLI for running activity/full worker in any agent folder (FR-7) |
| Router skill | `skills/router/SKILL.md` | Agent skill defining routing rules & JSON response schema (FR-6) |
| App entry point | `app/__main__.py` | Delegates to `workers.runner` iff `SKILL_WORKER_ENABLED` is truthy (FR-1) |
| Config template | `workers.example.json` | Example remote-folder JSON config (not active by default) |

## Data & Interfaces

### Local JSON configuration (`workers.json`, optional)

```json
{
  "local": {
    "name": "scheduler",
    "description": "Default local skill worker"
  },
  "agents": [
    {
      "name": "finance-agent",
      "description": "Quarterly reports, forecasts, and budget workflows",
      "path": "../finance-agent"
    }
  ]
}
```

- `"local"` is optional (defaults to folder name + fallback description, local `SKILL_TASK_QUEUES`).
- `"agents"` is optional (default `[]` → simple mode). Each item requires `"path"`; `"name"`,
  `"description"`, and `"task_queue"` are optional (falling back to folder name, `AGENTS.md`
  summary, and remote `.env` → local `SKILL_TASK_QUEUES`).

### Routing decision JSON (returned by `router`)

```json
{
  "task_queue": "finance",
  "agent": "finance-agent",
  "activity": "quarterly-report",
  "reason": "Request asks for Q4 budget variance report"
}
```

### Environment variables

- `SKILL_WORKER_ENABLED` — activates worker alongside API in `app/__main__.py` (FR-1).
- `SKILL_TASK_QUEUES` (CSV, default `skills`) / `SKILL_TASK_QUEUE` (single alias in agent `.env`).
- `WORKERS_CONFIG` — path to local JSON config (default `workers.json` if present, else simple mode).
- `SKILL_LLM_BASE_URL`, `SKILL_LLM_API_KEY`, `SKILL_LLM_MODEL`, `SKILL_LLM_TIMEOUT`.
- `TEMPORAL_ADDRESS`, `TEMPORAL_NAMESPACE`.

## Alternatives Considered

- **In-process polling of remote queues from the local scheduler:** Rejected — user chose
  standalone worker processes per remote folder so each remote agent stays isolated in its own
  runtime/folder while the local JSON provides discovery metadata.
- **Two-step route-and-dispatch inside `SkillWorkflow`:** Rejected — user chose route-only
  behaviour for `router` so routing decisions stay explicit and composable by callers/workflows.
- **Adding `python-dotenv` / `PyYAML` dependencies:** Rejected — `.env` and `SKILL.md` frontmatter
  subsets are small and cleanly handled with stdlib, keeping dependencies minimal.

## Risks & Mitigations

- **Temporal workflow determinism:** `SkillWorkflow` never touches the filesystem or `workers.json`;
  all config reading and catalog construction happen inside activities / worker startup.
- **Breaking spec-006 simple mode:** When no remote folders are configured, `is_simple_mode`
  ensures the local worker registers only `execute_skill` (no `router`) and sends no extra system
  message when no context applies, verified by keeping all existing spec-006 tests green.
- **Breaking `./start.sh`:** Keep `scheduler = "app.__main__:main"` as the first entry under
  `[project.scripts]` in `pyproject.toml`, verified by `tests/test_start_script.py`.

## Rollout / Sequencing

1. Finalize and confirm `specs/007-agent-workers-router/{spec,plan}.md` + spec 006 amendment.
2. Implement `workers/` package (`llm.py`, `config.py`, `activities.py`, `workflows.py`, `runner.py`,
   `__main__.py`, `__init__.py`) and `skills/router/SKILL.md`.
3. Split `app/` (`app/__main__.py` delegation, delete `app/skill_workflow.py` and `app/llm.py`),
   update `pyproject.toml`, `.env.example`, and add `workers.example.json`.
4. Migrate spec-006 tests to `workers.*` and add `tests/test_workers_config.py` and
   `tests/test_workers_router.py`.
5. Update `docs/architecture-scheduler.md`, `AGENTS.md`, `README.md`, tick `specs/README.md`, and
   verify with `uv run --extra dev pytest` and the skill unittest suite.
