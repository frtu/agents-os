# Usage — `lcc_query.py`

Read-only query runner over the Leader Control Center REST API (`/api/v1`). Stdlib only:
no venv, no install. Every call is an HTTP `GET`; nothing is ever changed.

```bash
python3 <skills-dir>/management/scripts/lcc_query.py [--url URL] [--fields a,b] [--limit N] \
        <concept> [ID] [key=VALUE ...]
```

| Option | Meaning |
| --- | --- |
| `--url URL` | API base URL. Default: `$LCC_API_URL`, else `http://127.0.0.1:8010` |
| `--fields a,b.c` | Keep only these fields (dotted paths reach nested ones) |
| `--limit N` | Keep the first N items of a list |
| `--timeout S` | HTTP timeout in seconds (default 15) |
| `key=VALUE` | On a list: keep items whose field equals VALUE (see *Filters*) |

## Concepts

Planning is **Portfolio → Initiative → Epic → Story → Task**. The API has no portfolio route
and no epic route: the runner reads the `epics` list of each Initiative (zero or more). A Story's
`epicId` is its Epic or, without one, its Initiative (spec 008).

| Concept | ID | API call(s) | Returns |
| --- | --- | --- | --- |
| `initiatives` | — | `GET /initiatives` | `[{initiative, epicId, epics, storyCount, openHumanRequests}]` |
| `initiative` | initiative id | `GET /initiatives/{id}/board` | the initiative + `epics` (ids), `storyCount`, `storiesByColumn` |
| `board` | initiative id | `GET /initiatives/{id}/board` | raw board: `columns` → story cards |
| `epics` | — | `GET /initiatives` | `[{id, title, initiativeId, initiativeTitle, status, progress, priority, assignee, source, eta}]` |
| `epic` | epic id | initiatives + that board | the epic + `storyCount`, `stories` (id, title, status, column, priority) |
| `stories` | — (`initiative=ID` narrows) | every board | `[story + column, initiativeId, openHumanRequests, execution]` |
| `story` | story id (`initiative=ID` speeds up) | boards + `GET /stories/{id}/tasks` | one story row + `tasks` |
| `tasks` | story id | `GET /stories/{id}/tasks` | the story's tasks |
| `epic-tasks` | epic id | `GET /tasks?epicId=` | tasks of all the epic's stories |
| `artifacts` | story id | `GET /stories/{id}/artifacts` | the story's artifacts |
| `artifact` | artifact id | `GET /artifacts/{id}` | one artifact |
| `workspaces` | — | `GET /workspaces` | `[{name, type: folder \| product}]` |
| `executions` | `story=ID`, `status=…` | `GET /executions` | story executions, newest first |
| `execution` | execution id | `GET /executions/{id}` | story execution + task executions |
| `timeline` | execution id | `GET /executions/{id}/timeline` | timeline events |
| `decisions` | execution id | `GET /executions/{id}/decisions` | open human requests of that execution |
| `decision-history` | execution id | `GET /executions/{id}/decisions/history` | decisions taken |
| `attention` | — | `GET /attention` | the Attention Queue (all open human requests) |
| `notifications` | — | `GET /notifications` | notifications |
| `schedules` | — (`initiative=ID`, `archived=true`) | `GET /schedules` | schedules |
| `schedule` / `schedule-runs` | schedule id | `GET /schedules/{id}[/runs]` | one schedule / its runs |
| `workflows` / `workflow` | — / id | `GET /workflow-definitions[/{id}]` | workflow definitions |
| `activities` / `activity` | — / id | `GET /activity-definitions[/{id}]` | activity definitions |
| `capabilities`, `providers` | — | `GET /capabilities`, `GET /providers` | the catalog |
| `jira-export` | epic id (`project=KEY`) | `GET /jira/export` | the epic's items without a Jira issue, parents first |
| `jira` | — | `GET /jira/status` | Jira links/sync enabled, host, project, missing settings (never credentials) |
| `jira-links` | Jira key | `GET /jira-links?key=KEY` | the items linked to that key `[{collection, itemId, title, key, url}]` |
| `health`, `ready` | — | `GET /health`, `GET /ready` | liveness / readiness (outside `/api/v1`) |
| `get` | path | `GET /api/v1{path}` | escape hatch for any other read route |

Aliases: `human-requests` → `attention`, `decision` → `decisions`,
`workflow-definitions` → `workflows`, `activity-definitions` → `activities`,
`runs` → `schedule-runs`, `initiative-board` → `board`.

The wire format is camelCase (`epicId`, `storyId`, `openHumanRequests`): use those names in
filters and `--fields`.

`workspace=NAME` on any concept is sent to the service, which limits the answer to that
notes folder or product (spec 011); an unknown name is `not_found`. Initiatives, epics, stories
and tasks carry `products`.

Initiatives, epics, stories and tasks carry `jiraKey` and `jiraUrl` (spec 005; null when
unlinked, and `jiraUrl` is also null when `JIRA_BASE_URL` is unset). Initiatives, epics and
stories also carry `assignee` (`{displayName, accountId}`): filter on `jiraKey=PROJ-7` or
`assignee.displayName=*alice*`.

## Filters

- `column=Blocked`: equality, case-insensitive.
- `execution.status=Failed`: dotted path into a nested object.
- `title=*report*`: substring when VALUE is wrapped in `*`.
- `execution=null`: matches a missing or null field.
- A list field matches when any of its values matches (`actions=Approve`).
- Several filters are ANDed. Filters apply to lists only; on a single object they exit 2.
- `initiative=ID` (on `stories`, `story`, `schedules`) and `archived=true` (on `schedules`)
  are passed to the API, not used as filters.

Board columns: `Todo`, `Ready`, `Running`, `Blocked`, `Completed`.

## Ids and note names

Ids are opaque: pass them as given, never parse them. On an Obsidian-backed
portfolio (spec 009) an id is the planning note's name, and the
`project-management` skill's placement convention names notes `{kind}-{slug}`:

| Item | id shape | Parent fallback |
| --- | --- | --- |
| Initiative | `initiative-{slug}` | — (top level) |
| Epic | `epic-{slug}` | its Initiative |
| Story / Bug | `story-{slug}` / `bug-{slug}` | its Epic, else its Initiative |
| Task | `task-{slug}` | its Story or Bug |

The parent column mirrors the note properties (`Parent`, else `Project`) and
the API's mapping: a Story's `epicId` is its Epic or, without one, its
Initiative. A `{kind}-` prefixed id is already the id — `$Q epic epic-onboarding`
works as is; only bare titles need resolving.

## Output and exit codes

stdout is always JSON: `{"ok": true, "data": …, "count": N}` (`count` on lists only), or
`{"ok": false, "status": <http|null>, "error": <code>, "message": …}`.

| Exit | `error` | Meaning |
| --- | --- | --- |
| 0 | — | OK |
| 1 | `not_found` / `refused` | Unknown id (404), or the API refused the request (other 4xx) |
| 2 | `bad_arguments` | Unknown concept, missing or extra ID, filter on a single object |
| 3 | `service_unreachable` | Nothing answers at the base URL |
| 4 | `server_error` | The API failed (5xx); `message` carries its `detail` |

## Examples

```bash
Q="python3 <skills-dir>/management/scripts/lcc_query.py"
$Q epics --fields id,title,initiativeTitle
$Q stories column=Blocked --fields id,title,execution.status
$Q stories initiative=ini_garden title=*seed*
$Q story st_plan                      # story + column + execution + tasks
$Q attention --fields storyTitle,type,prompt,priority
$Q timeline ex_1 --limit 5
$Q schedules initiative=ini_garden archived=true
$Q get /initiatives/ini_garden/board
$Q stories jiraKey=PROJ-7 --fields id,title,jiraUrl
$Q jira-links PROJ-7                  # which item is PROJ-7?
$Q jira                               # is Jira sync configured?
```

## Tests

```bash
python3 -m unittest <skills-dir>/management/scripts/test_lcc_query.py   # offline, fake API
```
