# Implementation Plan: 005 — Jira Links and Sync

**Feature:** [005-jira-links](./spec.md) · **Created:** 2026-12-25

## Constitution Check

- **Extension, not core (decided 2026-12-25).** All of spec 005 lives in
  `backend/app/extensions/jira/` and `frontend/src/types/jira.ts`. No core
  module (`app/api`, `app/application`, `app/domain`, `app/infra`, `app/main.py`,
  `app/config.py`, `types/domain.ts`) is modified. The extension builds on the
  core by subclassing and by wrapping the app the core returns.
- **P2 (planning immutable intent):** links live in the extension's own
  `ext_jira` table, beside planning. The assignee is the core field (spec 006). Attaching a key never
  touches the item (FR-7). Pulled updates are ordinary planning edits (version
  bump), never runtime mutations.
- **P3 (command-oriented, thin routers):** attach/detach/pull/push/sync are
  business commands; each handler is one `JiraControlCenter` call.
- **P4 (engine independence):** Jira is not the workflow engine; its HTTP
  details stay in `extensions/jira/http.py`, behind `JiraPort`.
- **P6 (contract lockstep):** the core contract is unchanged. The extension's
  wire types subclass the core ones (`JiraStory(Story)`, …) and are mirrored 1:1
  in `frontend/src/types/jira.ts`.
- **P8 (offline tests):** every AC runs against an in-memory `FakeJira` port.
- **P9 (error transparency):** Jira's own error text is carried into report
  lines. Startup fails on an invalid base URL, naming the setting.

## Technical Context

FastAPI + Pydantic v2, `httpx` (already a dependency) for Jira, Jira REST API
**v2** (plain-text descriptions on both Cloud and Data Center):

| Need | Cloud (`JIRA_DEPLOYMENT=cloud`) | Server / Data Center (`server`) |
| --- | --- | --- |
| Search | `POST /rest/api/2/search/jql`, `nextPageToken` paging (old `/search` is gone on Cloud) | `POST /rest/api/2/search`, `startAt` paging |
| Get / create / update | `GET /rest/api/2/issue/{key}`, `POST /rest/api/2/issue`, `PUT /rest/api/2/issue/{key}` | same |
| Auth | Basic `email:api-token` | `Authorization: Bearer <PAT>` |
| Assignee | `{"accountId": …}` | `{"name": …}` |
| Parent epic | `parent.key` | `parent.key`, or the Epic Link custom field when `JIRA_EPIC_LINK_FIELD` is set |
| Epic name | — | `JIRA_EPIC_NAME_FIELD` when the instance requires it |

## Architecture Overview

```text
app.extensions.jira.main:app  =  install(app.main.create_app())      ← entry point
  install(): replace 9 core planning routes (same path+method) with extended ones,
             mount /jira routes, map UpstreamError → 502, wrap the core lifespan
  lifespan : core builds ControlCenter → JiraControlCenter.extend(core, …) swapped
             into app.state (same store, engine, schedules, activities)

extensions/jira/
  models.py          JiraInitiative(Initiative), JiraStory(Story), JiraTask(Task),
                     Jira*Summary/CardView/BoardView, sync models (bodies: core)
  config.py          JiraConfig.from_env() + validation (FR-1, FR-2, FR-14, FR-20)
  repository.py      SqliteSidecar / PgSidecar: table ext_jira(collection, id, data)
  links.py           JiraLinks: links, decoration, patch_planning()
  sync.py            JiraPort, JiraIssue, JiraSyncService (pull / push / sync)
  http.py            HttpJira (cloud / server)
  control_center.py  JiraControlCenter(ControlCenter): overrides the planning reads/writes
  router.py          jira_router (new) + planning_router (extended core routes)
```

## Components

- **Overridden routes** (the core route is removed from this app's route list
  only; the core's module-level routers are not mutated): `GET/POST
  /initiatives`, `PATCH /initiatives/{id}`, `POST /initiatives/reorder`,
  `POST /initiatives/{id}/delete`, `GET /initiatives/{id}/board`,
  `POST /stories`, `PATCH /stories/{id}`, `GET /stories/{id}/tasks`.
- **Storage:** `ext_jira(collection, id, data)`, beside the core `aggregates`
  table in the same SQLite file or Postgres database (`lcc.ext_jira`, jsonb).
  It is created by the extension (`CREATE TABLE IF NOT EXISTS`) and written per
  change, never as a snapshot. The core schema and migrations are untouched.
  Collection: `links`, keyed `{collection}:{itemId}`. The assignee is the core
  field (spec 006), stored with its planning item.
- **Events (FR-11):** link changes are emitted on the core bus as
  `StoryUpdated` for the item, with payload
  `{extension: "jira", collection, itemId, oldKey, newKey, by}`. No new core
  message type is needed.
- **Launch:** `uv run uvicorn app.extensions.jira.main:app`. `start.sh` runs
  the core app, unchanged.

## Data Contracts

- `JiraLink`: `id = "{collection}:{itemId}"`, `collection`
  (`initiatives` | `stories` | `tasks`; `epics` resolves to its initiative),
  `itemId`, `key`, `linkedAt`, `remoteUpdated`, `localVersion`, `syncedAt`.
- `Assignee`: the core `{displayName, accountId}` field on Initiative and Story (spec 006).
- Change detection: `remoteUpdated` (Jira `fields.updated` at the last sync)
  against `localVersion` (the item's version at the last sync).

## Interfaces / Contracts

```text
GET    /api/v1/jira/status                       → {linksEnabled, syncEnabled, host, deployment, projectKey, missing[]}
PUT    /api/v1/jira-links/{collection}/{itemId}  {key} → JiraLinkView
DELETE /api/v1/jira-links/{collection}/{itemId}  → 204
GET    /api/v1/jira-links?key=PROJ-1             → [JiraLinkView]
POST   /api/v1/jira/pull   {key?, dryRun, prefer?}                    → SyncReport
POST   /api/v1/jira/push/{collection}/{itemId} {dryRun, prefer?}      → SyncReport
POST   /api/v1/jira/sync   {dryRun, prefer?, pushNew, initiativeId?}  → SyncReport
```

Errors: an invalid key or missing sync settings give 422; an unknown item gives 404.

## Test Plan

`backend/tests/test_jira.py` (runs the extension app), one test per AC (`_acN`), using `FakeJira` (an
in-memory port with an `updated` counter per issue and failure injection), plus
unit tests for `HttpJira` request building through an `httpx.MockTransport`
(paging for both deployments, auth headers, no token in errors), and
invariant tests that the core app has no Jira route or field and that
`install()` leaves the core routers unmutated.

## Alternatives Considered

- A `jiraKey` field inside the planning JSON. Rejected: it versions immutable
  intent and Epics have no model.
- Fields on the core models plus a `jira_links` collection in `aggregates`
  (first implementation, 2026-12-25). Replaced by the extension design: it
  modified the core models, store, databases and routes.

## Risks & Mitigations

- **A sync blocks the event loop.** Handlers are `async` and call Jira
  synchronously, which keeps store mutations single-threaded (no race with the
  simulation tick's write-through). A large scope pauses ticks while it runs.
  Mitigation: `JIRA_TIMEOUT_SECONDS`, page caps. Revisit with a background job
  if scopes grow.
- **The Cloud paging token can repeat.** The adapter stops on a repeated token
  and caps pages (`MAX_PAGES`).
- **Instance-specific required fields** (screens, Epic Name). Their Jira error
  text is surfaced per item, and the fields are configurable.

## Rollout / Sequencing

Off by default (no `JIRA_BASE_URL`). Links first, then sync, both behind the
same settings. The console UI comes in a later feature (Q-3).
