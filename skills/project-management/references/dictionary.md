# Dictionary: planning terms

One meaning per term, for pages, dashboards and conversations. The model comes
from the *Planning Entities* section of
`leader-control-center/_specs_/domain/domain-model.md` in this repository. If
the two disagree, that file wins: update this one.

## Hierarchy

```
Portfolio (a workspace)
└── Initiative (a project)
    ├── Epic
    │   └── Story / Bug
    │       └── Task
    └── Story / Bug        (no epic)
```

## Terms

| Term | Also called | Meaning | In the vault | Parent | Template |
| --- | --- | --- | --- | --- | --- |
| **Portfolio** | Workspace | Top-level boundary that owns initiatives | The workspace folder holding the vault. Its page is `workspace-{slug}.md`, `Category: workspace`; no `Kind` | none | `portfolio-page.md` |
| **Initiative** | Project | A business outcome. The object leaders follow; groups epics, decisions and history | `Kind: project`, note `initiative-{slug}.md` in its own folder (or `product-{line}/` with `--product-line`) | Portfolio: `Parent` links to the workspace page | `project-page.md` |
| **Epic** | | Planning container for stories serving one initiative; about one month | `Kind: epic`, note `epic-{slug}.md` in its own folder | Initiative | `epic-page.md` |
| **Story** | Deliverable | A business deliverable, with acceptance criteria | `Kind: story`, note `story-{slug}.md` next to its parent | Epic, or Initiative when there is no epic | `story-page.md` |
| **Bug** | Defect | A story that corrects a defect | `Kind: bug`, note `bug-{slug}.md` next to its parent | Same as a story | `story-page.md` |
| **Task** | Sub-task | A unit of planned work: what, never how | `Kind: task`, note `task-{slug}.md` next to its parent | Story or bug | `task-page.md` |
| **Idea** | | A notion not planned yet; becomes an initiative by changing its `Kind`. Not in the domain model | `Kind: idea` | none | none |

**Project or Initiative?** Same thing. Say *initiative* when talking about the
outcome; the stored value is always `0-Project`, because dashboards filter on it.
The script accepts `--kind initiative` and writes `Kind: 0-Project`.

## Supporting terms

| Term | Meaning | In the vault |
| --- | --- | --- |
| **Assignee** | Person or team accountable for the item. From an external tracker: its assignee's display name, never the reporter | `Owner`, linked to the person's member page when there is one |
| **Collaborator** | Contributes, not accountable. Not in the domain model | `Collaborators` |
| **ETA** | Expected completion date | `Due-date` |
| **Sprint** | The time box a story or bug is planned in. From an external tracker: its current sprint (the active one, else the last), by name | `Sprint`, on stories and bugs |
| **External link** | The matching item in an external tracker | `Ref link` |
| **Acceptance criteria** | Conditions that define completion | Section of a story, bug or task |
| **Dependency** | Something that must come first. Informational | `Dependencies` section |
| **Product line** | Product the item belongs to; it outlives any initiative | `Product` (links to the product page), and the tag `project/active/{product-name}`. Template: `product-page.md` (tracker section) |

An external tracker maps the same way: its project is an Initiative, its epic
an Epic, its sub-task a Task, and any other issue a Story (or a Bug).

## Placement convention

The wiki schema's `projects/` folders name pages after their kind; the epic, else the
initiative, decides the folder. `scripts/pm_lib.py` implements it (`KIND_PREFIXES`,
`prefixed_stem()`, `placement()`, `leaf_folder()`); the orchestrator applies it on every create.

| Kind | Prefix | Folder |
| --- | --- | --- |
| project (initiative) | `initiative-` | its own: `initiative-{slug}/initiative-{slug}.md`; `product-{slug}/` with `--product-line` |
| epic | `epic-` | its own: `epic-{slug}/epic-{slug}.md` |
| story / bug | `story-` / `bug-` | the folder of its epic, else of its initiative |
| task | `task-` | the folder of its story's or bug's epic, else initiative |

An epic or initiative note lying in the notes folder itself (a page from before the
convention) still gives its children a folder: `epic-{slug}/` or `initiative-{slug}/`.

The slug is the kebab-case name, as in the wiki schema: lower case, no accents or special
characters, at most 80 characters. Links go by stem and show the full title, so `Parent`
and `Project` read `[[epic-raised-beds|Raised Beds]]`; a new title updates them. Pages
named otherwise before 0.10.0 keep their names and still resolve. Pages written
before the convention (plain names, one flat folder) still resolve: `--set`,
`--delete` and `--parent` accept either form. `--convert` moves them.

## Labels

`Kind`, `Status` and `Priority` hold the labels of `config/labels.json`: one code per
meaning, the label written in the notes, and the other values accepted when reading. To
rename a label, change it there, keep the former one as an alias, then run `--convert`.

## Status

The domain model separates the planning state (Draft, Ready, Archived;
Cancelled for a task) from execution. A page has one `Status`, which covers both:

| `Status` | Meaning | Planning state | Board column |
| --- | --- | --- | --- |
| `0-Idea` | A proposal: draft, idea, intake | Draft | Todo |
| `1-Not Started` | Backlog: wanted, not begun | Ready | Ready |
| `2-Blocked` | Cannot go on | Ready | Blocked |
| `3-In progress` | Being built | Ready | Running |
| `4-Staging for test` | Being tested | Ready | Running |
| `5-Done` | Development complete, **not** the end | Ready | Running |
| `6-Paused` | Stopped on purpose | Ready | Blocked |
| `7-To be reviewed` | Waits for a person | Ready | Blocked |
| `8-Release to prod` | Being released | Ready | Running |
| `9-Approved` | Accepted: the end | Ready | Completed |

Usual order: 0 → 1 → 3 → 5 → 4 → 7 → 8 → 9. The numbers sort the views; they are not the order.

An external tracker's "Done" is the end of the work: `9-Approved`, not `5-Done`.

## Priority

`P0-Critical`, `P1-High`, `P2-Medium` (default), `P3-Low`, `P4-Lowest`.

## Soft delete

A page with `Deleted: true` is deleted for the trackers but kept in the vault. It
is not a `Status`: the last status stays readable, and removing the property
restores the item. Its children are not deleted with it.

## Older labels

Pages from before the numbered labels are read as follows; the dashboards show them only
after `--convert`.

| Property | Older value → label |
| --- | --- |
| `Kind` | `project`, `initiative` → `0-Project` · `idea` → `1-Idea` · `epic` → `10-Epic` · `story` → `11-Story` · `task` → `12-Task` · `bug` → `13-Bug` |
| `Status` | `backlog`, `unstarted` → `1-Not Started` · `blocked` → `2-Blocked` · `in progress` → `3-In progress` · `completed` → `9-Approved` |
| `Priority` | `high` → `P1-High` · `medium` → `P2-Medium` · `low` → `P3-Low` |

`backlog` was also used for mere ideas: set those to `0-Idea` after converting.

## Adding a term

Add a row here and an entry in `config/labels.json` first. A new `Kind` also needs a template, an entry in
`PAGE_TEMPLATES` and `ALLOWED_PARENTS` (`scripts/pm_lib.py`), and a view in
`templates/project-base.md`.
