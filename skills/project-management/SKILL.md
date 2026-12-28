---
name: project-management
description: >
  Create Obsidian pages for projects (initiatives), epics, stories, bugs and
  tasks, modify or soft-delete them, and build the one-big-base dashboard that gathers them into a single Bases
  file. Use when the user says "create a project page", "new initiative",
  "add an epic / story / bug / task", "change the status / owner / due date / sprint of a project or story", "delete an epic",
  "portfolio page", "workspace page", "embed the trackers in
  the workspace page or a product page", "new project in Obsidian", "gather all my projects into a
  base", "project dashboard", "obsidian base for projects", or wants a
  project-management scaffold inside an Obsidian vault. Differs from
  /second-brain-ingest (turns existing sources into wiki pages; this skill
  scaffolds a running PM system) and /bootstrap-python (creates a code
  project, not a PM system).
allowed-tools: Bash Read Glob Grep Write Edit Skill
version: 0.12.0
---

# Project Management — Obsidian project pages + one-big-base dashboard

Scaffold a project-management system inside an Obsidian vault using the Bases
core plugin: one note per work item (typed frontmatter properties), one `.base`
file whose vault-wide filter gathers **all** of them into dashboard views, and
an embedded view of its own items in each project, epic, story and bug. Schema and recipe grounded in the ingested
knowledge: [[project-management]], [[pm-dashboard]], [[build-pm-dashboard]].

Good output: notes carry the full property schema so the base's filters,
formulas and dropdowns work; the base file scopes the whole vault with
`Kind` filtering (no folder scoping); every project note gets its own dynamic
ecosystem via an embedded view.

## Placement convention

Notes land in `notes-dir/` following the wiki schema's `projects/` convention —
the kind is the filename prefix, the parent decides the folder:

| Kind | Placement | Example ("Raised Beds" in "Plan a Garden") |
| --- | --- | --- |
| project / initiative | `initiative-{slug}/initiative-{slug}.md` — or `product-{line}/` with `--product-line` | `initiative-plan-a-garden/initiative-plan-a-garden.md` |
| epic | its own `epic-{slug}/` subfolder of the notes dir | `epic-raised-beds/epic-raised-beds.md` |
| story / bug | the folder of its epic, else of its initiative | `epic-raised-beds/story-…` or `initiative-plan-a-garden/bug-…` |
| task | the folder of its story's or bug's epic | `epic-raised-beds/task-…` |

`{slug}` is kebab-case without special characters; `Parent` and `Project` link by
stem and show the full title (`[[epic-raised-beds|Raised Beds]]`).

Every note's stem (hence its id in tools that read the vault) is the prefixed
one; `--set`/`--delete` accept both the plain name and the stem. A story or bug
with no epic — the parent is the project itself — sits in the initiative's
folder.

## Files

| File | Load when |
| --- | --- |
| `references/dictionary.md` | When choosing a kind or a parent, or when a term is unclear (project, initiative, portfolio, epic…) |
| `references/templates/project-page.md` | Always before creating any page: it owns the shared frontmatter |
| `references/templates/epic-page.md` | Before creating an epic |
| `references/templates/story-page.md` | Before creating a story or a bug |
| `references/templates/task-page.md` | Before creating a task |
| `references/templates/project-base.md` | Before creating or changing the dashboard `.base` |
| `references/templates/embed-base.md` | Before embedding a view in a page, or adding or changing a filter |
| `references/templates/portfolio-page.md` | Before creating, naming or adding the trackers to a workspace page |
| `references/templates/product-page.md` | Before adding the trackers to a product page |
| `config/labels.json` | When a `Kind`, `Status` or `Priority` label is needed, or must change |
| `references/schema.md` | When the user asks for different/extra properties or statuses |
| `references/usage.md` | Before the first script run in a session: options, statuses, exit codes |
| `references/cases/README.md` | Only when adapting the scaffold to an unfamiliar vault layout |

## Process

1. **Collect the inputs.** From the request, never by asking when it is clear:
   - **Page name(s)** — one page per item.
   - **Kind and parent** — `project` by default (`initiative` is the same).
     An epic, story, bug or task needs an existing parent; see
     `references/dictionary.md` for which. A project's parent is its workspace page, which
     the script finds; give `--parent` only when it lies elsewhere.
   - **Owner** — the person or team accountable for the item, when known. For an
     item imported from an external tracker, its **assignee** is the `Owner`:
     always carry it over; leave it empty when the item is unassigned.
     Pass the plain name: the script links it to the member page when there is one.
   - **Product line** — the product the item belongs to (`--product-line`), when known.
     Tools filter by it, so for items imported from an external tracker always give
     one: the product the user names, else the tracker project's name. A child
     gets its parent's when you give none. This skill takes a product, not a
     workspace: when another skill hands over a workspace name, that is the value.
   - **Sprint** — for a story or bug, the sprint it is planned in, by name, when known
     (`--with "Sprint=Sprint 12"`). For an item imported from an external tracker,
     always carry its current sprint over (the active one, else the last listed); leave
     it empty when it is in none. Change it with `--set "Sprint=…"`.
   - **Status and priority** — when known (`--with Status=… --with Priority=…`): the labels of
     `config/labels.json`. A tracker's "Done" is `9-Approved`; `5-Done` only means
     development is complete.
   - **Tracker pages** — a workspace page `workspace-{slug}.md` (`--portfolio`) or a product
     page (`--product`), when the user wants trackers embedded there.
   - **Vault root** — the folder containing `.obsidian/`; default `.`.
   - **Notes folder** — where project notes live; default
     `vault/wiki/projects/` when it exists, else `projects/`.
   - **Schema choice** — default properties per [[project-template]];
     deviations are a case for `references/schema.md`.

2. **Scaffold.** Run the orchestrator, which renders the page(s),
   the dashboard and embed `.base` files (if absent), adds the tracker sections, and reports the vault state:

   ```bash
   <skills-dir>/project-management/scripts/project-management.sh \
       "<Name A>" ["<Name B>" ...] [--kind <kind>] [--parent "<Note>"] [--owner "<Name>"] \
       [--product-line "<Line>"] [--vault <dir>] [--notes-dir <dir>] \
       [--portfolio <workspace page>] [--product <page>] [--dry-run] [--json]
   ```

   Use `--json` and branch on each item's `status`:

   | Status | What you do |
   | --- | --- |
   | `written` | Report the path and the properties set |
   | `skipped-exists` | Page already exists. Re-run with `--force` only on the user's request |
   | `base-written` / `base-exists` | Dashboard or embed file created / already present; report its path |
   | `tracker-written` / `tracker-updated` / `tracker-ok` | Section added / refreshed / already current; report the page |
   | `tracker-skipped` | The page has its own section with that heading, or broken markers. Tell the user; don't edit it |
   | `modified` / `deleted` / `unchanged` | Page changed / flagged `Deleted: true` / already so; report the page |
   | `error` | Show `detail`; don't guess a fix |

   **To change or delete existing pages**, name them with `--set` or `--delete`
   instead; nothing is scaffolded:

   ```bash
   …/project-management.sh "<Name>" --set "Status=3-In progress" --set "Owner=<who>"
   …/project-management.sh "<Name>" --set "Product=<Line>"   # repeat for several
   …/project-management.sh "<Name>" --delete      # Deleted: true, the file stays
   ```

   **When a base is reported with "older labels"**, or pages lie flat in the notes folder,
   run `--convert --dry-run`, show the user the result, and run `--convert` once they agree.

3. **Verify the wiring.** Open the base in Obsidian (or ask the user to): the
   dashboard view must list every project note, and an embedded view inside a
   note must list only that note's own items. If a note is missing from
   the dashboard, its frontmatter is missing the `Kind` property —
   the filter is property-presence, not folder location.

4. **Fill the page body.** The script renders the skeleton; the agent fills
   the `[bracketed]` parts per the template's guidance.

## Rules

- **Scripts do the mechanical work.** Never hand-write frontmatter or base
  YAML when the script can render it; edit
  `references/templates/*.md` to change the format, not the scripts.
- **Never overwrite silently.** `--force` only on the user's request.
- **Delete means `Deleted: true`.** Never remove a page file. Children are not
  deleted with it: name them too if the user wants that.
- **Two bases, many views.** One dashboard, one base for embeds. Aggregate by filtering on the `Kind` property
  across the whole vault; never scaffold per-folder bases. The portfolio views
  are the one exception to property filtering: a portfolio is a folder. Its projects are
  listed by `Parent`, so link each project to its workspace page.
- **Placement is the convention, not the filter.** Folders group by initiative
  and product; the bases still filter by `Kind` across the whole vault. Never
  filter or link by folder path.
- **Schema is frontmatter-first.** Property types live in the project
  template's frontmatter; a property created from inside a base is a formula
  only.
- **Wiki pages are the source of truth** for the why; this skill only
  scaffolds the system.

## Chaining

- `/second-brain`: creates the workspace and its index page. Give that page the name, title and
  header of `portfolio-page.md` to make it the Portfolio page. Its refresh leaves the tracker section alone.
- `/second-brain-ingest`: ingest meeting/project sources into the wiki.
- `/change-management-1-stage`: stage the new pages when the user asks.
