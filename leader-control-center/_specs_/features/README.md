# Feature Specs

Feature folders are the **buildable layer** of the spec-kit (GitHub Spec-Kit
standard: constitution → spec → plan → tasks). Each feature refines the area
specs (`overview/`, `domain/`, `planning/`, `execution/`, `api/`, …) it touches;
where a feature and an area spec disagree, the **later feature wins** and the
area spec carries an in-place amendment note pointing to the feature.

```text
_specs_/features/
└── NNN-short-name/
    ├── spec.md    # what & why — FR-N, User Scenarios, AC-N   (from _templates/spec-template.md)
    ├── plan.md    # how — Constitution Check, contracts, test plan (from _templates/plan-template.md)
    └── tasks.md   # ordered build steps tied to FR/AC          (from _templates/tasks-template.md)
```

## Rules

- **Numbering:** three digits, monotonically increasing, never reused
  (`001-…`, `002-…`). The short name is kebab-case.
- **Scope decides the files:** a small behavioural fix may need only `spec.md`;
  anything spanning backend + frontend or adding endpoints gets all three.
- **Ids are stable:** FR/AC numbers are never renumbered. A dropped requirement
  is marked `~~FR-4~~ (removed YYYY-MM-DD: reason)`; an amendment appends new ids
  (FR-15, AC-9…) with a dated note.
- **Citations:** code comments cite `spec NNN FR-N`; tests cite `spec NNN AC-N`
  in a comment and end their name with the id (`test_…_ac3`). Area-spec
  requirements are cited by path (`spec planning/schedules D4`).
- **Amends:** every area spec the feature changes is listed at the top of
  `spec.md`, and updated in the same change.

## Index

| Feature | Status | Summary |
| ------- | ------ | ------- |
| [001-api-console](./001-api-console/spec.md) | Draft | Developer API Console: endpoint explorer, scenarios, realtime log. |
| [002-backend-console](./002-backend-console/spec.md) | Draft | Read-only Gradio console at `/ui`: Board, Definitions, Executions. |
| [003-runtime-health-and-local-bind](./003-runtime-health-and-local-bind/spec.md) | Implemented | `/health` + `/ready` probes; loopback bind by default; `start.sh status` probes liveness. |
| [004-postgres-storage](./004-postgres-storage/spec.md) | Approved | PostgreSQL store behind the same seam when `DATABASE_URL` is set; versioned migrations applied by `start.sh`. |
| [005-jira-links](./005-jira-links/spec.md) | Implemented | Jira key per Initiative/Epic/Story/Task, link `{JIRA_BASE_URL}/browse/{KEY}`; two-way sync (pull, push, sync with conflicts, dry run); assignee on Initiatives and Stories. |
| [006-planning-assignee](./006-planning-assignee/spec.md) | Implemented | Optional assignee `{displayName, accountId}` on Initiatives and Stories, in the core model and API. |
| [007-planning-source-fields](./007-planning-source-fields/spec.md) | Implemented | Source, estimated time of arrival and tracker link stored on planning items; query columns on `aggregates` (PostgreSQL); Jira keys as ids; Jira sub-tasks as Tasks. |
| [008-initiative-epic-hierarchy](./008-initiative-epic-hierarchy/spec.md) | Implemented | An Initiative holds zero or more Epics; a Story's parent is an Epic or its Initiative; Jira project → Initiative, Jira Epic → Epic; parent moves pulled. |
| [009-obsidian-workspaces](./009-obsidian-workspaces/spec.md) | Implemented | Planning on Obsidian workspaces through the `project-management` skill: create, retrieve, modify, soft delete (`Deleted: true`); what the skill lacks (rename, start…) is Not available. |
| [010-story-list-and-extension-start](./010-story-list-and-extension-start/spec.md) | Implemented | Lists of Stories, Epics, Tasks, Executions, Artifacts, Decisions; `start.sh --extension jira\|obsidian\|jira,obsidian`; Jira and Obsidian together; usual API docs addresses redirect. |
| [011-product-workspaces](./011-product-workspaces/spec.md) | Implemented | `products` on planning items (`Product` on notes), recorded on import; `?workspace=` narrows every list to a notes folder or a product. |
| [012-planning-storage-and-exchange](./012-planning-storage-and-exchange/spec.md) | Implemented | `LCC_STORAGE` sends imports to the database or to notes; progress and `P0`…`P4` on one vocabulary; export of an Epic to Jira. |
| [013-jira-scoped-pull](./013-jira-scoped-pull/spec.md) | Implemented | Pull and sync narrowed to an Epic, a Sprint or a time frame (`GET /jira/jql` for agents); linked issues read in bulk; Story `sprint`, `Sprint` on notes. |

## Before this model (area specs only)

These capabilities were specified directly in area specs, before feature folders
existed. They stay authoritative there; new changes to them start a feature
folder that amends the area spec.

| Capability | Spec | Tests |
| ---------- | ---- | ----- |
| Schedules (time-triggered Stories) | [planning/schedules.md](../planning/schedules.md) | `backend/tests/test_schedules.py` |
| Activity Definitions (UI "Tasks") | [execution/activity-definitions.md](../execution/activity-definitions.md) | `backend/tests/test_activity_definitions.py` |
| Planning / board / decisions / catalog MVP | [api/rest-api.md](../api/rest-api.md) | `backend/tests/test_smoke.py` |
