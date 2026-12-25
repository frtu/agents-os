# Feature Specification: 006 — Planning Assignee

**Feature ID:** `006-planning-assignee`
**Status:** Implemented
**Created:** 2026-12-25 · **Last Updated:** 2026-12-25

**Amends:** [domain/domain-model.md](../../domain/domain-model.md) (Assignee on
Initiative and Story) · [api/rest-api.md](../../api/rest-api.md) (assignee in
the create/update bodies and reads) ·
[005-jira-links](../005-jira-links/spec.md) FR-21 (the Jira extension now syncs
this core field instead of keeping its own).

## Summary

A leader needs to see and set who owns each Initiative and Story. Assignee was
first introduced only inside the Jira extension (spec 005). It is a core
planning concept, so the core models carry it: every Initiative and Story may
have an **assignee**, settable when creating or editing it, with or without the
Jira extension.

## Goals

- An optional assignee on every Initiative and Story, in the core model and API.
- Set it on create, change or clear it on edit, read it everywhere the item is read.
- A shape that external trackers can map (a display name, plus an optional
  external account id).

## Non-Goals

- ~~Assignees on Tasks (they are planned by capability or goal, not by person).~~
  (removed 2026-12-25: [spec 007](../007-planning-source-fields/spec.md) FR-1,
  Tasks imported from Jira keep theirs)
- A people directory, user lookup or permissions (no auth yet).
- Notifications on assignment.

## User Scenarios

- **Scenario 1 — Assign on create:** As a leader, when I create the story
  "Write promotion document" assigned to Alice, the board card shows Alice.
- **Scenario 2 — Reassign or clear:** When I edit the story and change the
  assignee to Bob, or clear it, the change is kept; editing other fields
  without sending an assignee leaves it as it was.
- **Scenario 3 — Old data:** Initiatives and Stories saved before this feature
  load with no assignee.

## Functional Requirements

- **FR-1:** Initiatives and Stories MUST carry an optional **assignee**: a
  display name (required when an assignee is set) and an optional external
  account id. No email address is kept.
- **FR-2:** Creating an Initiative or a Story MUST accept an assignee.
- **FR-3:** Editing an Initiative or a Story MUST leave the assignee unchanged
  when the request omits it, set it when one is sent, and clear it when `null`
  is sent. Changing the assignee is an edit like any other (version bump).
- **FR-4:** Every read of an Initiative or a Story (lists, board, create and
  edit responses) MUST return its assignee (`null` when none).
- **FR-5:** The assignee MUST survive a restart with both stores (SQLite and
  PostgreSQL), and data saved before this feature MUST load with no assignee.
- **FR-6:** An assignee with an empty display name MUST be refused, with a
  message naming the field (P9).

## Key Entities & Concepts

- **Assignee** — who owns a planning item: `displayName`, optional `accountId`
  (an external tracker's account id, for example Jira's). Part of the
  Initiative and Story aggregates.

## Commands, Queries & Events

No new command: `CreateInitiative`, `UpdateInitiative`, `CreateStory` and
`UpdateStory` gain the optional `assignee`; reads carry it. Changes emit the
existing `StoryUpdated`.

## Constraints & Assumptions

- P2: assignee is planning intent (a field of the planning item), edited by
  leaders. Runtime code never sets it.
- P6: `assignee` is camelCase on the wire and mirrored in
  `frontend/src/types/domain.ts`.

## Acceptance Criteria

- [x] AC-1 Creating an Initiative and a Story with an assignee returns it, and
      the board and initiative list show it (FR-1, FR-2, FR-4).
- [x] AC-2 Editing without `assignee` keeps it, with a new value replaces it,
      with `null` clears it; each edit bumps the version (FR-3).
- [x] AC-3 Items created without an assignee, and stored documents without the
      field, read back with `assignee: null` (FR-4, FR-5).
- [x] AC-4 The assignee survives a restart on SQLite (FR-5; Postgres stores the
      same JSON document).
- [x] AC-5 An assignee with an empty display name is refused with 422 naming
      `displayName` (FR-6).

## Review Checklist

- [x] No implementation details (how) leaked into this spec.
- [x] Every requirement is testable and has an id.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with [`constitution.md`](../../constitution.md).
- [x] Every amended area spec is listed under **Amends**.
