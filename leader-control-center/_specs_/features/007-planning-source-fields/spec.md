# Feature Specification: 007 — Planning Source Fields

**Feature ID:** `007-planning-source-fields`
**Status:** Implemented
**Created:** 2026-12-25 · **Last Updated:** 2026-12-25

**Amends:** [004-postgres-storage](../004-postgres-storage/spec.md) FR-4 (query
columns on `aggregates`) · [005-jira-links](../005-jira-links/spec.md) FR-10,
FR-15, FR-17, AC-15 (where links live, ids of imported items, sub-tasks) ·
[006-planning-assignee](../006-planning-assignee/spec.md) (assignee on Tasks) ·
[backend/storage.md](../../../backend/storage.md) ·
[api/rest-api.md](../../api/rest-api.md) ·
[domain/domain-model.md](../../domain/domain-model.md)

> **Amended 2026-12-25 by [spec 008](../008-initiative-epic-hierarchy/spec.md):**
> Epics are full planning items with their own `source` (FR-14), a Story's
> parent may be its Initiative (FR-12), and FR-8 and FR-11 follow the new Jira
> mapping. Where the text below differs, spec 008 wins.

## Summary

Items imported from Jira were stored under generated ids, with their Jira
identity in a separate `ext_jira` table. Leaders want one table to query: an
imported item is a normal Initiative, Story or Task, stored under its Jira key,
that says where it came from and when it is expected. Jira sub-tasks become Tasks.

## Goals

- One table (`aggregates`) holds planning items and their tracker link.
- The usual fields can be queried as columns, without reading JSON.
- Jira sub-tasks are imported as Tasks.

## Non-Goals

- Pushing Tasks, or the estimated time of arrival, to Jira (pull only).
- Syncing Jira status (unchanged, spec 005).
- The normalized schema of [data-model.md](../../database/data-model.md).
- Query columns on SQLite: the same values are in its JSON documents.

## User Scenarios

- **Scenario 1 — Query:** As a leader, I select the rows whose `source` is
  `jira` and see title, content, assignee, priority and expected date.
- **Scenario 2 — Same id:** I look up `KAN-3` and get the Story of that Jira issue.
- **Scenario 3 — Sub-tasks:** The sub-tasks of `KAN-3` are the Tasks of that Story.

## Functional Requirements

- **FR-1:** Initiatives, Stories and Tasks MUST carry an optional **source**
  (the tracker they were imported from, `jira`; none when created here) and an
  optional **estimated time of arrival** (a date). Tasks MUST also carry a
  description, an optional priority and an optional assignee.
- **FR-2:** On PostgreSQL, `aggregates` MUST expose the columns `source`,
  `title`, `content`, `assignee`, `priority` and `eta` (FR-13) for
  the collections `initiatives`, `epics`, `stories` and `tasks`. They MUST
  always agree with the stored document, and are empty for other collections.
  `content` is the description; `assignee` is the display name.
- **FR-3:** An item imported from Jira MUST use the Jira issue key as its id.
- **FR-4:** The tracker link and its sync baseline MUST be stored with the
  planning item. No separate table and no `links` collection. Linking still
  does not version the item (spec 005 FR-7).
- **FR-5:** Pull and sync MUST import a Jira sub-task as a Task of its parent's
  Story, importing the parent first when needed. A sub-task whose parent cannot
  be a Story is skipped with the reason.
- **FR-6:** Linked Tasks MUST be updated from Jira like Stories, and MUST NOT be
  pushed to Jira. (Amended 2026-12-27, [spec 012](../012-planning-storage-and-exchange/spec.md) FR-13: an unlinked Task can be
  created there with its Epic; a linked one is still not updated.)
- **FR-7:** Pull MUST copy the Jira due date to the estimated time of arrival.
- **FR-8:** An imported issue without a parent Epic goes under the Initiative
  whose id is its Jira project key when one exists, else under `Misc`.
- **FR-9:** When an unlinked local item already has the id of an issue to
  import, it MUST be skipped with the reason, never overwritten.
- **FR-10:** Data saved before this feature MUST load unchanged.
- **FR-11:** An item with a source but no link (a Jira project's Initiative)
  MUST NOT be pushed to Jira as a new issue, nor become a pushed Story's Epic.

> **Amendment 2026-12-25:** FR-12 to FR-14 and AC-9 to AC-11 added.

- **FR-12:** On PostgreSQL, `aggregates` MUST expose a `parent_id` column with
  the id of the row one level up: a Task's Story, a Story's Epic, an Epic's
  Initiative. It is empty for Initiatives and non-planning rows, and like the
  other columns always agrees with the stored document.
- **FR-13:** The estimated time of arrival MUST be named `eta` in the API, the
  stored document and the query column, each described as "Estimated time of
  arrival". Documents saved under the earlier name
  (`estimated_time_of_arrival`) MUST keep their date.
- **FR-14:** An Epic's `source` MUST be that of its Initiative.

## Key Entities & Concepts

- **Source** — the tracker an item was imported from.
- **External Link** — the tracker key plus the sync baseline, part of the
  stored planning item (was: a separate record, spec 005).

## Constraints & Assumptions

- "Jira id" means the issue key (`KAN-1`), which people see and links use, not
  Jira's internal number (`10010`).
- P2: only Jira pulls and leaders write these planning fields; runtime never does.
- P6: new wire fields are camelCase and mirrored in the frontend types.

## Acceptance Criteria

- [x] AC-1 On PostgreSQL, the columns of an imported Initiative, Story and Task
      match their documents; a non-planning row has them empty (FR-1, FR-2).
- [x] AC-2 A pulled Epic and Story have their Jira key as id, `source: "jira"`
      and the due date as estimated time of arrival (FR-1, FR-3, FR-7).
- [x] AC-3 Pulling a sub-task key imports its parent Story, then a Task under
      it; a sub-task without a usable parent is skipped (FR-5).
- [x] AC-4 A sub-task edited in Jira updates its Task; a Task edited locally is
      not pushed, and pushing a Task is refused (FR-6).
- [x] AC-5 Links and baselines survive a restart in `aggregates`, and no
      `ext_jira` table is created (FR-4).
- [x] AC-6 Documents without the new fields load with empty values (FR-10).
- [x] AC-7 A parentless issue lands under the Initiative named by its project
      key when it exists; that Initiative is not pushed (FR-8, FR-11).
- [x] AC-8 A detached imported Story is not overwritten by the next pull (FR-9).
- [x] AC-9 On PostgreSQL, joining on `parent_id` leads from a Task to its Story,
      Epic and Initiative; it is empty for Initiatives and other rows (FR-12).
- [x] AC-10 Reads return `eta`, a document saved under the earlier name loads
      with its date, and the field and column carry the description (FR-13).
- [x] AC-11 The Epic of an imported Initiative has `source` `jira`; the Epic of
      a local one has none (FR-14).

## Review Checklist

- [x] Every requirement is testable and has an id.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with [`constitution.md`](../../constitution.md).
- [x] Every amended area spec is listed under **Amends**.
