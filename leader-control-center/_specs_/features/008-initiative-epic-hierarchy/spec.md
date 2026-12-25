# Feature Specification: 008 — Initiative and Epic Hierarchy

**Feature ID:** `008-initiative-epic-hierarchy`
**Status:** Implemented
**Created:** 2026-12-25 · **Last Updated:** 2026-12-25

**Amends:** [005-jira-links](../005-jira-links/spec.md) (mapping, FR-3, FR-15 to
FR-17) · [007-planning-source-fields](../007-planning-source-fields/spec.md)
FR-8, FR-11, FR-12, FR-14 · [planning-model.md](../../planning/planning-model.md)
invariant 1 · [schedules.md](../../planning/schedules.md) D6 ·
[domain-model.md](../../domain/domain-model.md) ·
[rest-api.md](../../api/rest-api.md) ·
[api-storage-mapping.md](../../database/api-storage-mapping.md)

## Summary

Every Initiative used to have exactly one hidden Epic, so a Jira Epic became an
Initiative and sat next to its own project. Initiative and Epic are now
different things: an Initiative is the top level (a Jira project), and holds any
number of Epics (the Jira Epics). A Story belongs to an Epic or, without one,
directly to its Initiative.

## Goals

- `SAM1` (Initiative) → `SAM1-11` (Epic) → `SAM1-1` (Story).
- Epics keep their own id, with no `epic_` prefix.
- Moving a Story between Epics in Jira is picked up by the next pull.

## Non-Goals

- Creating or editing Epics from the console or the API.
- Refreshing an Initiative's title when its Jira project is renamed.
- Pushing Story moves to Jira, or creating Jira projects.

## User Scenarios

- **Scenario 1:** As a leader, I open the `SAM1` board and see every Story of
  the project, whichever Epic it belongs to.
- **Scenario 2:** A Story with no Epic in Jira shows its Initiative as parent.
- **Scenario 3:** I move a Story to another Epic in Jira; after a pull it has
  the new parent here.

## Functional Requirements

- **FR-1:** An Initiative MUST be able to hold zero or more Epics. Creating an
  Initiative MUST NOT create an Epic.
- **FR-2:** A Story's parent (`epicId`) MUST be an Epic or, when it has none,
  its Initiative. A parent that is neither is refused.
- **FR-3:** An Initiative's board and counts MUST include the Stories of all
  its Epics and those directly under it.
- **FR-4:** An Epic MUST carry the fields of the other planning items:
  description, status, priority, assignee, source, eta and tracker link.
- **FR-5:** Initiative reads MUST list the Initiative's Epics. `epicId` there is
  the default parent for a new Story: the Initiative's id.
- **FR-6:** Deleting an Initiative deletes its Epics and moves all its Stories
  directly under `Misc`.
- **FR-7:** Pull MUST map a Jira project to an Initiative (id: the project key),
  created when missing, and a Jira Epic to an Epic (id: the issue key) under it.
- **FR-8:** A pulled Story goes under its Jira Epic, imported first when needed,
  else directly under its project's Initiative. `Misc` is used only when that
  Initiative was deleted here.
- **FR-9:** When a linked Story changed in Jira, pull MUST also apply its parent:
  the new Epic or, when it left its Epic, that Epic's Initiative.
- **FR-10:** Push MUST create a Jira Epic for an Epic, never for an Initiative.
  A Story directly under an Initiative is pushed without a parent.
- **FR-11:** Data saved before this feature MUST load; its Epics stay as they are.

## Constraints & Assumptions

- `epicId` keeps its name on the wire, so clients that create Stories with the
  `epicId` of an Initiative read keep working.
- A key can still be attached to an Initiative as a plain link; it is not synced.

## Acceptance Criteria

- [x] AC-1 A new Initiative has no Epic; a Story created with its `epicId` is on
      its board with the Initiative as parent; an unknown parent is `404`
      (FR-1, FR-2, FR-5).
- [x] AC-2 The board and counts of an Initiative with two Epics include the
      Stories of both and the direct ones (FR-3).
- [x] AC-3 Deleting that Initiative moves all its Stories under `Misc` (FR-6).
- [x] AC-4 Pulling a project gives Initiative → Epic → Story with plain Jira
      ids, and a Story without Epic directly under the Initiative (FR-4, FR-7, FR-8).
- [x] AC-5 After a move in Jira, or leaving an Epic, pull updates the Story's
      parent; a dry run reports it and changes nothing (FR-9).
- [x] AC-6 Pushing an Initiative is refused; pushing an Epic creates a Jira
      Epic; a Story without Epic is pushed without parent (FR-10).
- [x] AC-7 Epics saved in the earlier three-field form load and keep their
      Stories on the board (FR-11).
- [x] AC-8 On PostgreSQL, `parent_id` is the Epic's id or the Initiative's id
      for Stories, and the Initiative's id for Epics.

## Review Checklist

- [x] Every requirement is testable and has an id.
- [x] Complies with [`constitution.md`](../../constitution.md).
- [x] Every amended area spec is listed under **Amends**.
