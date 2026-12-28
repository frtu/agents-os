# REST API

The API exposes **business commands** instead of CRUD. The backend translates
these into workflow-engine operations. Contract is published via OpenAPI.

Base path: `/api/v1`

---

## Philosophy

- Commands express intent (`POST /tasks/{id}/start`), not table mutations.
- Queries return projections (read models), never raw aggregates.
- Workflow engines remain hidden behind the backend.

### Rules ([constitution](../constitution.md) P3, P4, P6, P7)

- **One path in.** Every route is a thin call into the application facade
  (`ControlCenter` / its services). Routers never touch `infra/` or `workflow/`
  directly.
- **Spec owns the contract.** A new or changed endpoint is added to this file
  (and to the feature `plan.md` interface table) *before* it is coded; the
  backend `models.py` and frontend `types/domain.ts` change in the same change.
- **OpenAPI is generated, not authored.** FastAPI publishes it at `/api` (JSON:
  `/openapi.json`; `/docs`, `/api/openapi.json` and `/api/v1/openapi.json` redirect); this
  file states intent and rules, OpenAPI states exact shapes.
- **Traceability.** Route handlers for feature endpoints cite the requirement
  they implement (`# spec NNN FR-N`).

---

## Planning

```
POST   /initiatives                 create Initiative { title, description, workflowDefinitionId?, assignee? }
POST   /initiatives/reorder         reorder initiatives { initiativeIds: [...] }
POST   /initiatives/{id}/epics      create Epic
POST   /stories                     create Story { epicId, title, description?, priority?, acceptanceCriteria?, workflowDefinitionId?, templateInput?, assignee? }
POST   /stories/draft               draft Story fields from natural language (LLM-assisted prefill)
POST   /tasks                       create Task (Structured or Goal-Oriented)
PATCH  /stories/{id}                update Story
PATCH  /tasks/{id}                  update Task
POST   /tasks/{id}/ready            mark Task Ready
POST   /tasks/{id}/cancel           cancel Task (planning)
```

Task creation body selects the planning mode:

```jsonc
// Structured
{ "storyId": "...", "name": "...", "planningMode": "Structured",
  "capabilityId": "...", "dependencies": [], "acceptanceCriteria": [] }

// Goal-Oriented (future)
{ "storyId": "...", "name": "...", "planningMode": "GoalOriented",
  "goal": "...", "successCriteria": [] }
```

> **Create Initiative.** `workflowDefinitionId` is optional; when present it links
> the Initiative to a Workflow Definition blueprint (the UI picks it by name).
>
> **Assignee (amended 2026-12-25, [spec 006](../features/006-planning-assignee/spec.md)).**
> Create and update of Initiatives and Stories accept
> `assignee: { displayName, accountId? } | null`, and every read returns it. On
> `PATCH`, an omitted `assignee` is unchanged and `null` unassigns. With the
> Jira extension ([spec 005](../features/005-jira-links/spec.md)), Initiative,
> Story and Task reads also carry the read-only `jiraKey` and `jiraUrl`.

> **Source fields (amended 2026-12-25, [spec 007](../features/007-planning-source-fields/spec.md)).**
> Initiative, Story and Task reads carry the read-only `source` (`"jira"` or
> null), `eta` (estimated time of arrival, `YYYY-MM-DD` or null) and `externalLink`
> (`{ source, key, linkedAt, remoteUpdated?, localVersion?, syncedAt? }` or
> null). Tasks also carry `description`, `priority` and `assignee`. Items
> imported from Jira have the Jira key as `id`; sub-tasks are Tasks.
>
> **Epics (amended 2026-12-25, [spec 008](../features/008-initiative-epic-hierarchy/spec.md)).**
> `GET /initiatives` and `/initiatives/{id}/board` carry `epics`, the
> Initiative's Epics (zero or more). A Story's `epicId` is its Epic or, without
> one, its Initiative; the `epicId` next to `initiative` is the default parent
> for a new Story (the Initiative's id). `POST /stories` accepts either.
>
> **Create Story from template.** When the client sends `workflowDefinitionId`, it
> must also send `templateInput` — the object produced by rendering the
> definition's `input` JSON Schema as a form. The server validates `templateInput`
> against that schema and returns `422` on violation.

---

## Workflow Definitions

Reusable blueprints (authoring-time DSL) that govern how Initiatives and Stories
are created. Unlike the command-oriented Planning/Runtime APIs, definitions are
edited directly (create/modify/delete). They are Portfolio-scoped and *not* the
Temporal Workflow Engine (see
[../workflow-engine/workflow-engine.md](../workflow-engine/workflow-engine.md)).

```
GET    /workflow-definitions              list definitions (id, name, updatedAt)
GET    /workflow-definitions/{id}         full definition (input schema + DSL body)
POST   /workflow-definitions              create { name, input, definition }
PATCH  /workflow-definitions/{id}         update { name?, input?, definition? }
DELETE /workflow-definitions/{id}         delete a definition
```

- `input` is a JSON Schema object; `definition` is the DSL body (string).
- `DELETE` is rejected with `409` if the definition is still referenced by an
  Initiative, Story, or non-archived Schedule (`workflowDefinitionId`); callers
  must detach first.

---

## Activity Definitions

Reusable bash / webhook building blocks for Temporal workflows (UI menu
"Tasks"). Catalog data, edited directly. See
[../execution/activity-definitions.md](../execution/activity-definitions.md).

```
GET    /activity-definitions               list
GET    /activity-definitions/{id}          full definition
POST   /activity-definitions               create
PATCH  /activity-definitions/{id}          update
DELETE /activity-definitions/{id}          delete
POST   /activity-definitions/{id}/render   preview with parameters (no side effects)
POST   /activity-definitions/{id}/test     send a webhook once (Webhook only)
```

---

## Schedules

Time-triggered creation of Stories from a Workflow Definition. See
[../planning/schedules.md](../planning/schedules.md).

```
GET    /schedules?initiativeId=          list (status, spec summary, nextOccurrenceAt, lastRun)
GET    /schedules/{id}                   detail + next 5 occurrences
GET    /schedules/{id}/runs              Schedule Run history (newest first)
POST   /schedules/preview                plain-language sentence + next occurrences
POST   /schedules                        create (confirmed by the leader)
PATCH  /schedules/{id}                   update spec / templateInput / policies
POST   /schedules/{id}/pause
POST   /schedules/{id}/resume
POST   /schedules/{id}/trigger           run one Occurrence now
POST   /schedules/{id}/archive
```

---

## Execution

```
POST   /stories/{id}/start          create + start Story Execution
POST   /tasks/{id}/start            create + start Task Execution
POST   /executions/{id}/cancel      cancel a running execution
POST   /executions/{id}/retry       retry (new execution instance)
```

---

## Decisions

A **decision to make** is an open request for human input on an execution
(surfaced in the UI via the Attention Queue). List the open decisions for an
execution, then apply exactly one action per decision.

```
GET    /executions/{id}/decisions                          open decisions (each with its available actions)
POST   /executions/{id}/decisions/{decisionId}/approve
POST   /executions/{id}/decisions/{decisionId}/reject      { "comment": "..." }
POST   /executions/{id}/decisions/{decisionId}/clarify     { "message": "..." }
POST   /executions/{id}/decisions/{decisionId}/continue
POST   /executions/{id}/decisions/{decisionId}/abort
POST   /executions/{id}/decisions/{decisionId}/retry
POST   /executions/{id}/decisions/{decisionId}/select      { "optionId": "..." }
POST   /executions/{id}/decisions/{decisionId}/custom      { "actionName": "...", ... }
```

- `GET /executions/{id}/decisions` returns each open decision together with the
  set of actions it accepts (its choice enum), so the client renders the right
  controls.
- The action segment is one of the standard decision kinds (`approve`,
  `reject`, `clarify`, `continue`, `abort`, `retry`, `select`) or `custom` with
  an explicit `actionName` for extensible, non-standard actions.
- Each action resolves the decision via a workflow signal and records an
  immutable Decision.

---

## Runtime Queries

```
GET    /initiatives                 list initiative summaries (order + counts)
GET    /initiatives/{id}/board      per-initiative Kanban view
GET    /stories?initiativeId=&epicId=   board cards of all Initiatives, or of one
GET    /epics?initiativeId=         Epics
GET    /tasks?storyId=&initiativeId=&epicId=   Tasks of the boards' Stories
GET    /artifacts?storyId=          all Artifacts, newest first
GET    /decisions?storyId=          all recorded Decisions, newest first
GET    /workspaces                  names `?workspace=` accepts [{ name, type: folder | product }]
GET    /executions?storyId=&status= list executions, newest first
GET    /executions/{id}             execution detail + live status
GET    /executions/{id}/timeline    append-only timeline
GET    /stories/{id}/artifacts      artifacts (latest versions)
GET    /artifacts/{id}              artifact detail + versions
GET    /attention                   Attention Queue (cross-initiative)
```

> **Terminology.** `Execution` is the API/runtime term; the UI labels it a
> **Story**. `GET /executions` returns all executions, and an execution's
> timeline and decisions live under `/executions/{id}`.

> **Board.** `GET /initiatives` returns lightweight summaries — each carries the
> `Initiative` (including its `order`), its `epicId`, a `storyCount`, and the
> `openHumanRequests` count — so the board list renders (and shows badges) with
> every initiative collapsed by default. Unfolding an initiative loads its Kanban
> columns on demand via `GET /initiatives/{id}/board`. Initiatives are returned
> in ascending `order`; drag-to-reorder persists the new order atomically via
> `POST /initiatives/reorder` (`{ initiativeIds: [...] }`, order = list index).

> **Story list (amended 2026-12-27, [spec 010](../features/010-story-list-and-extension-start/spec.md)).**
> `GET /stories` returns the boards' cards as one flat list (`{ story, column,
> execution, openHumanRequests }`), in Initiative order, then column, then priority.
> `initiativeId` (synonym: `initiative`) limits it to one Initiative; unknown → `404`.
> With the Jira extension the Stories carry `jiraKey` / `jiraUrl`; with the Obsidian
> extension `?workspace=` applies.

> **Progress and priority (amended 2026-12-27, [spec 012](../features/012-planning-storage-and-exchange/spec.md)).**
> Initiatives, Epics, Stories and Tasks carry `progress` (read-only: `Idea`, `NotStarted`,
> `Blocked`, `InProgress`, `Staging`, `DevDone`, `Paused`, `InReview`, `Releasing`, `Approved`,
> or `null`). It gives a Story without an execution its column. `priority` is `P0` (highest)
> to `P4`, `P2` by default on Stories; anything else is `422`. An unknown `epicId` is `404`.

> **Workspace (amended 2026-12-27, [spec 011](../features/011-product-workspaces/spec.md)).**
> Planning items carry `products: string[]`, accepted on create and update (omitted =
> unchanged, `null` = cleared). Every route under `/api/v1` takes `?workspace=NAME`: the
> notes folder of that name (Obsidian extension), else the items of that product,
> ignoring case. It narrows the planning lists, `/attention`, `/executions`,
> `/artifacts`, `/decisions` and `/schedules`; an item without products belongs to its
> parent's. Creating in a product workspace records the product. An unknown name is
> `404`. Catalog, definitions, notifications and reads by id are not narrowed.

> **Create Story.** The Todo column of each board ends with an add-story card (a
> centered `+`) that opens a right-hand drawer scoped to that initiative's epic.
> The drawer has a form on top (title `*` required; description, priority, and
> acceptance criteria optional) and a chat box at the bottom. Typing intent into
> the chat and pressing Send calls `POST /stories/draft` (`{ initiativeId,
> message }`), which returns prefilled fields (`{ title, description, priority,
> acceptanceCriteria }`) the user can review and edit. This is an LLM-assisted
> step; until an LLM provider is wired it is served by a deterministic heuristic
> stub. Pressing Create submits `POST /stories`, which creates the Story with
> planning status `Draft` (landing it in the Todo column) and returns it.

---

## Jira links & sync (spec 005)

Amended 2026-12-25 by [005-jira-links](../features/005-jira-links/spec.md).
Served only by the **Jira extension** app (`app.extensions.jira.main:app`).
That app also serves the planning routes `GET/POST /initiatives`,
`PATCH /initiatives/{id}`, `/initiatives/reorder`, `/initiatives/{id}/delete`,
`/initiatives/{id}/board`, `POST /stories`, `PATCH /stories/{id}` and
`/stories/{id}/tasks` with extended response models (`jiraKey`, `jiraUrl`;
the bodies, including `assignee`, are the core ones). The core app's contract is unchanged. Links need only `JIRA_BASE_URL`; pull, push and sync also need the
and credentials (FR-14, FR-20), otherwise they return `422` naming the missing
settings; import needs neither (FR-24), and the project key is optional (FR-25). `{collection}` is `initiatives`, `epics`,
`stories` or `tasks`.

```
GET    /jira/status                       links/sync enabled, host, deployment, projectKey, missing settings (never credentials)
GET    /jira-links?key=PROJ-1             items a key is attached to [{collection, itemId, title, key, url}]
GET    /jira/export?epicId=&projectKey=   the Epic's items without a key, as issues to create, parents first -> JiraExport
PUT    /jira-links/{collection}/{itemId}  attach or replace { key }, on a note too; 422 invalid key, 404 unknown item
DELETE /jira-links/{collection}/{itemId}  detach (idempotent, 204)
POST   /jira/import                       { issues: [Jira REST issues], product?, dryRun?, prefer? } reconcile issues the caller read -> SyncReport
POST   /jira/pull                         { key?, projectKey?, epic?, sprint?, updatedSince?, updatedUntil?, product?, dryRun?, prefer? } import one issue or the JQL scope -> SyncReport
GET    /jira/jql?projectKey&epic&sprint&updatedSince&updatedUntil   the JQL a pull with these filters runs, Jira not called -> { jql }
POST   /jira/push/{collection}/{itemId}   { dryRun?, prefer?, children? } create or update the issue of an Epic or Story; `children` (Epic): create all its unlinked items -> SyncReport
POST   /jira/sync                         { direction?: pull|push|both, dryRun?, prefer?: local|remote, pushNew?, initiativeId?, projectKey?, epic?, sprint?, updatedSince?, updatedUntil?, product? } -> SyncReport
```

Filters (spec 013): `epic` (a key: the Epic, its children, their sub-tasks), `sprint`
(`open`, `future`, `closed`, an id or a name), `updatedSince` / `updatedUntil` (`YYYY-MM-DD`
or `-N` with `m`, `h`, `d`, `w`; the until day is included). They AND with `projectKey`,
else the configured scope; a bad value is `422`. A filtered run reconciles only the issues
its search returned; linked issues a run still needs are read 100 at a time (`key in`).
A Story carries `sprint` (its current Jira sprint's name), pulled only.

`JiraExport = { epicId, projectKey, items: [{ collection, itemId, kind, issueTypes, subtask,
parentItemId, parentKey, summary, description, assignee, dueDate, priority, progress,
statusWillDiffer }], skipped }`. `issueTypes` are the names to try, best first.

Import, pull and sync write to `LCC_STORAGE`; push, export and links work on the side that
holds the item. A status is only read from Jira.

`SyncReport = { direction, dryRun, items: [{collection, itemId, key, title, action, detail}], counts }`,
with `action` one of `created-local`, `updated-local`, `created-remote`,
`updated-remote`, `unchanged`, `conflict`, `skipped` or `error`. A Jira failure
on one item is an `error` line carrying Jira's message. A run that cannot reach
Jira at all is `502` (P9).

---

## Obsidian workspaces (spec 009)

Amended 2026-12-27 by [009-obsidian-workspaces](../features/009-obsidian-workspaces/spec.md).
Served only by the **Obsidian extension** app (`app.extensions.obsidian.main:app`).
There, the planning routes above keep their paths, bodies and responses, but work
on notes through the `project-management` skill. The default workspace is
`OBSIDIAN_WORKSPACE_DEFAULT`; `?workspace=` names another folder, or a product.

With `app.extensions.together.main:app` both extensions run
([spec 010](../features/010-story-list-and-extension-start/spec.md) FR-8): the first one
named in `LCC_EXTENSION` is the primary. Lists hold its items first; an issue on both
sides appears once, as the primary's; a command goes to the side that holds the item.

```
GET    /obsidian/status                    enabled, missing settings, default workspace, workspaces, operations
GET    /obsidian/{collection}?parentId=    initiatives | epics | stories | tasks, optionally of one parent
GET    /obsidian/{collection}/{id}         one item; the id is the note's name
POST   /obsidian/epics                     { initiativeId, title, description?, priority?, assignee?, eta?, products? } -> Epic
POST   /obsidian/tasks                     { storyId, name, description?, priority?, assignee?, eta?, products? } -> Task
PATCH  /obsidian/epics/{id} · /obsidian/tasks/{id}   { description?, priority?, assignee?, eta? } omitted = unchanged, null = cleared
DELETE /obsidian/epics/{id} · /obsidian/tasks/{id}   soft delete (204): the note gets `Deleted: true`
```

The assignee is the note's `Owner`: only `displayName` is kept, `accountId` always
reads back `null` (also on the core Initiative and Story routes). When the workspace
has a page for that member, the note links to it; `displayName` is the link's label.

A soft-deleted item is `404` and absent from every list; its children are kept.

`501` (title `Not Available`) answers what the skill does not have: rename,
reorder, draft, start, and a create or update carrying a value the skill cannot
record (the `detail` names the fields). Other errors:
`404` unknown workspace, item or parent · `409` name already used · `422` missing
setting or refused by the skill · `502` the skill could not run.

---

## Catalog

```
GET    /capabilities                Capability Catalog
GET    /capabilities/{id}
GET    /providers                   configured Providers
```

---

## Notifications

A Notification is created when a decision is made; it carries the decision
reference (ids, choices, links) and has its own lifecycle.

```
GET    /notifications               open notifications, ordered by status (UNREAD, then READ, then ACKED), each ascending by time
POST   /notifications/{id}/open     UNREAD -> READ
POST   /notifications/{id}/ack      READ   -> ACKED
POST   /notifications/{id}/close    ACKED  -> CLOSED
```

Status lifecycle:

```
UNREAD --open--> READ --ack--> ACKED --close--> CLOSED
```

- `UNREAD`, `READ`, `ACKED` are open states; `CLOSED` is terminal (the
  referenced action is complete).
- `GET /notifications` returns only open notifications (excludes `CLOSED`).

---

## Conventions

### Resource envelope
Every resource exposes:
```
id · version · createdAt · updatedAt
```

### Optimistic locking
Mutating requests send `If-Match: <version>`; a stale version returns `409
Conflict`. See [../backend/services-and-commands.md](../backend/services-and-commands.md).

### Idempotency
Start/Retry accept an `Idempotency-Key` header.

### Errors
Problem+JSON style: `{ type, title, status, detail, instance }`.

### Status codes
`200` ok · `201` created · `202` accepted (async execution) · `400` validation ·
`401/403` auth · `404` not found · `409` conflict · `422` invariant violation ·
`501` not available (Obsidian extension) · `502` upstream failure (extensions) ·
`503` not ready (readiness probe; engine unavailable).

### Operational probes

Outside the business base path and the frontend contract
([feature 003](../features/003-runtime-health-and-local-bind/spec.md)):

| Method | Path | Returns |
| ------ | ---- | ------- |
| `GET` | `/health` | `200 {"status":"ok"}` — liveness, no dependency checks |
| `GET` | `/ready` | `200 {"status":"ready","checks":[…]}` · `503 {"status":"not_ready","checks":[…]}` — each check `{name, status: ok\|fail, detail}` |

---

## Realtime

Live updates are delivered over WebSocket (see [realtime.md](./realtime.md)); the
REST API is for commands and initial/loading queries.

---

## Acceptance Criteria

- AC-1: Every route is reachable only through the application facade; `app/api/`
  imports neither `app.infra` nor `app.workflow` (`test_constitution.py`).
- AC-2: Every response body is camelCase and every resource carries the envelope
  `id · version · createdAt · updatedAt` (`test_smoke.py`).
- AC-3: Every error is Problem+JSON with the status codes above and a `detail`
  that states the actual cause (P9) (`test_smoke.py`).
- AC-4: No response exposes a workflow-engine concept (WorkflowId, RunId,
  Activity, task queue) (P4).
- AC-5: State changes happen only through commands; queries never mutate.
- AC-6: Each endpoint listed here has at least one API-level test.

