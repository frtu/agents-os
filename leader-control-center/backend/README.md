# Leader Control Center — Backend

FastAPI service that exposes the human-in-the-loop control plane for durable AI
workflows. It serves a **command-oriented** REST API plus a WebSocket stream
under `/api/v1`, backed by a **SQLite** store (in-memory working set, write-through
to disk) and a background **simulation engine** that stands in for a real durable
engine (Temporal) during the MVP.

The backend implements the specs in [`../_specs_/`](../_specs_) and the condensed
design docs in [`../_docs_/`](../_docs_). If code and spec disagree, `_specs_/domain/`
wins, then the root [`../README.md`](../README.md).

**Persistence:** the datastore for the MVP is **SQLite**, a single file under the
project-root `data/` directory (`../data/` relative to `backend/`). The storage
technology and its deltas from the canonical Postgres data model are defined in
[`storage.md`](storage.md), which overlays
[`../_specs_/database/data-model.md`](../_specs_/database/data-model.md).

## Stack

- Python 3.11+ · FastAPI · Pydantic v2 · Uvicorn
- [uv](https://docs.astral.sh/uv/) for env + running
- [`temporalio`](https://github.com/temporalio/sdk-python) Python SDK for the Temporal adapter (see [`dependencies.md`](dependencies.md))
- **SQLite** file at `../data/leader-control-center.db` (see [`storage.md`](storage.md)):
  aggregates persist as JSON documents, written through on the event bus; state
  survives restarts and seeds only on first run. Set `DATABASE_URL` to use
  **PostgreSQL** instead — see [PostgreSQL store (spec 004)](#postgresql-store-spec-004).

## PostgreSQL store (spec 004)

When `DATABASE_URL` is set (e.g. `postgresql://lcc:lcc@localhost:5432/lcc`), the
backend persists to Postgres with a dedicated role, database, and schema (`lcc`),
isolated from Temporal's own persistence. One-time setup (idempotent; needs the
`temporal-postgresql` container running — from the workspace stack
`../../docker/temporal` or the in-repo `../_infra_/docker-temporal`):

```bash
../postgresql_bootstrap.sh   # project-root script: backend/.env from the example
                             # (if missing), uncomment DATABASE_URL, create role/db, migrate
```

It wraps the two manual steps, which you can still run alone:

```bash
./migration/000_bootstrap.sh                       # create role lcc + db lcc
DATABASE_URL=postgresql://lcc:lcc@localhost:5432/lcc \
  uv run python -m migration.run                   # apply V*__*.sql migrations
```

To go back to SQLite, comment `DATABASE_URL` out in `.env`.

Migrations are numbered `V*__*.sql` files in [`migration/`](migration) — add one
to change the schema; the runner applies pending ones in version order (`V2`
before `V10`), each in its own transaction, tracked in `lcc.schema_migrations`.
It stops at the first failing script (earlier ones stay applied, later ones are
not attempted) and changes the role's `search_path` for the `lcc` database
only. `./start.sh` runs it before the backend whenever `DATABASE_URL` is set and
refuses to start the backend if it fails. Connecting to an unmigrated database
fails with an error naming the command above. Live tests:
`LCC_PG_TEST=1 uv run --extra dev pytest tests/test_pg_storage.py`. The runtime model is unchanged:
the same `aggregates(collection, id, ord, data jsonb)` rows SQLite writes.

## Dependencies

External services are **optional** in the MVP (the simulation engine runs
in-process). Start them on demand when working on the adapter that needs them.

| Dependency | Location (relative to `backend/`) | Start | Stop | Endpoints |
| ---------- | --------------------------------- | ----- | ---- | --------- |
| Temporal (+ Postgres, UI) | [`../_infra_/docker-temporal`](../_infra_/docker-temporal) | `docker compose -f ../_infra_/docker-temporal/docker-compose.yml up -d` | `docker compose -f ../_infra_/docker-temporal/docker-compose.yml down` | gRPC `localhost:7233` (host port, `TEMPORAL_GRPC_PORT`) · UI `http://localhost:8080` · Postgres `localhost:5432` |

The compose file reads its image versions from the `.env` next to it; `-f`
resolves that `.env` from the compose file's folder, so it works from `backend/`.

From the project root, `./start.sh --temporal` (or `WITH_TEMPORAL=1 ./start.sh`)
starts Temporal with the backend and frontend, and stops it on Ctrl+C.

## Run

Whole stack (backend + frontend, optional Temporal) from the project root. It
runs `backend/start.sh` and `frontend/start.sh` side by side; Ctrl+C stops both,
and if either exits the other is stopped too:

```bash
./start.sh                                    # backend :8010 (+ Temporal), frontend :5173
./start.sh -p 8100 -f 5180                    # custom backend / frontend ports
./start.sh --no-temporal                      # skip Temporal
./start.sh --keep-temporal                    # leave Temporal up after Ctrl+C
./start.sh --help                             # all options
```

The three scripts share their helpers (`.env` loading, port checks, process
cleanup) through `../scripts/start-lib.sh`.

Backend + its docker stack (no frontend), from `backend/`:

```bash
./start.sh                                    # docker compose stack + backend :8010, foreground
./start.sh -p 8100                            # custom backend port
./start.sh --keep-docker                      # leave the docker stack up after Ctrl+C
./start.sh --no-docker                        # backend only, no Docker
./start.sh --help                             # all options
```

The same script is a full lifecycle manager (modeled on the bootstrap-python
`start.sh`); plain `./start.sh` (= `fg`) keeps the historic foreground flow
that `../start.sh` composes on:

```bash
./start.sh start       # background: pid in .run/backend.pid, log in .run/backend.log
./start.sh status      # running? (+ docker compose ps)
./start.sh logs        # follow .run/backend.log
./start.sh restart     # stop + start the backend only (docker stack untouched)
./start.sh restart --all  # also bounce the docker compose stack
./start.sh stop        # graceful SIGTERM stop (+ docker stack this run started)
```

It loads `backend/.env` (creating it from `.env.example` on first run), refuses
busy ports (backend and `DOCKER_PORTS`), applies pending PostgreSQL migrations
when `DATABASE_URL` is set (fail-fast), and reuses a docker stack that is
already healthy, in which case it leaves it running on exit. Ctrl+C otherwise
stops the backend and the containers it started; a background `start` leaves
a `.run/docker.started` marker so a later `stop` tears down the stack it
brought up. `docker compose` runs inside the stack's folder, so the stack's own
`.env` applies. Once the stack is healthy it runs `DOCKER_READY_CMD`, if set.
A missing `uv`, Docker daemon or compose file, or an unknown option, exits
with code 2. `tests/test_start_script.py` covers the lifecycle offline (shim
`docker`/`uv` on `PATH`, temp `RUN_DIR`).

Backend only, by hand:

```bash
uv sync                                       # install deps
uv run uvicorn app.main:app --reload --port 8010
```

- API base: `http://localhost:8010/api/v1`
- WebSocket stream: `ws://localhost:8010/api/v1/stream`
- OpenAPI docs: `http://localhost:8010/api`
- Probes ([spec 003](../_specs_/features/003-runtime-health-and-local-bind/spec.md)):
  liveness `http://localhost:8010/health`, readiness `http://localhost:8010/ready`
  (`503` + the failing check's cause when not ready); `./start.sh status` probes
  liveness
- Backend console (Gradio, read-only): `http://localhost:8010/ui` — sidebar
  menus Board / Definitions / Executions
  ([spec 002](../_specs_/features/002-backend-console/spec.md))

A background loop ticks every `SIMULATION_TICK_SECONDS` (default 2.5s), advancing
running executions: raising Human Requests, producing Artifacts, appending
Timeline events, and emitting realtime messages. Set the interval to `0` to
disable it (see [`.env.example`](.env.example)).

## Test

```bash
uv sync --extra dev
uv run pytest
```

## Architecture

Layered, dependency arrows point inward. The domain has no FastAPI/HTTP imports;
business logic depends only on the `WorkflowEngine` port, so a Temporal adapter
can replace the simulation engine behind the same interface later.

```text
app/
  main.py            FastAPI factory: mounts routers under /api/v1, runs the
                     simulation tick as a lifespan background task
  config.py          env-driven Settings (HOST, PORT, tick seconds, CORS)

  api/               HTTP boundary (only layer that knows about FastAPI)
    routers/         one module per resource family (see Endpoints below)
    schemas.py       request bodies (responses reuse domain models directly)
    deps.py          DI: resolves the singleton ControlCenter
    errors.py        maps domain errors -> HTTP (NotFound 404, Invariant 422)
    ws.py            /stream WebSocket: broadcasts realtime bus messages

  application/
    activities.py    ActivityDefinitionService — CRUD, template render, webhook
                     test (bash is syntax-checked only, never run here)
    schedules.py     ScheduleService — Schedule commands + the process manager
                     that turns due occurrences into Stories (overlap, catch-up,
                     failure count, auto-archive)
    service.py       ControlCenter — the use-case facade the API calls.
                     Queries read store projections; commands validate intent
                     and delegate runtime effects to the engine. build_control_
                     center() composes store + engine + seed.

  domain/            pure business model (no I/O)
    activity_template.py  {{param}} rendering per slot (shell/URL/JSON) + ${env:NAME}
    models.py        Pydantic projections; serialize snake_case -> camelCase to
                     match frontend/src/types/domain.ts exactly
    enums.py         all status/type enums (the state-machine vocabulary)
    board.py         Kanban column derivation (column_for / empty_columns)
    decisions.py     which Decision actions each Human Request type allows
    events.py        realtime message bus types (MessageType, RealtimeMessage)

  infra/
    store.py         in-memory working set (aggregates + indexes) + event bus
    db.py            SQLite persistence (write-through on the bus); see storage.md
    seed.py          sample portfolio/initiatives/stories/tasks on first run

  ui/                Gradio console mounted at /ui (spec 002); a pure client of
                     /api/v1 over HTTP — never imports the other layers
    client.py        ConsoleApi (labelled reads, ApiError with status + detail)
    render.py        JSON -> sidebar HTML trees and detail views (pure)
    console.py       gr.Blocks: sidebar (Board/Definitions/Executions) + detail

  workflow/
    port.py          WorkflowEngine Protocol (engine-agnostic contract)
    scheduler_port.py  SchedulerPort Protocol (time triggers)
    in_process_scheduler.py  default SchedulerPort adapter (SQLite cursor + tick)
    simulation.py    SimulationEngine — MVP adapter; all runtime state
                     transitions live here (Temporal adapter slots in later)

tests/
  test_smoke.py      API smoke tests (httpx against the app)
```

### Request flow

```text
HTTP request → router (api/) → ControlCenter (application/) → domain / store
                                        │
                                        └── commands → WorkflowEngine port → SimulationEngine
                                                                                   │
                                        realtime bus ◄── store ◄── state changes ──┘
                                        │
                              WebSocket /stream broadcasts → frontend invalidates queries
```

## Endpoints (`/api/v1`)

The API exposes **business commands**, not CRUD. All paths are prefixed with
`/api/v1`.

| Area | Method + path | Purpose |
| ---- | ------------- | ------- |
| Board | `GET /initiatives` | initiative summary rows |
| | `POST /initiatives` | create initiative |
| | `POST /initiatives/reorder` | reorder initiatives |
| | `GET /initiatives/{id}/board` | full Kanban projection |
| Stories | `GET /stories?initiativeId=` | board cards of all initiatives, or of one ([spec 010](../_specs_/features/010-story-list-and-extension-start/spec.md)) |
| | `POST /stories` | create story |
| | `POST /stories/draft` | LLM-assisted draft prefill (heuristic in MVP) |
| | `GET /stories/{id}/tasks` | tasks for a story |
| | `GET /stories/{id}/artifacts` | artifacts for a story |
| | `POST /stories/{id}/start` | start a Story Execution |
| Epics | `GET /epics?initiativeId=` | epics of all initiatives, or of one |
| Workspaces | `GET /workspaces` · `?workspace=NAME` on any call | names in use; limit a call to a notes folder or a product ([spec 011](../_specs_/features/011-product-workspaces/spec.md)) |
| Tasks | `GET /tasks?storyId=&initiativeId=` | tasks of the boards' stories |
| | `POST /tasks/{id}/ready` | mark task Ready |
| | `POST /tasks/{id}/start` | start a single Task Execution |
| Executions | `GET /executions?storyId=&status=` | newest first |
| | `GET /executions/{id}` | execution detail |
| | `GET /executions/{id}/timeline` | append-only event history |
| | `POST /executions/{id}/cancel` · `/retry` | runtime commands |
| | `GET /executions/{id}/decisions` | open decisions-to-make |
| | `GET /executions/{id}/decisions/history` | immutable decision audit trail |
| | `POST /executions/{id}/decisions/{decisionId}/{action}` | resolve a request — `approve`, `reject`, `clarify`, `continue`, `abort`, `retry`, `select`, `custom` |
| | `GET /decisions?storyId=` | recorded decisions, newest first |
| Attention | `GET /attention` | global open Human Requests |
| Artifacts | `GET /artifacts?storyId=` | newest first |
| | `GET /artifacts/{id}` | artifact (with content) |
| Catalog | `GET /capabilities` · `GET /providers` | capability/provider catalog |
| Activity definitions | `GET/POST /activity-definitions` · `GET/PATCH/DELETE /activity-definitions/{id}` | UI "Tasks": reusable bash / webhook building blocks (see [`_specs_/execution/activity-definitions.md`](../_specs_/execution/activity-definitions.md)) |
| | `POST /activity-definitions/{id}/render` · `/test` | preview with parameters; send a webhook once (secrets from `${env:NAME}`) |
| Schedules | `GET /schedules` · `GET /schedules/{id}` · `GET /schedules/{id}/runs` | time-triggered Stories (see [`_specs_/planning/schedules.md`](../_specs_/planning/schedules.md)) |
| | `POST /schedules/preview` · `POST /schedules` · `PATCH /schedules/{id}` | preview sentence + next occurrences, create, update |
| | `POST /schedules/{id}/pause` · `/resume` · `/trigger` · `/archive` | lifecycle commands; `trigger` = Run now |
| Jira extension ([spec 005](../_specs_/features/005-jira-links/spec.md)) | `GET /jira/status` · `GET /jira-links?key=` | only with `app.extensions.jira.main:app` (see [Jira extension](#jira-extension-spec-005)): config summary (no secrets); items linked to a key |
| | `PUT/DELETE /jira-links/{collection}/{itemId}` | attach / detach a Jira key (initiatives, epics, stories, tasks) |
| | `POST /jira/import` | reconcile issues the caller has read (no Jira credentials here); `product`, `dryRun`, `prefer` |
| | `POST /jira/pull` · `POST /jira/push/{collection}/{itemId}` · `POST /jira/sync` | import from Jira, push one item, two-way sync; `dryRun`, `prefer=local\|remote`, `pushNew` |
| Obsidian extension ([spec 009](../_specs_/features/009-obsidian-workspaces/spec.md)) | `GET /obsidian/status` · `GET /obsidian/{collection}[/{id}]` · `POST /obsidian/epics` · `/obsidian/tasks` · `PATCH/DELETE …/{id}` | only with `app.extensions.obsidian.main:app` (see [Obsidian extension](#obsidian-extension-spec-009)); planning routes work on notes |
| Notifications | `GET /notifications` | open notifications |
| | `POST /notifications/{id}/open` · `/ack` · `/close` | lifecycle: UNREAD→READ→ACKED→CLOSED |
| Realtime | `WS /stream` | broadcast bus (client invalidates queries on messages) |

## Jira extension (spec 005)

Jira links and two-way sync (including the core assignee, spec 006) ship as an optional extension in
`app/extensions/jira/`. It leaves the core untouched: it extends
`ControlCenter` (`JiraControlCenter`) and the wire models (`JiraStory(Story)`,
…), replaces the 12 planning routes whose response shape grows, and keeps its
links on the planning items themselves (spec 007). Run the extended app instead of the core one:

```bash
./start.sh start --extension jira             # or LCC_EXTENSION=jira in .env
uv run uvicorn app.extensions.jira.main:app --host 127.0.0.1 --port 8010
```

Without the option, `./start.sh` runs the core app (`app.main:app`), where `/jira/*` is `404`. Settings are the
`JIRA_*` rows in [Configuration](#configuration). Contract:
[`rest-api.md` → Jira links & sync](../_specs_/api/rest-api.md#jira-links--sync-spec-005).
Try a sync with `{"dryRun": true}` first.

**Without a token.** An agent with its own Jira login (for example an Atlassian MCP
server, which signs in through the browser) can read the issues and hand them over:
`POST /jira/import {"issues": [...]}`, each as Jira's REST API returns it, with the fields
`summary, description, issuetype, parent, assignee, priority, updated, duedate, project, status`.
The [`jira-sync`](../skills/jira-sync/SKILL.md) skill does this, and the export below.
Only `JIRA_BASE_URL` is needed. `JIRA_PROJECT_KEY` is optional everywhere: pull with
`{"projectKey": "PROJ"}` or `{"key": "PROJ-1"}` instead.

**Status, priority, issue types.** Jira's names, translations included, are mapped in
`app/extensions/jira/mapping.json`. Add a name there when a report says it is missing.

**Export.** `GET /jira/export?epicId=…` lists what Jira lacks; `POST /jira/push/epics/{id}`
with `{"children": true}` creates it (token needed). Design and mapping tables:
[`docs/designs/sync-design.md`](../docs/designs/sync-design.md).

## Jira and Obsidian together (spec 010)

`LCC_EXTENSION=obsidian,jira` (or `./start.sh start -x obsidian,jira`) runs
`app/extensions/together/`. **The first one named is the primary:**

| | `obsidian,jira` | `jira,obsidian` |
| --- | --- | --- |
| Listed first | notes | stored items |
| New initiatives and imported issues, unless `LCC_STORAGE` says otherwise | notes | database |
| Issue that is both a note (`Ref link`) and a stored item | the note shows | the stored item shows |
| Import into the database (`LCC_STORAGE=core`) of an issue that is a note | skipped | creates the stored item |

The other copy is only hidden from the planning lists, never changed; swap the order to see
it. A command goes to the side that holds the item.

## Obsidian extension (spec 009)

`app/extensions/obsidian/` serves the planning API from Obsidian workspaces
instead of the store. It delegates to the `project-management` skill
(`../../skills/project-management`), which owns the note format:

```bash
./start.sh start --extension obsidian         # or LCC_EXTENSION=obsidian in .env
OBSIDIAN_WORKSPACES_PATH=~/Workspaces OBSIDIAN_WORKSPACE_DEFAULT=garden \
  uv run uvicorn app.extensions.obsidian.main:app --host 127.0.0.1 --port 8010
```

- **Workspace:** `?workspace=<name>` on any call, else `OBSIDIAN_WORKSPACE_DEFAULT`. A name
  that is no folder is a product: the notes whose `Product` has it, in the default workspace. In
  Python: `ObsidianPlanning(config, workspace="garden")`, or `workspace=` per call.
- **Available:** create, retrieve, modify (title, description, priority, assignee, ETA) and
  soft-delete Initiatives, Epics, Stories and Tasks; mark a Task ready. The id
  is the note's name, the title its heading. The skill also adds its dashboard files on the first create.
- **Soft delete:** the note gets `Deleted: true` and stays in the vault; remove the
  property to restore it. Children are not deleted.
- **Not available (`501`):** what the skill does not have: reorder, draft, start,
  acceptance criteria and workflow definitions.
- **Labels:** `Kind`, `Status` and `Priority` are those of the skill's `config/labels.json`.
- **Assignee:** the note's `Owner`, on create and modify. Only the display name is
  kept: an external account id (e.g. Jira's) is accepted but not recorded.
  When the workspace has a page for that member (`people/members/`), `Owner` links to it:
  `[[page|display name]]`.
- **Unchanged:** executions, catalog and Schedules still use the core store.

Contract: [`rest-api.md` → Obsidian workspaces](../_specs_/api/rest-api.md#obsidian-workspaces-spec-009).

## Conventions

- **Planning is immutable, Runtime is disposable, History is permanent.** Runtime
  code never mutates planning objects.
- **Camel on the wire.** Domain models use snake_case in Python and serialize to
  camelCase; the JSON contract must stay in lockstep with
  `frontend/src/types/domain.ts`.
- **Engine independence.** Never reference Temporal/workflow concepts outside
  `workflow/`. Business code depends on `workflow/port.py` only.
- **Every pause is a Human Request; every Human Request yields one Decision.**

## Configuration

[`.env.example`](.env.example) is the committed template. For local settings,
copy it to `.env`, which is gitignored, so your ports and paths are never committed:

```bash
cp .env.example .env                          # then edit .env
```

`./start.sh`, `../frontend/start.sh` and `../start.sh` load `backend/.env`. The app itself does not read `.env`: when
you run `uvicorn` directly, set variables inline instead, e.g.
`PORT=9000 uv run uvicorn app.main:app --reload --port 9000`.

Precedence in `start.sh`: CLI flags > shell environment > `backend/.env` > defaults.

| Variable | Default | Purpose |
| -------- | ------- | ------- |
| `HOST` | `127.0.0.1` | backend bind address (`start.sh -h`); `0.0.0.0` exposes the unauthenticated API and logs a warning ([spec 003](../_specs_/features/003-runtime-health-and-local-bind/spec.md)) |
| `PORT` | `8010` | backend port (`start.sh -p`); `start.sh` points the vite `/api` proxy at it |
| `LCC_EXTENSION` | `core` | app `start.sh` serves (`-x`, `--extension`): `core`, `jira`, `obsidian`, or both as `obsidian,jira`, the first being the primary ([spec 010](../_specs_/features/010-story-list-and-extension-start/spec.md)) |
| `LCC_STORAGE` | first of `LCC_EXTENSION` | where new initiatives and imported issues are stored: `core` (database) or `obsidian` (notes). A value the extensions cannot serve stops startup ([spec 012](../_specs_/features/012-planning-storage-and-exchange/spec.md)) |
| `FRONTEND_PORT` | `5173` | vite dev server port (`start.sh -f`) |
| `WITH_TEMPORAL` | `0` | `1` makes `start.sh` start and stop Temporal (see [Dependencies](#dependencies)) |
| `SQLITE_PATH` | `../data/leader-control-center.db` | SQLite file path (project-root `data/`); dir is created on startup |
| `DATABASE_URL` | *(unset)* | Postgres DSN (spec 004); when set it replaces SQLite as the store (e.g. `postgresql://lcc:lcc@localhost:5432/lcc`) — see [Postgres](#postgresql-store-spec-004) |
| `DOCKER_COMPOSE` | `../_infra_/docker-temporal/docker-compose.yml` | docker compose file or folder (relative → from `backend/`) that `start.sh` starts/stops with the app |
| `DOCKER_PORTS` | *(empty)* | host ports the docker stack publishes (space/comma-separated), checked for conflicts before `up` |
| `DOCKER_READY_CMD` | *(empty)* | command run from `backend/` once the docker stack is healthy; failures only warn |
| `DOCKER_UI_PORT` | *(empty)* | web UI port of the docker stack, printed with the endpoints after start |
| `STOP_TIMEOUT` | `10` | seconds `start.sh stop` waits for a graceful exit before SIGKILL |
| `SIMULATION_TICK_SECONDS` | `2.5` | seconds between simulation ticks; `0` disables |
| `SCHEDULER_TICK_SECONDS` | `5` | seconds between scheduler ticks (fire due Schedule occurrences, settle runs); `0` disables firing |
| `CONSOLE_UI_ENABLED` | `true` | mount the Gradio console at `/ui` (spec 002) |
| `JIRA_BASE_URL` | *(unset)* | Jira extension only. Jira base URL (https; context path allowed). Turns on links (`{base}/browse/{KEY}`); invalid → startup fails ([spec 005](../_specs_/features/005-jira-links/spec.md)) |
| `JIRA_DEPLOYMENT` | `cloud` | `cloud` (search `/search/jql`, Basic email:token, assignee by accountId) or `server` (Data Center: `/search`, Bearer PAT, assignee by name) |
| `JIRA_PROJECT_KEY` | *(unset)* | optional: default scope of a pull (`project = KEY`), and project of new issues whose parent is not in Jira |
| `JIRA_JQL` | *(unset)* | sync scope override (JQL) |
| `JIRA_EMAIL` · `JIRA_API_TOKEN` | *(unset)* | credentials: cloud = account email + API token; server = PAT in `JIRA_API_TOKEN`. Never logged or returned |
| `JIRA_EPIC_ISSUE_TYPE` · `JIRA_STORY_ISSUE_TYPE` | `Epic` · `Story` | issue types tried first for Epics / Stories, before those of `mapping.json` |
| `JIRA_EPIC_LINK_FIELD` · `JIRA_EPIC_NAME_FIELD` | *(unset)* | server only: Epic Link / Epic Name custom field ids (e.g. `customfield_10014`) when the instance uses them |
| `JIRA_SPRINT_FIELD` | *(unset: asked of Jira)* | sprint custom field id (e.g. `customfield_10020`); unset, the field Jira declares as its sprint field is used (spec 013) |
| `JIRA_TIMEOUT_SECONDS` | `15` | per-request timeout to Jira |
| `OBSIDIAN_WORKSPACES_PATH` | *(unset)* | Obsidian extension only. Absolute base path, one folder per workspace; unset → planning calls are refused; invalid → startup fails ([spec 009](../_specs_/features/009-obsidian-workspaces/spec.md)) |
| `OBSIDIAN_WORKSPACE_DEFAULT` | *(unset)* | workspace used when a call names none |
| `OBSIDIAN_NOTES_DIR` | `vault/wiki/projects` | notes folder inside a workspace |
| `OBSIDIAN_SKILL_PATH` | `../../skills/project-management` | the `project-management` skill (default resolved from the code, not the working directory) |
| `OBSIDIAN_TIMEOUT_SECONDS` | `15` | per-run timeout of the skill |
| `CONSOLE_API_BASE` | `http://127.0.0.1:$PORT` | base URL the console reads `/api/v1` from |
| `CORS_ORIGINS` | `http://localhost:$FRONTEND_PORT,http://127.0.0.1:$FRONTEND_PORT` | allowed origins; `start.sh` derives it from `FRONTEND_PORT` when unset |
