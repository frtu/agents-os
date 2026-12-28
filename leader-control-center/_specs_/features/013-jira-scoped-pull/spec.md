# Feature Specification: 013 — Jira Scoped Pull & Sprint

**Feature ID:** `013-jira-scoped-pull`
**Status:** Implemented
**Created:** 2026-12-28 · **Last Updated:** 2026-12-28

**Amends:** [api/rest-api.md](../../api/rest-api.md) (`/jira/pull`, `/jira/sync`,
`/jira/jql`, Story `sprint`) · [005](../005-jira-links/spec.md) (FR-15, FR-17, FR-25) ·
[009](../009-obsidian-workspaces/spec.md) (FR-8: `Sprint` on notes) ·
[012](../012-planning-storage-and-exchange/spec.md) (FR-7).

## Summary

Pulling a whole Jira project can take longer than the five minutes a caller waits. A pull
can now be narrowed to an Epic, a Sprint or a time frame, in a project given per call, so
the work comes in slices; the issues it still needs are read in bulk rather than one call
each. The sprint of each Story is kept, in the database and in its note.

## Goals

- A pull or sync never has to read more than the slice the leader names.
- No issue is read from Jira one at a time when a bulk search can return it.
- The leader sees, on each Story, the sprint it is planned in.

## Non-Goals

- Writing a sprint to Jira, or creating sprints.
- Keeping the history of the sprints a Story went through: only the current one.
- Sprints on Epics and Tasks.

## User Scenarios

- **Scenario 1 — This sprint only:** When I pull with `sprint: "open"`, only the issues of
  the open sprints are read and reconciled, and the call returns in seconds.
- **Scenario 2 — What changed lately:** When I pull with `updatedSince: "-7d"`, only the
  issues changed in the last week are read.
- **Scenario 3 — One Epic:** When I pull with `epic: "PROJ-1"`, I get the Epic, its Stories
  and their sub-tasks.
- **Scenario 4 — Sprint on my notes:** When a Story imported from Jira is in a sprint, its
  note shows `Sprint: Sprint 12`, and the dashboard lists it.
- **Scenario 5 — An agent slices the import:** The `jira-sync` skill asks the API for the
  JQL of a slice and reads Jira itself, one slice at a time.

## Functional Requirements

- **FR-1 (filters):** `POST /jira/pull` (without `key`) and `POST /jira/sync` MUST accept,
  besides `projectKey`, the filters `epic` (an Epic key), `sprint` and `updatedSince` /
  `updatedUntil`. Given filters MUST all apply (AND), with the project key or, without one,
  the configured scope. With only filters, the configured scope is optional.
- **FR-2 (sprint value):** `sprint` MUST be `open` (open sprints), `future`, `closed`, a
  sprint id (digits) or a sprint name. Anything else is refused (`422`), naming the value.
- **FR-3 (time frame):** `updatedSince` / `updatedUntil` MUST be a date `YYYY-MM-DD` or a
  relative period `-N` followed by `m`, `h`, `d` or `w`. `updatedUntil` includes its day.
  Anything else is refused (`422`).
- **FR-4 (epic):** The `epic` filter MUST cover the Epic, its child issues (`parent`, or the
  configured Epic Link field) and, in a second bulk search, the sub-tasks of those children.
- **FR-5 (JQL):** `GET /jira/jql` MUST return the JQL a pull with the same query
  parameters would run, as `{jql}`, without calling Jira and with only `JIRA_BASE_URL` set.
  A configured `JIRA_JQL` with an `ORDER BY` keeps it at the end.
- **FR-6 (narrow run):** A run with `epic`, `sprint` or a time frame MUST reconcile only the
  issues the search returned: linked items whose issue was not returned are left alone and
  are not read from Jira.
- **FR-7 (bulk read):** Linked issues that a run needs and the search did not return MUST be
  read by bulk searches (`key in (…)`, at most 100 keys each). Only when a bulk search fails
  (e.g. an issue was deleted) MUST that batch be read one issue at a time.
- **FR-8 (workspace):** Every call above MUST honour `?workspace=NAME` (spec 011) for where
  imported items go, as any other call.
- **FR-9 (sprint field):** The sprint MUST be read from `JIRA_SPRINT_FIELD` when set, else
  from the field Jira declares as its sprint field (looked up once per run), else from a
  field whose value has the shape of a sprint. The current sprint is the active one, else
  the last listed. No sprint field found: no sprint, and the pull goes on.
- **FR-10 (Story sprint):** A Story MUST expose an optional `sprint` (the sprint's name),
  set on import and updated on pull; it is never pushed. A Story with no sprint whose issue
  has one MUST get it on the next pull even when Jira has not changed since the last sync.
- **FR-11 (notes):** A Story or Bug note MUST carry a `Sprint` property, written on creation
  and changed on pull through the `project-management` skill (0.11.0 or later). The
  dashboard's Stories views MUST show it. A Sprint change alone MUST NOT be seen as a local
  change of the note.

## Acceptance Criteria

- **AC-1:** Given a pull with `projectKey: "PROJ"`, `sprint: "open"`, when it runs, then the
  JQL is `project = "PROJ" AND sprint in openSprints()`. (FR-1, FR-2)
- **AC-2:** Given `sprint: "42"`, `"Sprint 12"`, `"future"` or `"closed"`, then the clause is
  `sprint = 42`, `sprint = "Sprint 12"`, `sprint in futureSprints()`, `sprint in
  closedSprints()`; `sprint: ""` adds none; a value with a newline is `422`. (FR-2)
- **AC-3:** Given `updatedSince: "-7d"`, `updatedUntil: "2026-12-20"`, then the clauses are
  `updated >= -7d AND updated <= "2026-12-20 23:59"`; `updatedSince: "last week"` is `422`.
  (FR-3)
- **AC-4:** Given `epic: "PROJ-1"`, when pulled, then the Epic, its Story and the Story's
  sub-task are imported, the sub-task found by a second search `parent in (PROJ-2)`. (FR-4)
- **AC-5:** Given `JIRA_JQL="project = X ORDER BY rank"` and `sprint: "open"`, `GET
  /jira/jql?sprint=open` returns `(project = X) AND sprint in openSprints() ORDER BY rank`
  and calls nothing. (FR-5)
- **AC-6:** Given two linked stories and a sprint pull returning one of them, then only that
  one is reconciled and the other is neither reported nor read. (FR-6)
- **AC-7:** Given three linked stories not returned by an unfiltered search, when synced,
  then they are read by one `key in (…)` search and by no single-issue read; when that
  search fails, each is read alone. (FR-7)
- **AC-8:** Given a Cloud issue whose sprint field holds a closed and an active sprint, or a
  Server issue holding sprint strings, then its sprint is the active one's name; given
  `JIRA_SPRINT_FIELD` unset, the adapter asks Jira for its sprint field once and asks
  searches for it. (FR-9)
- **AC-9:** Given an imported Story with no sprint and an unchanged issue now in `Sprint 3`,
  when pulled, then the Story's `sprint` is `Sprint 3` (`updated-local`, `fields: sprint`).
  (FR-10)
- **AC-10:** Given notes as storage, when a Story in `Sprint 3` is imported, then its note has
  `Sprint: "Sprint 3"`; when the sprint changes in Jira and is pulled, the note changes, and
  the next sync reports it `unchanged`. (FR-11)
- **AC-11:** Given the skill, a story or bug page has a `Sprint` property, settable with
  `--with` and `--set`; the dashboard and embed bases list it in their Stories views. (FR-11)
