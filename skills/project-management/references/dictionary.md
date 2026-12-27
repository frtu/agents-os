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
| **Portfolio** | Workspace | Top-level boundary that owns initiatives | The workspace folder holding the vault. Its page is the workspace `README.md`; no `Kind` | none | `portfolio-page.md` (tracker section) |
| **Initiative** | Project | A business outcome. The object leaders follow; groups epics, decisions and history | `Kind: project`, note `initiative-{slug}.md` in its own folder (or `product-{line}/` with `--product-line`) | Portfolio (implied by the folder) | `project-page.md` |
| **Epic** | | Planning container for stories serving one initiative; about one month | `Kind: epic`, note `epic-{slug}.md` in its own folder | Initiative | `epic-page.md` |
| **Story** | Deliverable | A business deliverable, with acceptance criteria | `Kind: story`, note `story-{slug}.md` next to its parent | Epic, or Initiative when there is no epic | `story-page.md` |
| **Bug** | Defect | A story that corrects a defect | `Kind: bug`, note `bug-{slug}.md` next to its parent | Same as a story | `story-page.md` |
| **Task** | Sub-task | A unit of planned work: what, never how | `Kind: task`, note `task-{slug}.md` next to its parent | Story or bug | `task-page.md` |
| **Idea** | | A notion not planned yet; becomes an initiative by changing its `Kind`. Not in the domain model | `Kind: idea` | none | none |

**Project or Initiative?** Same thing. Say *initiative* when talking about the
outcome; the stored value is always `project`, because dashboards filter on it.
The script accepts `--kind initiative` and writes `Kind: project`.

## Supporting terms

| Term | Meaning | In the vault |
| --- | --- | --- |
| **Assignee** | Person or team accountable for the item. From an external tracker: its assignee's display name, never the reporter | `Owner`, linked to the person's member page when there is one |
| **Collaborator** | Contributes, not accountable. Not in the domain model | `Collaborators` |
| **ETA** | Expected completion date | `Due-date` |
| **External link** | The matching item in an external tracker | `Ref link` |
| **Acceptance criteria** | Conditions that define completion | Section of a story, bug or task |
| **Dependency** | Something that must come first. Informational | `Dependencies` section |
| **Product line** | Product the item belongs to; it outlives any initiative | `Product` (links to the product page), and the tag `project/active/{product-name}`. Template: `product-page.md` (tracker section) |

An external tracker maps the same way: its project is an Initiative, its epic
an Epic, its sub-task a Task, and any other issue a Story (or a Bug).

## Placement convention

The wiki schema's `projects/` folders name pages after their kind; the parent
decides the folder. `scripts/pm_lib.py` implements it (`KIND_PREFIXES`,
`prefixed_stem()`, `placement()`); the orchestrator applies it on every create.

| Kind | Prefix | Folder |
| --- | --- | --- |
| project (initiative) | `initiative-` | its own: `initiative-{slug}/initiative-{slug}.md`; `product-{slug}/` with `--product-line` |
| epic | `epic-` | its own: `epic-{slug}/epic-{slug}.md` |
| story / bug | `story-` / `bug-` | next to the parent note (the epic's folder, else the initiative's) |
| task | `task-` | next to the parent note (the story's or bug's folder) |

The slug is the kebab-case name; a page keeps links by stem, so `Parent` and
`Project` hold the prefixed stems of the parent and initiative. Pages written
before the convention (plain names, one flat folder) still resolve: `--set`,
`--delete` and `--parent` accept either form.

## Status

The domain model separates the planning state (Draft, Ready, Archived;
Cancelled for a task) from execution. A page has one `Status`, which covers both:

| `Status` | Planning state | Board column |
| --- | --- | --- |
| `backlog` | Draft | none |
| `unstarted` | Ready | Ready |
| `in progress` | Ready | Running |
| `blocked` (optional) | Ready | Blocked |
| `completed` | Ready, then Archived | Completed |

## Soft delete

A page with `Deleted: true` is deleted for the trackers but kept in the vault. It
is not a `Status`: the last status stays readable, and removing the property
restores the item. Its children are not deleted with it.

## Older labels

Numbered labels from earlier note templates, and the value to use now. The
dashboard does not recognise the old ones.

| Property | Older label → value |
| --- | --- |
| `Kind` | `0-Project`, `1-Initiative` → `project` · `1-Idea` → `idea` · `10-Epic` → `epic` · `11-Story` → `story` · `12-Task` → `task` · `13-Bug` → `bug` |
| `Status` | `1-Not Started` → `unstarted` · `2-Blocked` → `blocked` · `3-In progress` → `in progress` · `5-Done` → `completed` |
| `Priority` | `P0-Critical`, `P1-High` → `high` · `P2-Medium` → `medium` · `P3-Low`, `P4` → `low` |
| `Due` | → `Due-date` |

## Adding a term

Add a row here first. A new `Kind` also needs a template, an entry in
`PAGE_TEMPLATES` and `ALLOWED_PARENTS` (`scripts/pm_lib.py`), and a view in
`templates/project-base.md`.
