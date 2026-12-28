# Feature Specification: 010 — Collection Lists & Extension Start

**Feature ID:** `010-story-list-and-extension-start`
**Status:** Implemented
**Created:** 2026-12-27 · **Last Updated:** 2026-12-27

**Amends:** [api/rest-api.md](../../api/rest-api.md) (`GET /stories`, API docs
addresses) · [deployment/deployment.md](../../deployment/deployment.md)
(`LCC_EXTENSION`).

## Summary

The backend log showed clients asking for things the service refused: the list of
Stories, the state of the Jira and Obsidian extensions, and the API description at
its usual addresses. This feature answers them.

## Goals

- List Stories, Epics, Tasks, Executions, Artifacts and Decisions without walking
  every board.
- Run the Jira and Obsidian extensions together.
- Start the service with an extension from the usual start command.
- Find the API description at the addresses people and tools try first.

## Non-Goals

- Synchronising notes with Jira: together, the extensions show both, they don't copy.
- Serving extension routes from the core service: without the extension they stay
  *not found*.
- Searching or paging lists.

## User Scenarios

- **Scenario 1 — All Stories:** As a leader's assistant, when I ask for the Stories,
  I get every Story on every board with its column, in one call.
- **Scenario 2 — One Initiative:** When I name an Initiative, I get only its Stories.
- **Scenario 3 — Extension:** As an operator, I start the service with the Obsidian
  or Jira extension by naming it, and its state is readable.
- **Scenario 5 — Both extensions:** With Jira and Obsidian on, my board list holds my
  notes and my Jira items, and each command reaches the side that owns the item.
- **Scenario 4 — API description:** When I open a usual documentation address, I
  arrive at the API description.

## Functional Requirements

- **FR-1:** Stories MUST be listable, across all Initiatives or limited to one. Each
  row MUST be the Story's board card: Story, column, execution, open Human Requests.
- **FR-2:** The list MUST hold exactly the Stories shown on the boards, in Initiative
  order, then column, then priority. An unknown Initiative is *not found*.
- **FR-3:** The list MUST behave the same with an extension: with Jira each Story
  carries its key and link; with Obsidian it reads the named workspace.
- **FR-4:** The start command MUST accept the extension to load (none, Jira, Obsidian or
  both), as an option or a setting; the option wins. The default is none.
- **FR-5:** An unknown extension name MUST stop the start before anything runs,
  naming the accepted values.
- **FR-6:** The usual documentation addresses MUST lead to the API description,
  without appearing in it.
- **FR-7:** Epics, Tasks, Executions, Artifacts and Decisions MUST be listable: Epics by
  Initiative; Tasks by Initiative or Story, Stories and Tasks also by Epic (2026-12-27,
  [spec 012](../012-planning-storage-and-exchange/spec.md) FR-10); Executions by Story or status; Artifacts and
  Decisions by Story. Epics and Tasks are those of the boards; Executions, Artifacts and
  Decisions include history, newest first. An unknown parent is *not found*.
- **FR-8:** With both extensions, the first one named MUST be the primary. Planning lists
  MUST hold its items first, then the other side's. A command on an item MUST go to the
  side that holds it. New Initiatives and imported
  items go to the storage side (2026-12-27, [spec 012](../012-planning-storage-and-exchange/spec.md) FR-6), by default the
  primary; anything else where its parent is.
- **FR-9:** A note whose tracker link (`Ref link`) is a Jira issue MUST show its key and
  link, and be found by that key. When notes are primary but the database is the
  storage, Jira pull and import MUST skip an issue that is already a note, saying which.
- **FR-11:** An issue held by both sides MUST appear once, as the primary's item. The other
  copy is hidden from planning lists and from the search by key, never changed or deleted.
  An Epic or Initiative of the other side stays only while it holds something not hidden.
  History and open Human Requests of a hidden Story MUST stay listed: a waiting decision
  is never hidden. A workspace folder is notes only, so nothing is hidden there.
- **FR-10:** With both extensions, missing Obsidian settings MUST leave the stored items
  usable.

## Key Entities & Concepts

Story, Initiative, Board, Human Request. No new entity.

## Commands, Queries & Events

Query: Story list. No command, no event.

## Constraints & Assumptions

- The list is a projection of the boards (P3), so it cannot disagree with them.

## Acceptance Criteria

- [x] AC-1: The list equals the cards of all boards; with an Initiative, of its board.
- [x] AC-2: An unknown Initiative is not found.
- [x] AC-3: With Jira, Stories carry key and link; with Obsidian, they come from the
  named workspace.
- [x] AC-4: The start command loads the core by default, and the extension or both, named by
  the option or the setting; the option wins.
- [x] AC-5: An unknown extension exits with the accepted values, starting nothing.
- [x] AC-7: Each list equals its source, narrows by each filter, and refuses an unknown
  parent.
- [x] AC-8: Together, lists hold the primary's items first, whichever it is; create, modify, delete and start
  reach the owner; reordering that would move a note is not available.
- [x] AC-9: A note linked to a Jira issue shows its key, is found by it, and is not
  imported twice.
- [x] AC-11: An issue on both sides appears once, from the primary, in every planning list
  and count; swapping the order swaps the copy; both copies are still stored; a Story
  present on one side only always appears.
- [x] AC-10: Together without Obsidian settings, the stored items still work.
- [x] AC-6: Each usual documentation address redirects to the API description and is
  absent from it.

## Open Questions

None.
