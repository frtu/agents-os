# jira-sync: calls and mappings

## Fields to ask Jira for

`summary, description, issuetype, parent, assignee, priority, updated, duedate, project, status`
and the **sprint field**: its id is site-specific (`customfield_10020` on most Cloud sites).
Find it once: read one issue of a sprint with all its fields and take the field whose value
lists objects with `name` and `state` (Server: strings with `…sprint.Sprint@…[…]`). The
import reads the sprint from whichever field has that shape; the story gets the active
sprint's name, else the last listed.

Each issue goes to the API as Jira returns it: `{"key": "PROJ-7", "fields": {…}}`. `summary`,
`issuetype` and `updated` are required. Ask for the description as plain text or Markdown when
the tool offers it. If a tool wraps the list (`{"issues": {"nodes": […]}}`), send the inner list.

`updated` must stay exactly as read: it is what detects the next change.

## Calls

```bash
API=http://127.0.0.1:8010/api/v1
curl -sS "$API/jira/status"
curl -sS "$API/jira/jql?projectKey=PROJ&sprint=open"          # the JQL of a slice
curl -sS -X POST "$API/jira/pull" -H 'Content-Type: application/json' \
     -d '{"projectKey":"PROJ","updatedSince":"-7d","dryRun":true}'  # with a service token
curl -sS -X POST "$API/jira/import" -H 'Content-Type: application/json' --data @issues.json
curl -sS "$API/jira/export?epicId=ID&projectKey=PROJ"
curl -sS -X PUT "$API/jira-links/stories/ID" -H 'Content-Type: application/json' -d '{"key":"PROJ-7"}'
```

| Call | Body or query | Needs |
| --- | --- | --- |
| `POST /jira/import` | `issues`, `product?`, `dryRun?`, `prefer?` (`local`, `remote`) | `JIRA_BASE_URL` |
| `GET /jira/export` | `epicId`, `projectKey?` | `JIRA_BASE_URL` |
| `PUT`, `DELETE /jira-links/{collection}/{id}` | `{key}` | `JIRA_BASE_URL` |
| `GET /jira/jql` | `projectKey?`, `epic?`, `sprint?`, `updatedSince?`, `updatedUntil?` | `JIRA_BASE_URL` |
| `POST /jira/pull` | `key?` or `projectKey?`, `epic?`, `sprint?`, `updatedSince?`, `updatedUntil?`, `dryRun?`, `prefer?` | a Jira token |
| `POST /jira/push/epics/{id}` | `children: true`, `dryRun?` | a Jira token |

`collection`: `initiatives`, `epics`, `stories`, `tasks`. An error is JSON with a `detail`.

## Where imported items go

`LCC_STORAGE` of the service: `core` (its database) or `obsidian` (notes, each in its epic's
folder). Default: the first of `LCC_EXTENSION`. Items are matched by key, never by title.
A story keeps its sprint: `sprint` in the database, `Sprint` on its note (pulled only, never
sent to Jira). Add `?workspace=NAME` to say which notes folder or product receives them.

## Kinds

| Control Center | From Jira | Created in Jira as |
| --- | --- | --- |
| Initiative | the project | never |
| Epic | Epic | Epic |
| Story | Story, Feature, Task, Bug, any other | `Story`, else `Feature`; a bug note: `Bug` first |
| Task | Sub-task | sub-task; `Task` when it has no parent story |

## Statuses and priorities

| Jira | Control Center `progress` | Column |
| --- | --- | --- |
| Idea, Draft | `Idea` | Todo |
| Backlog, To Do, Open | `NotStarted` | Ready |
| In Progress | `InProgress` | Running |
| Dev Done · Test, QA · Ready for Release | `DevDone` · `Staging` · `Releasing` | Running |
| In Review · Blocked · On Hold | `InReview` · `Blocked` · `Paused` | Blocked |
| Done, Closed, Resolved | `Approved` | Completed |

Translations and the full list are in `backend/app/extensions/jira/mapping.json`; an unknown
name falls back to its category. Priorities: Highest … Lowest are `P0` … `P4`.
