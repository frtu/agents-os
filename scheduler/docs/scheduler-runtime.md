# Scheduler Runtime — Activity Flow & Detailed Design

End-to-end runtime architecture for scheduling a recurring bash job via `./skills/scheduler-management`,
enqueueing executions on Temporal's `skills` task queue, polling them in the local worker, and
executing the target command through the catch-all dynamic workflow and `execute_bash` activity.

---

## 1. Runtime Activity Diagram

### End-to-End Execution Flow (Control Plane + Data/Execution Plane)

```mermaid
flowchart TD
    %% Swimlane 1: Control Plane (Schedule Registration / Trigger)
    subgraph CP["1. Control Plane — Skill CLI → SDK → FastAPI → Temporal Schedule"]
        start([Operator / Agent invokes scheduler_api.py])
        cli["skills/scheduler-management/scripts/scheduler_api.py<br/>load_sdk() → split_args() → SchedulerClient.create / run_now"]
        sdk["scheduler_client/client.py<br/>SchedulerClient._call() → UrllibTransport.send()"]
        api["app/schedule_api.py<br/>POST /schedules (201) or POST /schedules/{id}/run (202)"]
        prov["ManagerProvider.get()<br/>lazy Temporal connect (503 on outage, retry on next call)"]
        mgr["app/schedule_manager.py<br/>ScheduleManager.create() / run_now()<br/>validate ScheduleRequest, build_spec(), check conflicts"]
        tsc["app/temporal_schedule_client.py<br/>TemporalScheduleClient.create_schedule() / trigger()"]
    end

    %% Swimlane 2: Temporal Server
    subgraph TS["2. Temporal Server (localhost:7233, namespace: default)"]
        sched[("Temporal Schedule<br/>id: daily-batch-transcribe<br/>Daily 10:00 Asia/Singapore")]
        tq[("Task Queue: skills<br/>Workflow + Activity tasks")]
        hist[("Workflow History & Visibility<br/>TemporalScheduledById")]
    end

    %% Swimlane 3: Local Worker Process
    subgraph LW["3. Local Worker Process (app/__main__.py → workers/runner.py)"]
        boot["serve_with_api(host, port)<br/>SKILL_WORKER_ENABLED=true<br/>load_workers_config() → build_local_worker_components()"]
        poll["temporalio.worker.Worker<br/>polls task_queue='skills' (workflows + activities)"]
        wf["workers/workflows.py<br/>SkillWorkflow / RoutableSkillWorkflow (@workflow.defn(dynamic=True))"]
        decode["_decode(args)<br/>expects exactly 2 args: (executor: str, params: dict)"]
        decValid{"Valid 2-arg<br/>request?"}
        route{"executor == ?"}
        actBash["workflow.execute_activity('execute_bash')<br/>start_to_close=3600s · max_attempts=2"]
        actRouter["workflow.execute_activity('router')<br/>(only if remotes configured)"]
        actLlm["workflow.execute_activity('execute_skill')<br/>start_to_close=300s · max_attempts=5"]
    end

    %% Swimlane 4: Bash Activity Execution
    subgraph BA["4. Bash Executor Activity (workers/bash.py)"]
        gate{"SKILL_BASH_ENABLED<br/>truthy?"}
        val["_validate(params)<br/>XOR(command, script), expanduser(~),<br/>check X_OK, cap timeout ≤ 3300s"]
        valOk{"Valid params &<br/>file/cwd exist?"}
        spawn["asyncio.create_subprocess_exec(*argv, start_new_session=True)"]
        wait["asyncio.wait_for(proc.communicate(), timeout)"]
        timedOut{"Timed out?"}
        killpg["os.killpg(proc.pid, SIGKILL)<br/>kill entire process group"]
        exitOk{"exit_code == 0?"}
        bizErr(["BusinessException<br/>(non_retryable=True — fail fast)"])
        techErr(["TechnicalException<br/>(retryable per RetryPolicy)"])
        done(["Return JSON:<br/>{exit_code, stdout_tail, stderr_tail, duration_seconds}"])
    end

    %% Control Plane edges
    start --> cli --> sdk --> api --> prov --> mgr --> tsc -->|"gRPC CreateSchedule / Trigger"| sched

    %% Schedule firing to Task Queue
    sched -->|"At 10:00 Asia/Singapore (or run_now)<br/>starts BatchTranscribeWorkflow with args=['bash', {...}]"| tq

    %% Worker polling & dynamic workflow
    boot --> poll
    tq <-->|"gRPC long-poll"| poll
    poll -->|"Unregistered workflow type → dynamic fallback"| wf
    wf --> decode --> decValid
    decValid -->|"No"| bizErr
    decValid -->|"Yes"| route
    route -->|"'bash'"| actBash
    route -->|"'router' (multi-agent mode)"| actRouter
    route -->|"any other skill id"| actLlm

    %% Activity dispatch through Temporal task queue
    actBash -->|"ActivityTaskScheduled on 'skills'"| tq
    poll -->|"ActivityTaskStarted: execute_bash"| gate

    %% Bash executor branch
    gate -->|"No"| bizErr
    gate -->|"Yes"| val --> valOk
    valOk -->|"No"| bizErr
    valOk -->|"Yes"| spawn
    spawn -->|"OSError / spawn failure"| techErr
    spawn --> wait --> timedOut
    timedOut -->|"Yes"| killpg --> techErr
    timedOut -->|"No"| exitOk
    exitOk -->|"No (non-zero)"| bizErr
    exitOk -->|"Yes (0)"| done

    %% Completion back to Temporal
    done -->|"ActivityTaskCompleted → WorkflowExecutionCompleted"| hist
    bizErr --> hist
    techErr -->|"Retry if attempts < max_attempts"| tq
```

---

## 2. Detailed Design

### 2.1 Process Bootstrap & Runtime Wiring

When the service starts via `./start.sh start` (which loads `.env` and launches `uv run scheduler`
from the first `[project.scripts]` entry in `pyproject.toml`):

1. **`app/__main__.py:50` (`main`)** checks `workers.config.worker_enabled()` (`SKILL_WORKER_ENABLED`
   in `{"1", "true", "yes", "on"}`).
   - When disabled: runs `uvicorn.run("app.api:app", ...)` only — nothing polls Temporal.
   - When enabled: delegates via `asyncio.run(serve_with_api(host, port))`.
2. **`workers/runner.py:109` (`serve_with_api`)**:
   - Calls `load_workers_config()` (`workers/config.py:330`), reading `WORKERS_CONFIG` (default
     `workers.json`). When absent or `"agents": []`, `config.is_simple_mode` is `True`.
   - Calls `build_local_worker_components(config)` (`workers/runner.py:41`):
     - **Simple mode:** returns `([SkillWorkflow], [execute_skill, execute_bash])`.
     - **Multi-agent / router mode:** returns `([RoutableSkillWorkflow], [local_execute_skill, execute_bash, router, named_local_activity])`.
   - Starts uvicorn serving `app.api:app` as an asyncio task (`serve_task`), then connects to
     Temporal in the background via `_connect_temporal()` (`workers/runner.py:86`) with retry-on-failure
     so `/health` stays up even if Temporal is temporarily unreachable.
   - Opens one `temporalio.worker.Worker` per queue in `config.local.task_queues` (`SKILL_TASK_QUEUES`,
     default `["skills"]`), polling both workflow and activity tasks concurrently alongside uvicorn.

### 2.2 Control Plane: Skill CLI → Client SDK → HTTP API → Temporal Schedule

1. **Agent Skill CLI (`skills/scheduler-management/scripts/scheduler_api.py`):**
   - `load_sdk()` (`:46`) imports `scheduler_client` from `$SCHEDULER_API_SDK_PATH` or repo root — zero
     third-party dependencies.
   - `split_args()` (`:70`) parses `key=VALUE` CLI tokens with `json.loads` fallback to string (so
     `recurrence={"kind":"daily","at":"10:00"}` and `args=["bash",{"script":...,"args":[...]}]`
     become native Python dicts/lists).
   - Invokes the matching method on `SchedulerClient` (or uses `RecordingTransport(dry_run=True)`
     when `--dry-run` is passed).
2. **Client SDK (`scheduler_client/client.py`, `scheduler_client/transport.py`):**
   - `SchedulerClient.create()` (`:66`) sends `POST /schedules` with JSON payload via
     `UrllibTransport.send()` (`transport.py:49`).
   - `SchedulerClient.run_now()` sends `POST /schedules/{id}/run`.
   - `SchedulerClient.executions()` sends `GET /schedules/{id}/executions`.
   - Typed errors (`NotFoundError`, `ConflictError`, `DeletedError`, `TemporalUnavailableError`,
     `ServiceUnreachableError`) map HTTP status/error codes to exit codes `1`–`4`.
3. **HTTP Controller (`app/api.py`, `app/schedule_api.py`):**
   - `app/api.py:43` mounts `schedule_api.install(app)` on the FastAPI app (Swagger UI at `/api`).
   - `ManagerProvider` (`app/schedule_api.py:76`) connects to Temporal lazily on the first schedule
     request; outages map to HTTP `503 temporal_unavailable`.
   - `create_schedule()` (`:248`) validates the request body with Pydantic `ScheduleRequest`
     (`app/schedule_models.py`), returning `201 Created` (`ScheduleView`).
   - `run_now()` (`:299`) triggers an immediate execution, returning `202 Accepted` (`RunAccepted`).
4. **Schedule Manager & Low-Level Client (`app/schedule_manager.py`, `app/temporal_schedule_client.py`):**
   - `ScheduleManager.create()` (`:151`) derives the slug id (`daily-batch-transcribe`), checks
     same-name / same-workflow+trigger conflicts (`_conflicts()`, `:506`), converts the calendar
     recurrence (`Daily(at=time(10, 0))`, `timezone="Asia/Singapore"`) via `build_spec()` into a
     Temporal `ScheduleSpec`, stores `ManagedMeta` in the start-workflow action memo key
     `schedule_manager` (`:87`), and calls `TemporalScheduleClient.create_schedule()` (`:330`).
   - `ScheduleManager.run_now()` (`:293`) rejects soft-deleted schedules and delegates to
     `TemporalScheduleClient.trigger()` (`:550`), causing Temporal to enqueue a workflow execution on
     the schedule's `task_queue` (`skills`) immediately.

### 2.3 Execution Plane: Task Queue → Catch-All Dynamic Workflow

1. **Enqueue on `task_queue` (`skills`):**
   - On each scheduled tick (10:00 `Asia/Singapore` = `02:00 UTC`) or on `run_now`, Temporal creates
     a workflow execution with:
     - Workflow ID: `<schedule-id>-<UTC-timestamp>` (e.g. `daily-batch-transcribe-2026-12-12T14:01:41Z`)
     - Workflow Type: `BatchTranscribeWorkflow` (any name works)
     - Task Queue: `skills`
     - Args: `["bash", {"script": "~/git/agents-os/skills/transcribe-voice-memo/scripts/batch_transcribe.sh", "args": ["~/notes/vault/raw/transcripts/"]}]`
     - Search Attributes: `TemporalScheduledById = "daily-batch-transcribe"`, `TemporalScheduledStartTime`.
2. **Dynamic Workflow Dispatch (`workers/workflows.py`):**
   - Because `BatchTranscribeWorkflow` is not registered by name, Temporal's worker routes the task to
     the registered `@workflow.defn(dynamic=True)` class (`SkillWorkflow` at `:108` or
     `RoutableSkillWorkflow` at `:117`).
   - `_decode(args)` (`:52`) validates that `len(args) == 2`, decodes both `RawValue` payloads into
     `(executor: str, params: dict)`, and raises `ApplicationError(..., type="BusinessException",
     non_retryable=True)` on any shape violation.
   - `_run_dynamic()` (`:69`) inspects `executor` (never `workflow_type`):
     - When `executor == "bash"` (`:88`): dispatches activity `"execute_bash"` on the **same task
       queue (`skills`)** with:
       - `start_to_close_timeout = timedelta(seconds=3600)` (`_BASH_START_TO_CLOSE`, `:28`)
       - `retry_policy = RetryPolicy(initial_interval=30s, backoff_coefficient=2.0, maximum_attempts=2)` (`_BASH_RETRY`, `:30`)
     - When `enable_router and executor == "router"` (`:95`): dispatches `"router"` (`300s`, 5 attempts).
     - Otherwise (`:98`): dispatches `"execute_skill"` (`300s`, 5 attempts).
   - Workflow code stays strictly deterministic (no filesystem, env, or network I/O).

### 2.4 Bash Executor Activity (`workers/bash.py`)

When the worker picks up `ActivityTaskScheduled(activity_type="execute_bash")` from `skills`:

1. **Opt-in gate (`workers/bash.py:35`, `:164`):** `bash_enabled()` checks `SKILL_BASH_ENABLED` in
   `{"1", "true", "yes", "on"}`. If off, raises non-retryable `BusinessException` naming the flag —
   no subprocess is spawned.
2. **Validation (`_validate`, `:54`):**
   - Enforces exclusive-or on `command` vs `script`.
   - Validates `args` (list of scalars), `cwd` (existing directory, `~` expanded), and `timeout`
     (default `240.0s`, capped at `_MAX_TIMEOUT_SECONDS = 3300.0s`, strictly below the `3600s`
     activity timeout so Temporal never cancels before cleanup).
   - For `script`: expands `~` (`os.path.expanduser`), verifies `os.path.isfile`, and builds
     `[script_path, *args]` when `os.X_OK` is set (as for `batch_transcribe.sh`, `-rwxr-xr-x`), or
     `["bash", script_path, *args]` otherwise.
   - For `command`: builds `["bash", "-c", command, *args]`.
   - Any validation error raises non-retryable `BusinessException`.
3. **Subprocess execution & timeout isolation (`_run_process`, `:103`):**
   - Spawns with `asyncio.create_subprocess_exec(*argv, cwd=cwd, stdout=PIPE, stderr=PIPE,
     start_new_session=True)`. Spawn failure raises retryable `TechnicalException`.
   - Awaits `asyncio.wait_for(proc.communicate(), timeout=timeout)`.
   - On `asyncio.TimeoutError`: sends `SIGKILL` to the entire process group via
     `os.killpg(proc.pid, signal.SIGKILL)` (so child processes like `whisper` are killed too) and
     raises retryable `TechnicalException`.
   - Truncates `stdout` / `stderr` to the last `2000` chars (`_TAIL_CHARS`, `:30`).
   - Non-zero `exit_code`: raises non-retryable `BusinessException` (carrying up to 500 chars of
     `stderr_tail` for Temporal UI debugging).
   - Exit code `0`: logs structured JSON event (`bash_attempt_finished` — no command or output
     payloads) and returns:
     ```json
     {"exit_code": 0, "stdout_tail": "...", "stderr_tail": "...", "duration_seconds": 0.096}
     ```

---

## 3. Class & Module Diagram

```mermaid
classDiagram
    direction TB

    namespace scheduler_client_pkg {
        class SchedulerClient {
            +str base_url
            +Transport transport
            +health() dict
            +list(status) list~Schedule~
            +create(name, workflow, task_queue, recurrence, args, timezone, ...) Schedule
            +run_now(schedule_id) dict
            +executions(schedule_id, limit, upcoming) ExecutionReport
        }
        class Transport {
            <<interface>>
            +send(request: Request) Response
        }
        class UrllibTransport {
            +float timeout
            +send(request: Request) Response
        }
        class RecordingTransport {
            +bool dry_run
            +list~Request~ requests
            +send(request: Request) Response
        }
    }

    namespace app_pkg {
        class ManagerProvider {
            +get() ScheduleManager
        }
        class ScheduleManager {
            -TemporalScheduleClient _sc
            +create(request: ScheduleRequest, force: bool) ScheduleView
            +run_now(schedule_id: str) None
            +executions(schedule_id: str, limit: int, upcoming: int) ExecutionReport
        }
        class ScheduleRequest {
            +str name
            +str workflow
            +str task_queue
            +Recurrence recurrence
            +list~Any~ args
            +str timezone
        }
        class TemporalScheduleClient {
            -Client _client
            +connect(settings: TemporalSettings) TemporalScheduleClient
            +create_schedule(schedule_id, workflow, *args, task_queue, spec, ...) ScheduleHandle
            +trigger(schedule_id: str) None
            +workflow_executions(schedule_id: str, limit: int) list~ScheduledWorkflowRun~
        }
    }

    namespace workers_pkg {
        class WorkersConfig {
            +AgentFolder local
            +tuple~AgentFolder~ remotes
            +bool is_simple_mode
            +catalog() list~dict~
        }
        class AgentFolder {
            +str name
            +str description
            +Path path
            +tuple~str~ task_queues
            +str agents_md
            +tuple~SkillDescriptor~ skills
        }
        class SkillWorkflow {
            <<dynamic workflow>>
            +run(args: Sequence~RawValue~) dict
        }
        class RoutableSkillWorkflow {
            <<dynamic workflow>>
            +run(args: Sequence~RawValue~) dict
        }
        class BashExecutorModule {
            <<workers.bash>>
            +bash_enabled(env) bool
            +execute_bash(skill: str, params: dict) dict
            -_validate(params: dict) tuple
            -_run_process(argv, timeout, cwd) dict
        }
        class SkillActivityExecutor {
            +AgentFolder folder
            +bool use_context
            +run(skill: str, params: dict, system_prompt_override) dict
        }
        class LlmAdapter {
            -LlmSettings _settings
            +complete(skill: str, params: dict, system_prompt) dict
        }
    }

    Transport <|.. UrllibTransport
    Transport <|.. RecordingTransport
    SchedulerClient --> Transport : sends HTTP JSON
    SchedulerClient ..> ManagerProvider : HTTP REST (/schedules, /run, /executions)
    ManagerProvider --> ScheduleManager : lazy connect
    ScheduleManager --> ScheduleRequest : validates
    ScheduleManager --> TemporalScheduleClient : wraps SDK calls
    TemporalScheduleClient ..> SkillWorkflow : Temporal Server dispatches on task_queue='skills'
    WorkersConfig *-- AgentFolder : local + remotes
    SkillWorkflow ..> BashExecutorModule : executor == 'bash' (execute_bash)
    SkillWorkflow ..> SkillActivityExecutor : other executors (execute_skill)
    RoutableSkillWorkflow ..> BashExecutorModule : executor == 'bash'
    RoutableSkillWorkflow ..> SkillActivityExecutor : execute_skill / router
    SkillActivityExecutor --> LlmAdapter : OpenAI /chat/completions
```

---

## 4. Exact File & Symbol Reference

| Stage | File & Line | Symbol / Role |
| --- | --- | --- |
| Skill CLI runner | `skills/scheduler-management/scripts/scheduler_api.py:46` | `load_sdk()`, `split_args()` (`:70`), `main()` (`:112`) |
| Client SDK | `scheduler_client/client.py:28` | `SchedulerClient.create()` (`:66`), `run_now()`, `executions()` |
| HTTP transport | `scheduler_client/transport.py:45` | `UrllibTransport.send()`, `RecordingTransport` (`:76`) |
| FastAPI app & Swagger | `app/api.py:22` | `app`, `schedule_api.install(app)` (`:43`), `/health` (`:52`) |
| Schedule HTTP controller | `app/schedule_api.py:76` | `ManagerProvider`, `create_schedule()` (`:248`), `run_now()` (`:299`), `executions()` (`:332`) |
| Domain models & recurrences | `app/schedule_models.py:57` | `Weekday`, `Overlap`, `ScheduleFilter`, `Daily`, `ScheduleRequest`, `build_spec()` |
| Schedule manager | `app/schedule_manager.py:114` | `ScheduleManager.create()` (`:151`), `run_now()` (`:293`), `executions()` (`:357`) |
| Temporal schedule wrapper | `app/temporal_schedule_client.py:192` | `TemporalScheduleClient.create_schedule()` (`:330`), `trigger()` (`:550`), `workflow_executions()` (`:628`) |
| Service entry & worker gate | `app/__main__.py:50` | `main()` — delegates to `workers.runner.serve_with_api` iff `SKILL_WORKER_ENABLED` |
| Worker config & discovery | `workers/config.py:28` | `worker_enabled()`, `task_queues()` (`:47`), `AgentFolder` (`:178`), `WorkersConfig` (`:212`), `load_workers_config()` (`:330`) |
| Worker runner & wiring | `workers/runner.py:41` | `build_local_worker_components()`, `_connect_temporal()` (`:86`), `serve_with_api()` (`:109`) |
| Catch-all dynamic workflow | `workers/workflows.py:52` | `_decode()`, `_run_dynamic()` (`:69`), `SkillWorkflow` (`:108`), `RoutableSkillWorkflow` (`:117`) |
| Bash executor activity | `workers/bash.py:35` | `bash_enabled()`, `_validate()` (`:54`), `_run_process()` (`:103`), `execute_bash()` (`:158`) |
| LLM / router activities | `workers/activities.py:100` | `SkillActivityExecutor`, `execute_skill()` (`:166`), `make_router_activity()` (`:201`) |
| Process launcher | `start.sh:53` | `load_env()`, `do_start()` (`:146`), `print_endpoints()` (`:183`) |

---

## 5. Live Runtime Verification Trace (2026-12-12)

Verified against local Temporal (`localhost:7233`, namespace `default`) with `SKILL_WORKER_ENABLED=true`,
`SKILL_TASK_QUEUES=skills`, and `SKILL_BASH_ENABLED=true`:

1. **Schedule created via skill CLI:**
   ```bash
   python3 skills/scheduler-management/scripts/scheduler_api.py create \
     name="Daily batch transcribe" \
     workflow=BatchTranscribeWorkflow \
     task_queue=skills \
     'recurrence={"kind":"daily","at":"10:00"}' \
     timezone=Asia/Singapore \
     'args=["bash",{"script":"~/git/agents-os/skills/transcribe-voice-memo/scripts/batch_transcribe.sh","args":["~/notes/vault/raw/transcripts/"]}]'
   ```
   - Created schedule `daily-batch-transcribe` (`Daily at 10:00 (Asia/Singapore)`, next run `2026-12-13T02:00:00Z`).
2. **Immediate trigger & Temporal event trace:**
   ```bash
   python3 skills/scheduler-management/scripts/scheduler_api.py run_now daily-batch-transcribe
   ```
   - Workflow ID: `daily-batch-transcribe-2026-12-12T14:01:41Z`
   - Temporal history events observed:
     1. `#1 EVENT_TYPE_WORKFLOW_EXECUTION_STARTED` (`type=BatchTranscribeWorkflow`, `queue=skills`)
     2. `#2–#4 EVENT_TYPE_WORKFLOW_TASK_SCHEDULED / STARTED / COMPLETED` (polled by local worker; dynamic `SkillWorkflow` decoded `("bash", {...})`)
     3. `#5 EVENT_TYPE_ACTIVITY_TASK_SCHEDULED` (`activity=execute_bash`, `queue=skills`, `start_to_close=3600s`, `max_attempts=2`)
     4. `#6–#7 EVENT_TYPE_ACTIVITY_TASK_STARTED / COMPLETED` (`attempt=1`, local worker executed `batch_transcribe.sh`)
     5. `#8–#11 EVENT_TYPE_WORKFLOW_TASK_* → EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED`
   - Returned workflow result:
     ```json
     {
       "duration_seconds": 0.096,
       "exit_code": 0,
       "stderr_tail": "No recordings found.\n",
       "stdout_tail": "No recordings found.\n"
     }
     ```
