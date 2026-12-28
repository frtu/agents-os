# Feature Specification: 012 — Planning Storage & Exchange

**Feature ID:** `012-planning-storage-and-exchange`
**Status:** Implemented
**Created:** 2026-12-27 · **Last Updated:** 2026-12-27

**Amends:** [api/rest-api.md](../../api/rest-api.md) (`progress`, `priority`, `epicId`,
`/jira/export`) · [domain/domain-model.md](../../domain/domain-model.md) (Progress, Priority) ·
[deployment/deployment.md](../../deployment/deployment.md) (`LCC_STORAGE`) ·
[005](../005-jira-links/spec.md) (FR-16, FR-23) ·
[007](../007-planning-source-fields/spec.md) (priority column, sub-task creation) ·
[009](../009-obsidian-workspaces/spec.md) (FR-7, FR-8, FR-12) ·
[010](../010-story-list-and-extension-start/spec.md) (FR-7, FR-9).

**Design, concept tables and state diagram:**
[docs/designs/sync-design.md](../../../docs/designs/sync-design.md). Normative mappings:
[planning/exchange.md](../../planning/exchange.md) ·
[domain/state-machines.md](../../domain/state-machines.md#progress-of-planning-items).

## Summary

A leader's work lives in a tracker, in the Control Center and in notes. Importing it now
stores it where the leader keeps planning, with the same kind, status and priority on every
side, and planned work can be created in the tracker from any of them.

## Goals

- One setting decides where new planning items are stored.
- A finished tracker issue shows as Completed.
- One vocabulary in the core; the notes' labels and the tracker's names map onto it.

## Non-Goals

- Moving items already stored in the database into notes.
- Writing a status to the tracker.
- Enforcing an order between progress values.

## User Scenarios

- **Scenario 1 — Import into notes:** When I import my tracker's issues with notes as the
  storage, each one becomes a note in its Epic's folder, with its status and priority.
- **Scenario 2 — Finished work:** When an issue is done in the tracker, I see it Completed.
- **Scenario 3 — Export an Epic:** When I choose an Epic, I see what the tracker lacks,
  confirm, and find the created keys on my items.

## Functional Requirements

- **FR-1 (progress):** Initiatives, Epics, Stories and Tasks MUST expose an optional
  `progress`: `Idea`, `NotStarted`, `Blocked`, `InProgress`, `Staging`, `DevDone`, `Paused`,
  `InReview`, `Releasing` or `Approved`. A Story without an execution MUST be in the column
  of its progress: `Idea` Todo; `NotStarted` Ready; `InProgress`, `DevDone`, `Staging`,
  `Releasing` Running; `Blocked`, `Paused`, `InReview` Blocked; `Approved` Completed. An
  execution's own column wins. Without progress, nothing changes.
- **FR-2 (priority):** The priority of planning items MUST be one of `P0` (highest) to `P4`.
  Other values are refused. Priorities stored as numbers MUST be read as 0 → `P1`,
  1 → `P2`, 2 → `P3`, more → `P4`. A Story's default is `P2`.
- **FR-3 (labels):** Kind, Status and Priority labels of notes MUST come from the skill's
  label file. Notes with older labels MUST still be read.
- **FR-4 (tracker names):** A tracker status MUST be read by name, translations included,
  else by category. A status name not in the mapping MUST be reported with the item.
- **FR-5 (status from the tracker):** Pull and import MUST set `progress` and the matching
  planning status (`Idea` → Draft, else Ready). An Archived item keeps its status. No
  command writes a status to the tracker.
- **FR-6 (storage):** One setting MUST choose where new Initiatives and imported items are
  stored: the database or notes. Default: notes when the notes extension is named first,
  else the database. An unusable choice MUST stop startup, naming the setting.
- **FR-7 (import into notes):** With notes as storage, pull, import and sync MUST follow the
  rules of spec 005 on notes: matched by key, never by title; updated when only the tracker
  changed; a conflict when both did; a deleted note never recreated. The tracker's project
  is the Initiative note linked to it. A parent changed in the tracker is reported, not
  applied: the skill does not move a note (unlike spec 008 FR-9 in the database).
- **FR-8 (complete notes):** Creating a note MUST record description, priority, ETA,
  assignee, products, progress and tracker link in one write. Two issues with the same title
  MUST give two notes. A note's title MUST be its heading; its id stays the note's name.
- **FR-9 (folders):** A Story or Task note MUST be placed in its Epic's folder, wherever the
  Epic's note is; without an Epic, in its Initiative's folder.
- **FR-10 (lists by Epic):** Stories and Tasks MUST be listable by Epic.
- **FR-11 (export):** The unlinked items of an Epic, itself included, MUST be listable as
  issues to create, parents first, with the accepted issue types in order of preference:
  Story: `Story`, else `Feature`; Bug: `Bug`, else as a Story; Task: a sub-task of its
  Story, or a `Task` when it has no Story. Listing changes nothing.
- **FR-12 (keys on notes):** A key MUST be attachable to and detachable from a note, which
  records it in `Ref link`.
- **FR-13 (create in the tracker):** With credentials, one command MUST create the unlinked
  items of an Epic, from either storage, recording each key as soon as it exists. Existing
  sub-tasks are not updated (spec 007 FR-6).
- **FR-14 (names and links of notes):** A new note's name MUST be kebab-case: lower case,
  no accents or special characters, cut at a word to a reasonable length. A note without a
  usable name MUST be refused. Links to its parent and Initiative MUST show their full
  title as label, also after a title changes. A new note MUST NOT link to a page that does
  not exist. Notes named before this rule MUST still be found and MUST keep their names.

## Key Entities & Concepts

**Progress:** how far work reported from outside has come. It is planning information kept
next to the planning status; an execution remains the only runtime truth (P2).

## Commands, Queries & Events

Query: export of an Epic. Changed: pull, import, sync, push, attach, detach, lists.

## Acceptance Criteria

- [x] AC-1: Each progress value gives its column; an execution wins; none changes nothing.
- [x] AC-2: `P0`…`P4` are accepted, others refused; stored numbers are converted, in the
  database's query column too.
- [x] AC-3: Notes are written with the new labels and read with old and new ones.
- [x] AC-4: Statuses map by name, translation, then category; an unknown name is reported.
- [x] AC-5: Import and pull set progress and planning status; no write carries a status.
- [x] AC-6: The storage setting, its default and an unusable choice.
- [x] AC-7: Import into notes creates, updates, reports conflicts, skips deleted notes, and
  running it twice changes nothing.
- [x] AC-8: A note is created complete; same titles give two notes; titles are headings.
- [x] AC-9: Children go to the Epic's folder even when its note is elsewhere.
- [x] AC-10: Stories and Tasks by Epic, on both storages; unknown Epic is not found.
- [x] AC-11: Export lists unlinked items parents first with their issue types.
- [x] AC-12: Attaching and detaching a key changes only the note's link.
- [x] AC-13: Pushing an Epic with its children creates each once, with the right type and
  parent, and records the keys.
- [x] AC-14: A title with special characters gives a kebab-case name and stays whole as
  heading and as label of the links to it; a new title updates these labels.

## Open Questions

None. Answers of 2026-12-27 are in the design document.
