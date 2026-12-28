# Feature Specification: 005 — Jira Links for Planning Items

**Feature ID:** `005-jira-links`
**Status:** Implemented
**Created:** 2026-12-25 · **Last Updated:** 2026-12-28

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

- ~~Calling Jira: no sync, import, status mirroring, issue creation or
  authentication against Jira. Links are entered by people (or scripts) only.~~
  (removed 2026-12-25: bidirectional sync is in scope, see the amendment below;
  status mirroring and deletions stay out of scope.)
- Linking runtime or history records (Story Executions, Human Requests,
  Decisions, Timeline, Artifacts): those have no Jira counterpart.
- Several trackers, or several keys per item (resolved 2026-12-25: one key per item).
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
- `PullFromJira(key | scope, dryRun, prefer)`, `PushToJira(kind, id, dryRun, prefer)`,
  `SyncWithJira(dryRun, prefer, pushNew, initiative?)` → a Sync Report; every
  link change emits `ExternalLinkUpdated` (amendment 2026-12-25).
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

- [x] AC-1 With the base URL `https://jira.example.com` and `PROJ-123` attached
      to a Story, reading the Story returns `jiraKey: "PROJ-123"` and
      `jiraUrl: "https://jira.example.com/browse/PROJ-123"` (FR-3, FR-8).
- [x] AC-2 With no base URL configured, the same Story returns
      `jiraKey: "PROJ-123"` and `jiraUrl: null`, and every other response is
      unchanged (FR-1, FR-8).
- [x] AC-3 A base URL with a trailing `/` or a context path
      (`https://jira.example.com/jira/`) produces
      `https://jira.example.com/jira/browse/PROJ-123`. A non-https value stops
      startup with a message naming the setting (FR-2).
- [x] AC-4 Attaching `proj 123`, `PROJ123` or `123` is refused with the
      expected-form message, and nothing is recorded (FR-5).
- [x] AC-5 Attaching to an unknown Story id is refused as not found, naming the
      kind and id (FR-6).
- [x] AC-6 Attaching a second key replaces the first; detaching removes it, and
      a second detach still succeeds (FR-3, FR-4).
- [x] AC-7 After attach and detach, the Story's version, title and status are
      unchanged (FR-7).
- [x] AC-8 Keys work the same on an Initiative, an Epic and a Task (FR-3, FR-8).
- [x] AC-9 Looking up `PROJ-123` returns the item it is attached to; an unknown
      key returns an empty list (FR-9).
- [x] AC-10 After a restart, attached keys are restored, with SQLite and with
      PostgreSQL (FR-10).
- [x] AC-11 Attach and detach each emit one event carrying the item and the old
      and new key (FR-11).
- [x] AC-12 The `management` skill lists `jiraUrl` and filters by key
      (`jiraKey=PROJ-123`) (FR-12).

> **Amended 2026-12-25 by [spec 007](../007-planning-source-fields/spec.md):**
> links are stored on the planning item (no `ext_jira` table), imported items
> use the Jira key as id, sub-tasks are imported as Tasks (pull only), and the
> due date is pulled. Where the text below differs, spec 007 wins.
>
> **Amended 2026-12-25 by [spec 008](../008-initiative-epic-hierarchy/spec.md):**
> a Jira project maps to an Initiative and a Jira Epic to an Epic; Epics and
> Stories are pushed, Initiatives are not. Spec 008 wins over both.

## Amendment 2026-12-25 — bidirectional sync and assignee

Leaders asked to keep the Control Center and Jira in step both ways: import Jira
issues as local items, and push local items to Jira as new or updated issues.
Each planning item also gets an **assignee**. FR-1…FR-13 and AC-1…AC-12 stay
as written, except where this amendment narrows them.

**Delivery.** Spec 005 ships as an optional **extension** that leaves the core
untouched (decided 2026-12-25). It runs from its own entry point, extends the
core control center and wire types by subclassing, and keeps its data in its own
table (see [plan.md](./plan.md)). Without the extension, the core behaves and
answers exactly as before.

**Mapping.** A Jira **Epic** ↔ an **Initiative** (and its single Epic: links on
an Epic are stored on its Initiative, so both show the same key). Any other
Jira issue that is not a sub-task ↔ a **Story**, placed under the Initiative
its parent Epic is linked to. A Story without a parent Epic lands in the `Misc`
Initiative. Tasks can be linked (FR-3) but are not synced. Jira sub-tasks are
skipped and reported.

**Fields synced.** Title ↔ summary, description ↔ description (plain text),
assignee ↔ assignee. Priority is pulled only (Highest/High → 0, Medium → 1,
Low/Lowest → 2). Status, comments, acceptance criteria, attachments and
deletions are not synced.

- **FR-14:** Sync MUST be configured by settings: the Jira base URL (FR-1), the
  deployment kind (`cloud` or `server`), the project key, an optional JQL scope
  (default: the whole project), and credentials (`cloud`: account email and
  API token; `server`: a personal access token). Credentials MUST NEVER appear
  in responses, logs or reports.
- **FR-15 (pull):** A leader MUST be able to import from Jira, either one issue
  by key or every issue in the JQL scope. Unlinked issues create local items
  (Initiative for an Epic, Story otherwise), linked to their key. A Story's
  parent Epic is imported first when it is not yet linked. (Amended 2026-12-28, [spec 013](../013-jira-scoped-pull/spec.md)
  FR-1, FR-6, FR-7: the scope can be narrowed to an Epic, a Sprint or a time frame, and
  linked issues are read in bulk.)
- **FR-16 (push):** (amended 2026-12-27, [spec 012](../012-planning-storage-and-exchange/spec.md) FR-11, FR-13: an Epic can be
  pushed with its children, and the issue type is chosen among the project's.)
  A leader MUST be able to push one Initiative or Story. An
  unlinked item creates a Jira issue (an Epic for an Initiative; the configured
  story issue type, with its parent Epic, for a Story; the Story's Initiative
  is pushed first when unlinked, except `Misc`). A linked item updates its
  issue. Either way the link is recorded.
- **FR-17 (sync):** A leader MUST be able to sync both ways in one command. For
  each linked Initiative and Story, the system compares both sides with their
  state at the last sync. If only Jira changed, the local item is updated. If
  only the local item changed, the issue is updated. If both changed, the item
  is a **conflict**: neither side is touched and it is reported, unless the
  leader chose to prefer `local` or `remote`. Unlinked issues in scope are
  imported (FR-15). Unlinked local items are pushed only when the leader asks
  for new items to be pushed.
- **FR-18:** Pull, push and sync MUST support a **dry run** that reports every
  planned action and changes nothing on either side.
- **FR-19:** Each run MUST return a report: one line per item (kind, id, key,
  title, action, detail) with the action one of `created-local`,
  `updated-local`, `created-remote`, `updated-remote`, `unchanged`,
  `conflict`, `skipped` or `error`, plus counts per action. A failure on one
  item MUST NOT stop the others, and its detail MUST carry Jira's own error
  message (P9).
- **FR-20:** When a required setting is missing, pull, push and sync MUST be
  refused, naming the missing settings. Links (FR-3…FR-9) keep working with
  only the base URL.
- **FR-21 (assignee):** *(amended 2026-12-25: the assignee field itself is now
  core, [spec 006](../006-planning-assignee/spec.md); this extension syncs it
  and keeps no assignee of its own.)* Initiatives and Stories MUST carry an optional
  **assignee** (a display name, plus the Jira account id when known), settable
  when creating or editing them. Pull copies the Jira assignee. Push sets the
  Jira assignee when the account id is known, clears it when there is no
  assignee, and otherwise reports that the assignee was not pushed. Email
  addresses are never stored.
- **FR-22:** A key attached to more than one synced item (FR-13) MUST be
  reported as a conflict by sync, and neither item is synced.
- **FR-23:** Pushing MUST NOT change an item's planning status, nor send one to Jira.
  Pulling sets it from the issue's status (amended 2026-12-27, [spec 012](../012-planning-storage-and-exchange/spec.md) FR-5).
  Updates from Jira bump the item's version like any edit. Attaching or
  detaching a key still does not (FR-7).

Acceptance criteria (offline, against a fake Jira):

- [x] AC-13 With sync settings incomplete, pull, push and sync are refused,
      naming the missing settings (FR-20).
- [x] AC-14 Pulling the scope imports an Epic as an Initiative and its child
      Story under that Initiative, with title, description, priority and
      assignee, and links both (FR-15, FR-21).
- [x] AC-15 Pulling a single Story key whose Epic is not linked imports the
      Epic first; a parentless Story lands in `Misc`; ~~a sub-task is skipped~~
      (spec 007 AC-3: imported as a Task) (FR-15).
- [x] AC-16 Pushing an unlinked Story whose Initiative is unlinked creates the
      Epic, then the Story with that Epic as parent, and links both (FR-16).
- [x] AC-17 Pushing a linked Story updates its issue's summary, description
      and assignee (FR-16, FR-21).
- [x] AC-18 Sync updates the local item when only Jira changed, and the issue
      when only the local item changed; untouched pairs report `unchanged`
      (FR-17).
- [x] AC-19 When both sides changed, sync reports `conflict` and changes
      neither side; with `prefer=remote` (or `local`) that side wins (FR-17).
- [x] AC-20 A dry run reports the same actions as the real run and changes
      nothing locally or in Jira (FR-18).
- [x] AC-21 A Jira error on one item is reported with Jira's message as
      `error`, and the other items still sync (FR-19).
- [x] AC-22 An assignee set on create or edit is returned on reads. Pushing an
      assignee without an account id reports it as not pushed (FR-21).
- [x] AC-23 The same key attached to two Stories makes sync report a conflict
      for both (FR-22).
- [x] AC-24 Credentials never appear in any response, report or log line
      (FR-14).

## Amendment 2026-12-27 — import without credentials, optional project key

A person's agent can often read Jira through its own browser login, when the Control
Center has no token. And most operations never needed the project key.

- **FR-24 (import):** A leader's agent MUST be able to hand over issues it has read
  itself. They are reconciled exactly like a pull of those issues, with dry run and
  preference, and only the base URL configured. Linked items whose issue was not handed
  over are left alone. An issue without its key, summary or last-update time MUST be
  refused, naming it, before anything changes.
- **FR-25 (project key):** The project key MUST NOT be required to sync (amends FR-14,
  FR-20). It is needed only (a) to pull a whole scope, unless a JQL scope is set or the
  request names a project; (b) to create an issue whose parent does not tell the
  project. Then the refusal MUST say what to give. (Amended 2026-12-28, [spec 013](../013-jira-scoped-pull/spec.md) FR-1: an
  Epic, Sprint or time-frame filter is enough to pull.)

- [x] AC-25 Imported issues create and update items like a pull, without credentials, and
      leave other linked items alone; an incomplete issue is refused (FR-24).
- [x] AC-26 Without a project key: one issue and a named project can be pulled, a linked
      item pushed, a new Story created in its Epic's project; an unscoped pull and an
      unplaceable new issue say what is missing (FR-25).

## Open Questions

- ~~Q-1 One key per item, or several?~~ Resolved 2026-12-25: one key per item.
- ~~Q-2 May the same key be attached to several items?~~ Resolved 2026-12-25:
  yes for links (FR-13), but sync treats it as a conflict (FR-22).
- ~~Q-3 Console scope?~~ Resolved 2026-12-25: API, skill and wire types in this
  feature; console screens come later.
- `[NEEDS CLARIFICATION: Q-4]` Who may attach keys and run sync once auth
  exists (any leader, or only the item's owner)? Today the API has no auth.

Q-4 is mirrored in [`clarification.md`](../../clarification.md).

## Review Checklist

- [x] No implementation details (how) leaked into this spec.
- [x] Every requirement is testable and has an id.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with [`constitution.md`](../../constitution.md) (P2, P3, P6, P8, P9).
- [x] Every amended area spec is listed under **Amends**.
