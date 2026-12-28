# Project import and export: Jira ↔ Leader Control Center ↔ Obsidian

> **Status: implemented on 2026-12-27.** The spec-kit is the source of truth:
> [planning/exchange.md](../../_specs_/planning/exchange.md) for the mappings and
> [spec 012](../../_specs_/features/012-planning-storage-and-exchange/spec.md).

## 1. Goal

1. Importing from Jira goes through the Leader Control Center (LCC) API, and the API
   stores the result where it is configured to: its own database (`core`) or Obsidian notes.
2. The other way round, the API lists epics, and the stories and tasks of an epic, so they
   can be created in Jira.
3. Kind, status and priority have one meaning across the three systems, written once in JSON.
4. Stories and tasks are filed in their epic's folder.

```mermaid
flowchart LR
  J[(Jira)]
  A["Agent<br/>Jira MCP, browser login"]
  B["LCC Jira client<br/>API token"]
  S["LCC sync<br/>one set of rules"]
  P{"LCC_STORAGE"}
  C[("core<br/>database")]
  K["project-management<br/>skill"]
  O[("Obsidian<br/>notes")]
  J <--> A
  J <--> B
  A <-- "/jira/import, /jira/export" --> S
  B <-- "/jira/pull, /jira/push" --> S
  S <--> P
  P <--> C
  P <--> K
  K <--> O
```

The two ways to reach Jira differ only in who holds the login. Everything after that is shared.

## 2. Decisions

| Topic | Decision |
| --- | --- |
| Not wanted yet | `0-Idea` covers draft, idea and intake: a proposal |
| Backlog | `1-Not Started`, planning status Ready: something we **want** to do |
| Completed | `9-Approved` only. `5-Done` means development is complete, still Running |
| Priority | Five levels. The API says `P0` … `P4`; Obsidian adds a word: `P0-Critical` |
| Language | The core has its own English values. Obsidian labels and Jira names, translations included, are separate mappings onto them |
| Status and Jira | Read from Jira, **never written** to it |
| Story in Jira | `Story` if the project has it, else `Feature` |
| Task in Jira | A sub-task of its story or feature. Only a task without a parent becomes a Jira `Task` |
| Agent procedure | A new skill, `jira-sync`; `management` stays read-only |
| Existing notes | Converted once, labels and folders, after a dry run and a backup |

## 3. What happens today

Before this change, checked in the code and with a temporary vault.

| Topic | Today | Cause |
| --- | --- | --- |
| Import target | Always the database, even with `LCC_EXTENSION=obsidian,jira` | `JiraSyncService` writes to the core `Store` directly |
| Jira `Done` | Shows as Draft, column Todo | The status is never read from Jira |
| New story or task folder | The epic's folder if the epic has one; **the `projects/` root if the epic note lies in the root** | The skill files a child next to its parent note |
| Creating a note with a description, priority or due date | Refused (501) | The skill sets these only on an existing note |
| Title of a note | The file name (`story-dig-a-bed`), not the heading (`Dig a bed`) | The API reads the file name. An export would send it to Jira as the summary |
| Export | Only epics and stories in the database. No tasks, no notes | `push` looks items up in the core `Store` |
| Linking a note to a key | Not possible through `/jira-links` | Same cause |
| Without an API token | Import works through an agent; export does not exist | Only `/jira/import` accepts issues read elsewhere |

## 4. Concept mapping

The **code** is the neutral name used in JSON and by the API. Reading ignores case.

### 4.1 Kind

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

### 4.2 Status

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

```mermaid
stateDiagram-v2
  direction LR
  state "Todo" as Todo {
    Idea: 0-Idea
  }
  state "Ready" as Ready {
    NotStarted: 1-Not Started
  }
  state "Running" as Running {
    InProgress: 3-In progress
    DevDone: 5-Done
    Staging: 4-Staging for test
    Releasing: 8-Release to prod
    InProgress --> DevDone: development complete
    DevDone --> Staging: deployed for test
    Staging --> InProgress: test failed
  }
  state "Blocked" as Waiting {
    Blocked: 2-Blocked
    Paused: 6-Paused
    InReview: 7-To be reviewed
  }
  state "Completed" as Completed {
    Approved: 9-Approved
  }
  [*] --> Idea
  Idea --> NotStarted: we want it
  NotStarted --> InProgress: start
  Staging --> InReview: test passed
  InReview --> Releasing: accepted
  InReview --> InProgress: changes asked
  Releasing --> Approved: live and approved
  InProgress --> Blocked
  Blocked --> InProgress: resolved
  InProgress --> Paused
  Paused --> InProgress: resumed
  Approved --> [*]
```

The diagram shows the usual path. It is not enforced: Jira workflows differ, and an import
takes whatever status the issue has.

**A Jira status is matched by name first, then by category.** Both are needed:

- Names are free text and translated (`Done` can arrive as `Terminé(e)`). Translations are
  listed in the Jira mapping; an unknown name falls back to its category, whose key is never
  translated.
- The category alone is wrong at times. One checked project has its "to do" status
  (`À faire`) in the category `indeterminate`, which would show as Running.

### 4.3 Priority

| API | Obsidian `Priority` | Jira |
| --- | --- | --- |
| `P0` | `P0-Critical` | Highest |
| `P1` | `P1-High` | High |
| `P2` | `P2-Medium` | Medium |
| `P3` | `P3-Low` | Low |
| `P4` | `P4-Lowest` | Lowest |

The API used numbers before (0 high, 1 medium, 2 low). Stored values are converted when read:
0 → `P1`, 1 → `P2`, 2 → `P3`, 3 and more → `P4`. An issue without a priority gives a note
without one; a story then shows the default, `P2`.

### 4.4 Other fields

| API | Obsidian | Jira | Direction |
| --- | --- | --- | --- |
| `title` | Page heading; the file name is the id | `summary` | both |
| `description` | `Description` | `description` | both |
| `assignee` | `Owner`, linked to the member page | `assignee` | both; to Jira only when the account id is known |
| `eta` | `Due-date` | `duedate` | from Jira; to Jira on creation |
| `products` | `Product` | Project name, or the product given | from Jira |
| `externalLink`, `jiraKey` | `Ref link` | Issue key and URL | recorded on both paths |
| parent | `Parent`, `Project` | `parent` | both; an existing issue is not re-parented |

The sample's `Due: dd/mm/yyyy` is not adopted: the request covers Kind, Status and Priority,
and ISO dates sort correctly.

## 5. Three vocabularies, two mappings

| Vocabulary | Where | Language |
| --- | --- | --- |
| Core | `backend/app/domain/enums.py` | English, fixed |
| Obsidian labels ↔ codes | `skills/project-management/config/labels.json` | The labels of the vault |
| Jira names → core | `backend/app/extensions/jira/mapping.json` | English and translations |

The labels file is extracted from the sample note. The skill writes `label`, and reads `label`
or any alias, so older notes keep working.

```json
{
  "Status": {
    "idea":        { "label": "0-Idea",        "aliases": ["draft", "intake"] },
    "not-started": { "label": "1-Not Started", "aliases": ["unstarted", "backlog"] },
    "approved":    { "label": "9-Approved",    "aliases": ["completed"] }
  },
  "Priority": {
    "p0": { "label": "P0-Critical", "aliases": ["P0"] }
  }
}
```

- **The skill** uses it for new pages, `--kind`, `--set` and the filters of the generated
  dashboards. Existing dashboards are regenerated, since they filter on these values.
- **The LCC** reads it through the skill and holds no Obsidian label of its own.
- **The skill** stays unaware of Jira.
- An alias or label used twice is an error that names it.

## 6. Storage setting

| Setting | Values | Default |
| --- | --- | --- |
| `LCC_STORAGE` | `core`, `obsidian` | The first extension in `LCC_EXTENSION`: `obsidian` when it leads, else `core` |

- `LCC_EXTENSION` says which systems are connected; `LCC_STORAGE` says where new items go.
- `obsidian` without the Obsidian extension, or without its folder settings, stops the start.
- In code, the sync talks to a small **planning storage** interface (find by key, create,
  update, record link) with two implementations. The Obsidian one goes through the skill, as
  all note writes do.

### Status in the API

Initiatives, epics, stories and tasks get one new field, `progress`, holding a core value from 4.2.
A story that has run keeps the column of its run. Otherwise `progress` gives the column. This
shows a finished Jira issue as Completed in both storages. History and runs are untouched
(constitution P2).

## 7. Import: Jira → LCC → storage

1. **Read.** The agent searches Jira through the MCP login, or the LCC does with a token.
2. **Dry run.** `POST /jira/import` (or `/jira/pull`) with `dryRun: true` lists what would be
   created, updated or skipped.
3. **Apply.** Same call without `dryRun`. Order: project, epics, stories, sub-tasks.
4. **Report.** One line per item, with the reason for anything skipped.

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

Items are matched **by key only**, never by title. To detect changes, the database keeps, for
each linked note, Jira's `updated` value and a fingerprint of the synced fields. The note holds
only its `Ref link`. If the database is lost, the next run reports conflicts and overwrites
nothing.

## 8. Export: LCC → Jira

### Listing

| Call | State | Returns |
| --- | --- | --- |
| `GET /epics` | exists | All epics, or `?initiativeId=` |
| `GET /stories?epicId=` | **new filter** | Stories of one epic |
| `GET /tasks?epicId=` | **new filter** | Tasks of all stories of one epic |
| `GET /jira/export?epicId=` | **new** | The epic, its stories and tasks as issues ready to create, parents first |

All accept `?workspace=` and work the same on both storages.

### Creating

1. `GET /jira/export?epicId=…&projectKey=…` returns only what has no Jira key yet.
2. The user sees that list and confirms. Nothing is created in Jira before that.
3. For each item, in order: create the issue, then record its key at once with
   `PUT /jira-links/{collection}/{id}`. On a note this writes `Ref link`.
4. Running it again continues where it stopped, because linked items are no longer listed.

Status is not sent: Jira gives the new issue its first status. The export lists the items whose
status will differ.

With a token, `POST /jira/push/epics/{id}` with `children: true` does the same in one call.
Tasks become sub-tasks, which spec 005 allowed only from Jira until now.

If the connection drops between creating an issue and recording its key, that one issue would
be created again. The procedure therefore searches Jira for the same summary under the same
parent before retrying a failed item.

## 9. Folders

The rule becomes: **a story or task goes in the folder of its epic**, wherever the epic's own
note lies.

| Parent | Folder |
| --- | --- |
| Epic with its own folder | That folder (as today) |
| Epic note in the `projects/` root | `epic-{slug}/`, created if needed (**changed**) |
| Initiative, no epic | `initiative-{slug}/`, or its `product-{line}/` folder |
| Story (for a task) | The folder of the story's epic |

## 10. Also decided

- Titles come from the page heading, and creating a note accepts description, priority, due
  date, status and link.
- An unknown Jira status name is reported in the import result, with the category used, so it
  can be added to the mapping.
- Converting an old note that is linked to Jira takes its status from Jira: the old `backlog`
  was used for ideas and for wanted work alike.

## 11. Implementation order

Each step is usable alone and lands with its spec and tests.

1. Labels JSON, folder rule, one-write creation, conversion command (`project-management`).
2. `progress`, priority levels and titles in the API and console.
3. `LCC_STORAGE` and the planning storage interface; import into Obsidian.
4. `epicId` filters, `/jira/export`, links on notes, push with children.
5. The `jira-sync` skill, then the conversion of existing notes.

Specs: a new 012 (storage and exchange); amendments to 005 (FR-16, FR-23), 009 (FR-7, FR-8),
010 (FR-7, FR-8) and the API and domain specs.
