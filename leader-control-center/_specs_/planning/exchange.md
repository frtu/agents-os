# Exchange with trackers and notes

How planning items map between the Control Center, Obsidian notes and Jira. Added 2026-12-27
by [spec 012](../features/012-planning-storage-and-exchange/spec.md), which holds the
requirements and acceptance criteria. Reasons and alternatives:
[docs/designs/sync-design.md](../../docs/designs/sync-design.md). If they disagree, this spec wins.

## Vocabularies

| Vocabulary | Defined in |
| --- | --- |
| Core values (English, fixed) | `backend/app/domain/enums.py` |
| Obsidian labels | `skills/project-management/config/labels.json` |
| Jira names, translations included | `backend/app/extensions/jira/mapping.json` |

Notes' labels and Jira's names map onto the core values, never onto each other.

## Concept mapping

### Kind

| Code | API | Obsidian `Kind` | From Jira | Created in Jira as | File |
| --- | --- | --- | --- | --- | --- |
| `project` | Initiative | `0-Project` | The Jira project | never created | `initiative-{slug}/initiative-{slug}.md` |
| `epic` | Epic | `10-Epic` | Epic | Epic | `epic-{slug}/epic-{slug}.md` |
| `story` | Story | `11-Story` | Story, Feature, Task, any other issue that is not a sub-task | `Story`, else `Feature` | `epic-{slug}/story-{slug}.md` |
| `bug` | Story | `13-Bug` | Bug | `Bug`, else as a story | `epic-{slug}/bug-{slug}.md` |
| `task` | Task | `12-Task` | Sub-task | Sub-task; `Task` when it has no parent story | `epic-{slug}/task-{slug}.md` |
| `idea` | none | `1-Idea` | none | never | by hand |

A Jira *Task* is read as a **Story**: it sits directly under an epic or project, and only
stories have a place on the board.

`{slug}` is the title in kebab-case, without accents or special characters. `Parent` and
`Project` are links labelled with the full title: `[[epic-raised-beds|Raised Beds]]`.

A story directly under an initiative goes in the `initiative-{slug}/` folder.

### Status

The core value is the API's `progress`. Rows follow the usual order of work.

| Core `progress` | Obsidian `Status` | Meaning | Planning status | Board column | Jira status names | Jira category |
| --- | --- | --- | --- | --- | --- | --- |
| `Idea` | `0-Idea` | A proposal: draft, idea, intake | Draft | Todo | Idea, Draft, Intake | |
| `NotStarted` | `1-Not Started` | Backlog: we want to do it | Ready | Ready | Backlog, To Do, Open, Ready | `new` |
| `InProgress` | `3-In progress` | Being built | Ready | Running | In Progress, In Development | `indeterminate` |
| `DevDone` | `5-Done` | Development complete | Ready | Running | Dev Done, Ready for Test | |
| `Staging` | `4-Staging for test` | Being tested | Ready | Running | Test, Testing, QA, Staging | |
| `InReview` | `7-To be reviewed` | Waits for a person | Ready | Blocked | In Review, To Be Reviewed | |
| `Releasing` | `8-Release to prod` | Being released | Ready | Running | Ready for Release, Releasing | |
| `Approved` | `9-Approved` | Accepted: the end | Ready | **Completed** | **Done**, Closed, Resolved, Approved | `done` |
| `Blocked` | `2-Blocked` | Cannot go on | Ready | Blocked | Blocked | |
| `Paused` | `6-Paused` | Stopped on purpose | Ready | Blocked | Paused, On Hold | |

> **Same word, two meanings.** Jira's `Done` is the end of the work, so it is `Approved`
> (`9-Approved`, Completed). Obsidian's `5-Done` is `DevDone`, still Running.

State machine: [domain/state-machines.md](../domain/state-machines.md#progress-of-planning-items).

It shows the usual path, which is not enforced: Jira workflows differ, and an import
takes whatever status the issue has.

**A Jira status is matched by name first, then by category.** Both are needed:

- Names are free text and translated (`Done` can arrive as `Terminé(e)`). Translations are
  listed in the Jira mapping; an unknown name falls back to its category, whose key is never
  translated.
- The category alone is wrong at times. A project can have its "to do" status
  in the category `indeterminate`, which would show as Running.

### Priority

| API | Obsidian `Priority` | Jira |
| --- | --- | --- |
| `P0` | `P0-Critical` | Highest |
| `P1` | `P1-High` | High |
| `P2` | `P2-Medium` | Medium |
| `P3` | `P3-Low` | Low |
| `P4` | `P4-Lowest` | Lowest |

Numbers stored before the levels (0 high, 1 medium, 2 low) are converted when read:
0 → `P1`, 1 → `P2`, 2 → `P3`, 3 and more → `P4`. An issue without a priority gives a note
without one; a story then shows the default, `P2`.

### Other fields

| API | Obsidian | Jira | Direction |
| --- | --- | --- | --- |
| `title` | Page heading; the file name is the id | `summary` | both |
| `description` | `Description` | `description` | both |
| `assignee` | `Owner`, linked to the member page | `assignee` | both; to Jira only when the account id is known |
| `eta` | `Due-date` | `duedate` | from Jira; to Jira on creation |
| `products` | `Product` | Project name, or the product given | from Jira |
| `externalLink`, `jiraKey` | `Ref link` | Issue key and URL | recorded on both paths |
| parent | `Parent`, `Project` | `parent` | both; an existing issue is not re-parented |

Dates are `YYYY-MM-DD` everywhere.

## Storage

`LCC_STORAGE` (`core`, `obsidian`) says where new Initiatives and imported items go; by
default, the first extension of `LCC_EXTENSION`. Existing items stay where they are.

## Import

Items are matched by key, never by title.

| Case | Result |
| --- | --- |
| Key not known | Created, with all fields in one write |
| Key known, only Jira changed | Updated |
| Key known, only the LCC side changed | Left alone, reported |
| Both changed | Conflict; `prefer: remote` or `local` decides |
| Same title, different key | Two items. The second file name gets the key: `story-review-proj-7.md` |
| Parent changed in Jira | Applied in the database. For a note: reported, move it by hand |
| Item deleted here | Skipped, never recreated |
| Issue gone from Jira | Reported, nothing deleted |

## Export

Only items without a key are listed, parents first. Nothing is created in Jira before a person
confirms the list. Each key is recorded as soon as its issue exists. A status is never sent.

## Folders of notes

| Parent | Folder |
| --- | --- |
| Epic with its own folder | That folder |
| Epic note in the `projects/` root | `epic-{slug}/`, created if needed |
| Initiative, no epic | `initiative-{slug}/`, or its `product-{line}/` folder |
| Story (for a task) | The folder of the story's epic |
