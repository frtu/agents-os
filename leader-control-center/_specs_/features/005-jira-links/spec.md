# Feature Specification: 005 — Jira Links for Planning Items

**Feature ID:** `005-jira-links`
**Status:** In Review
**Created:** 2026-12-25 · **Last Updated:** 2026-12-25

**Amends (on approval, in the implementing change):**
[api/rest-api.md](../../api/rest-api.md) (link commands, `jiraUrl` on planning
resources) · [deployment/deployment.md](../../deployment/deployment.md)
(optional `JIRA_BASE_URL` setting) · [backend/storage.md](../../../backend/storage.md)
(where links are kept) · [domain/domain-model.md](../../domain/domain-model.md)
(External Link concept).

## Summary

Leaders often track the same work in Jira and in the Control Center. Today
nothing connects them: a Story in the Control Center has an internal id
(`story_1a2b3c4d`) that means nothing in Jira, and vice versa. This feature
lets a leader attach a **Jira issue key** (`PROJ-123`) to an Initiative, Epic,
Story or Task. When a **Jira base URL** is configured, each linked item shows a
link to `{Jira base URL}/browse/{KEY}`, opening the matching Jira issue in one
click. With no base URL configured, nothing changes.

## Goals

- Attach, replace and remove one Jira issue key per planning item (Initiative,
  Epic, Story, Task), addressed by its kind and its Control Center id.
- Derive the issue link from an optional, configurable Jira base URL plus the
  standard `/browse/{KEY}` path; never store the full URL per item.
- Read the link wherever the planning item is read (API, board, the
  `management` skill), and find an item by its Jira key.
- Zero behaviour change when the feature is not configured.

## Non-Goals

- Calling Jira: no sync, import, status mirroring, issue creation or
  authentication against Jira. Links are entered by people (or scripts) only.
- Linking runtime or history records (Story Executions, Human Requests,
  Decisions, Timeline, Artifacts): those have no Jira counterpart.
- Several trackers, or several keys per item (see Open Questions).
- Changing Control Center ids to Jira keys.

## User Scenarios

- **Scenario 1 — Link a story:** As a leader, when I attach `PROJ-123` to the
  story "Write promotion document", the story shows a link that opens
  `https://jira.example.com/browse/PROJ-123`, so I can jump to the ticket the
  team works on.
- **Scenario 2 — Not configured:** As an operator who has not set a Jira base
  URL, I see no Jira links anywhere, and the API reports none; keys already
  recorded are kept and reappear once the base URL is set.
- **Scenario 3 — Wrong key:** When I attach `proj 123`, the Control Center
  refuses it and says the key must look like `PROJ-123`; nothing is recorded.
- **Scenario 4 — Find by key:** When a colleague mentions `PROJ-123`, I look the
  key up and get the Control Center item (kind, id, title) it is attached to.
- **Scenario 5 — Change of instance:** When the company moves Jira to a new
  host, the operator changes the base URL once and every link follows.

## Functional Requirements

- **FR-1:** The system MUST accept an optional **Jira base URL** setting. When
  absent or empty, the feature is off: no link is shown or returned, and the
  rest of the system behaves exactly as before.
- **FR-2:** A configured base URL MUST be an absolute `https://` URL (with an
  optional path for context-path installs); a trailing `/` is ignored. An
  invalid value MUST stop startup with a message naming the setting (P9), and
  MUST NOT be echoed in full in logs beyond its host.
- **FR-3:** A leader MUST be able to **attach** a Jira issue key to an
  Initiative, Epic, Story or Task, identified by its kind and Control Center id.
  Attaching to an item that already has a key **replaces** it.
- **FR-4:** A leader MUST be able to **detach** the Jira key from such an item.
  Detaching an item with no key is not an error.
- **FR-5:** A key MUST match the Jira format: an uppercase project key (a
  letter, then letters, digits or `_`), a `-`, and an issue number
  (`PROJ-123`). Anything else MUST be refused with a message stating the
  expected form; nothing is recorded.
- **FR-6:** Attaching to an unknown item MUST be refused as not found, naming
  the kind and id.
- **FR-7:** Attaching or detaching a key MUST NOT change the planning item
  itself (no new version, no change to its title, status or content), per
  constitution P2.
- **FR-8:** Every read of an Initiative, Epic, Story or Task MUST include its
  Jira key and its **Jira link** (`{base URL}/browse/{KEY}`). Both are absent
  (null) when no key is attached; the link is also null when the feature is
  off.
- **FR-9:** A leader MUST be able to look up a Jira key and get the item(s) it
  is attached to (kind, id, title). An unknown key returns an empty result, not
  an error.
- **FR-10:** Keys MUST survive a restart, with both supported stores (SQLite
  and PostgreSQL).
- **FR-11:** Each attach and detach MUST be recorded as a domain event (who,
  when, item, old key, new key), so the change is visible in history.
- **FR-12:** The `management` skill MUST show the Jira link of the items it
  lists and accept the key as a filter.
- **FR-13:** The same key MAY be attached to more than one item (for example
  an Epic and one of its Stories, when the team tracks both in one ticket).
  `[NEEDS CLARIFICATION: confirm duplicates are allowed]`

## Key Entities & Concepts

- **External Link** (new) — a reference from one planning item (by kind and
  Control Center id) to an issue in an external tracker. In this feature the
  tracker is always Jira, and the reference is the issue key. It belongs to the
  Planning context but is not part of the planning item's immutable intent.
- **Jira base URL** (new setting) — where the organisation's Jira lives;
  combined with `/browse/{KEY}` to form a link. Never stored per item.
- Initiative, Epic, Story, Task — unchanged ([glossary](../../overview/glossary.md)).

## Commands, Queries & Events

- `AttachJiraKey(kind, id, key)` → emits `ExternalLinkAttached`
- `DetachJiraKey(kind, id)` → emits `ExternalLinkDetached`
- Query: planning reads carry `jiraKey` / `jiraUrl`.
- Query: `Find by Jira key(key)` → `[{kind, id, title}]`.

## Constraints & Assumptions

- Constitution P2: links live beside planning, not inside it (FR-7).
- P3: attach and detach are business commands, not generic CRUD on storage.
- P4: no Jira or engine concept leaks into the domain beyond the link itself.
- P6: the wire contract stays camelCase (`jiraKey`, `jiraUrl`) and in lockstep
  with the frontend types.
- P8: all tests offline; no call to any Jira instance.
- P9: refusals and startup failures state the actual cause.
- Privacy: the real base URL lives only in the local `.env`; examples, docs and
  tests use `https://jira.example.com`.
- Assumption: the standard Jira Cloud and Data Center browse path,
  `/browse/{KEY}`, is enough. If an installation needs another path, the path
  becomes a setting (changes FR-1/FR-8).
- Assumption: Epics, which have no model of their own today, are addressed by
  their Control Center epic id, as the boards already expose it.

## Acceptance Criteria

- [ ] AC-1 With the base URL `https://jira.example.com` and `PROJ-123` attached
      to a Story, reading the Story returns `jiraKey: "PROJ-123"` and
      `jiraUrl: "https://jira.example.com/browse/PROJ-123"` (FR-3, FR-8).
- [ ] AC-2 With no base URL configured, the same Story returns
      `jiraKey: "PROJ-123"` and `jiraUrl: null`, and every other response is
      unchanged (FR-1, FR-8).
- [ ] AC-3 A base URL with a trailing `/` or a context path
      (`https://jira.example.com/jira/`) produces
      `https://jira.example.com/jira/browse/PROJ-123`. A non-https value stops
      startup with a message naming the setting (FR-2).
- [ ] AC-4 Attaching `proj 123`, `PROJ123` or `123` is refused with the
      expected-form message, and nothing is recorded (FR-5).
- [ ] AC-5 Attaching to an unknown Story id is refused as not found, naming the
      kind and id (FR-6).
- [ ] AC-6 Attaching a second key replaces the first; detaching removes it, and
      a second detach still succeeds (FR-3, FR-4).
- [ ] AC-7 After attach and detach, the Story's version, title and status are
      unchanged (FR-7).
- [ ] AC-8 Keys work the same on an Initiative, an Epic and a Task (FR-3, FR-8).
- [ ] AC-9 Looking up `PROJ-123` returns the item it is attached to; an unknown
      key returns an empty list (FR-9).
- [ ] AC-10 After a restart, attached keys are restored, with SQLite and with
      PostgreSQL (FR-10).
- [ ] AC-11 Attach and detach each emit one event carrying the item and the old
      and new key (FR-11).
- [ ] AC-12 The `management` skill lists `jiraUrl` and filters by key
      (`jiraKey=PROJ-123`) (FR-12).

## Open Questions

- `[NEEDS CLARIFICATION: Q-1]` One key per item, or several (a Story split
  across tickets)? This spec assumes one.
- `[NEEDS CLARIFICATION: Q-2]` May the same key be attached to several items
  (FR-13)? This spec assumes yes.
- `[NEEDS CLARIFICATION: Q-3]` Should the console (frontend) show and edit the
  link in this feature, or only the API and the skill first?
- `[NEEDS CLARIFICATION: Q-4]` Who may attach keys once auth exists (any
  leader, or only the item's owner)? Today the API has no auth.

All four are mirrored in [`clarification.md`](../../clarification.md).

## Review Checklist

- [x] No implementation details (how) leaked into this spec.
- [x] Every requirement is testable and has an id.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with [`constitution.md`](../../constitution.md) (P2, P3, P6, P8, P9).
- [x] Every amended area spec is listed under **Amends**.
