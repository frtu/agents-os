# Feature Specification: 009 — Obsidian Workspaces

**Feature ID:** `009-obsidian-workspaces`
**Status:** Implemented
**Created:** 2026-12-27 · **Last Updated:** 2026-12-27

**Amends:** [api/rest-api.md](../../api/rest-api.md) (Obsidian section, `501`) ·
[domain/domain-model.md](../../domain/domain-model.md) (External Link: Obsidian
mapping) · [deployment/deployment.md](../../deployment/deployment.md)
(`OBSIDIAN_*` settings).

## Summary

Some leaders plan in Obsidian: one workspace per Portfolio, one note per
Initiative, Epic, Story or Task. This optional extension lets the Control Center
work directly on those notes. The `project-management` skill owns the note
format, so every planning call is delegated to it. What the skill cannot do is
reported as *Not available*, never imitated.

## Goals

- Use the existing planning interface, unchanged, on a workspace of notes.
- One owner of the note format: the skill.
- A clear answer when the skill has no such concept.

## Non-Goals

- ~~Adding operations to the skill~~ (amended 2026-12-27: the skill gained modify and
  soft delete), or editing notes without it.
- Synchronising notes with the Control Center's own store.
- Running Stories or Tasks kept in notes, or scheduling them: Schedules keep
  working on the Control Center's own Initiatives.
- Using the Jira and Obsidian extensions in the same process.

## User Scenarios

- **Scenario 1 — Board from notes:** As a leader, when I open the Control Center
  on a workspace, I see its Initiatives, and each Story in the column matching
  its note's status.
- **Scenario 2 — New item:** When I create a Story under an Epic, a note appears
  in the workspace, in the skill's format, linked to its Epic.
- **Scenario 3 — Unsupported:** When I rename or start an item, I am told it is
  not available, and no note changes.
- **Scenario 5 — Delete:** When I delete an Epic, it leaves the board and the
  Obsidian views, but its note stays and can be restored.
- **Scenario 4 — Several workspaces:** As an operator I set one default
  workspace; a call can name another one.

## Functional Requirements

- **FR-1:** Configuration MUST start with the base path holding the workspaces.
  Without it, planning calls MUST fail naming the missing setting. An invalid
  setting MUST stop startup, naming it.
- **FR-2:** Every planning call MUST target one workspace: the one named by the
  call, else the one given when the service was built. With neither, the call
  MUST be refused. A workspace MUST be a direct child folder of the base path;
  any other name is *not found*.
- **FR-3:** Notes MUST be written and read only through the skill.
- **FR-4:** Creating an Initiative, Epic, Story or Task MUST be delegated to the
  skill, and return the item as read back from its note.
- **FR-5:** Initiatives, Epics, Stories and Tasks MUST be retrievable, one by one
  or as a list, optionally limited to one parent.
- **FR-6:** An operation the skill does not have MUST return *Not available* and
  change nothing. Today: rename, reorder, draft and start (amended 2026-12-27:
  modify, soft delete and mark ready are available, FR-12, FR-13).
- **FR-7:** A create request carrying a value the skill cannot record MUST return
  *Not available* naming those fields, before anything is written. A value
  equal to the skill's own default (medium priority) is accepted.
- **FR-8:** Notes map to planning items by the skill's dictionary (see Key
  Entities). An unknown status counts as Draft.
- **FR-9:** The existing planning interface (routes, bodies, responses) MUST NOT
  change. Naming a workspace is optional.
- **FR-10:** Failures MUST keep their cause: unknown parent is *not found*, a name
  already used in the workspace is a *conflict*, a refusal by the skill is
  *invalid*, a skill that cannot run is an *upstream failure*.
- **FR-11:** The operator MUST be able to read the extension's state: missing
  settings, default workspace, workspaces and available operations.
- **FR-12:** (2026-12-27) Modifying an item MUST change only the note properties
  that differ: description, priority, assignee, ETA. Mark ready MUST set a Draft
  Task's status to `unstarted`. A field the skill cannot change (title, acceptance
  criteria, workflow definition, external account id) MUST return *Not available*
  naming it, before anything is written.
- **FR-13:** (2026-12-27) Soft delete MUST flag the note `Deleted: true` and keep
  the file. Only an explicit `true` counts; an absent flag means not deleted. A
  deleted item MUST be *not found* and absent from every list, and its name stays
  taken. Its children MUST NOT be deleted: Stories of a deleted Epic stay on the
  board of its Initiative.

## Key Entities & Concepts

| Control Center | In the workspace |
| --- | --- |
| Portfolio | the workspace folder (its name is the portfolio id) |
| Initiative / Epic / Task | note of kind `project` / `epic` / `task` |
| Story | note of kind `story` or `bug` |
| id and title | the note's name |
| parent | `Parent`, else `Project` |
| assignee, ETA, priority, description | `Owner`, `Due-date`, `Priority`, `Description` |
| source | `obsidian` |

| Note status | Planning state | Board column |
| --- | --- | --- |
| `backlog`, unknown or empty | Draft | Todo |
| `unstarted` | Ready | Ready |
| `in progress` | Ready | Running |
| `blocked` | Ready | Blocked |
| `completed` | Ready | Completed |

Acceptance criteria live in the note body, which the skill does not read: they
are returned empty.

## Commands, Queries & Events

Commands: create, modify, soft delete Initiative, Epic, Story, Task; mark Task ready
→ `StoryUpdated`. Queries:
Initiative list, board, Story tasks, planning items, extension status.

## Constraints & Assumptions

- The skill also creates its dashboard files next to the first note it writes.
- Items have no version in notes: `version` is always 1.

## Acceptance Criteria

- [x] AC-1: No base path → planning calls are refused naming the setting; a bad
  base path, skill path or notes folder stops startup, naming it.
- [x] AC-2: The workspace comes from the call, else from construction; none is
  refused; an unknown or outside name is not found.
- [x] AC-3: A created note is exactly what the skill produces.
- [x] AC-4: Each of the four kinds can be created and is returned with its parent.
- [x] AC-5: Each of the four kinds can be listed, filtered by parent and read.
- [x] AC-6: Rename, unsupported fields, reorder, draft and start answer
  *Not available*, and no file changes.
- [x] AC-7: A create carrying an unrecordable field names it and writes nothing.
- [x] AC-8: Fields, planning state and board column follow the mapping.
- [x] AC-9: The core operations are the same with and without the extension.
- [x] AC-10: Unknown parent, duplicate name, refused parent kind and broken skill
  each give their own error with its cause.
- [x] AC-11: The status lists missing settings, workspaces and operations.
- [x] AC-12: Each of the four kinds can be modified; only its note changes, and
  the same values again write nothing. Invalid values are refused.
- [x] AC-13: Each of the four kinds can be soft-deleted: flag set, file kept, item
  gone from every read, children kept; removing the flag restores it.

## Open Questions

- OQ-5: ~~should the skill gain modify and soft delete?~~ Resolved 2026-12-27: yes.
