---
name: project-management
description: >
  Create Obsidian project pages and the one-big-base dashboard that gathers
  every project into a single Bases view. Use when the user says "create a
  project page", "new project in Obsidian", "gather all my projects into a
  base", "project dashboard", "obsidian base for projects", or wants a
  project-management scaffold inside an Obsidian vault. Differs from
  /second-brain-ingest (turns existing sources into wiki pages; this skill
  scaffolds a running PM system) and /bootstrap-python (creates a code
  project, not a PM system).
allowed-tools: Bash Read Glob Grep Write Edit Skill
version: 0.1.0
---

# Project Management — Obsidian project pages + one-big-base dashboard

Scaffold a project-management system inside an Obsidian vault using the Bases
core plugin: one note per project (typed frontmatter properties), one `.base`
file whose vault-wide filter gathers **all** projects into a dashboard view,
and per-project embedded views. Schema and recipe grounded in the ingested
knowledge: [[project-management]], [[pm-dashboard]], [[build-pm-dashboard]].

Good output: notes carry the full property schema so the base's filters,
formulas and dropdowns work; the base file scopes the whole vault with
`Kind` filtering (no folder scoping); every project note gets its own dynamic
ecosystem via an embedded view.

## Files

| File | Load when |
| --- | --- |
| `references/templates/project-page.md` | Always before creating a project page |
| `references/templates/project-base.md` | Always before creating or updating the `.base` file |
| `references/schema.md` | When the user asks for different/extra properties or statuses |
| `references/usage.md` | Before the first script run in a session: options, statuses, exit codes |
| `references/cases/README.md` | Only when adapting the scaffold to an unfamiliar vault layout |

## Process

1. **Collect the inputs.** From the request, never by asking when it is clear:
   - **Project name(s)** — one page per project.
   - **Vault root** — the folder containing `.obsidian/`; default `.`.
   - **Notes folder** — where project notes live; default
     `vault/wiki/projects/` when it exists, else `projects/`.
   - **Schema choice** — default properties per [[project-template]];
     deviations are a case for `references/schema.md`.

2. **Scaffold.** Run the orchestrator, which renders the project page(s),
   the `.base` dashboard file (if absent), and reports the vault state:

   ```bash
   <skills-dir>/project-management/scripts/project-management.sh \
       "<Project A>" ["<Project B>" ...] [--vault <dir>] [--notes-dir <dir>] \
       [--dry-run] [--json]
   ```

   Use `--json` and branch on each item's `status`:

   | Status | What you do |
   | --- | --- |
   | `written` | Report the path and the properties set |
   | `skipped-exists` | Page already exists. Re-run with `--force` only on the user's request |
   | `base-written` / `base-exists` | Dashboard file created / already present; report its path |
   | `error` | Show `detail`; don't guess a fix |

3. **Verify the wiring.** Open the base in Obsidian (or ask the user to): the
   dashboard view must list every project note, and an embedded view inside a
   project note must list only that project's tasks. If a note is missing from
   the dashboard, its frontmatter is missing the `Kind: project` property —
   the filter is property-presence, not folder location.

4. **Fill the page body.** The script renders the skeleton; the agent fills
   the judgement sections (goal, scope, links) per the template's guidance.

## Rules

- **Scripts do the mechanical work.** Never hand-write frontmatter or base
  YAML when the script can render it; edit
  `references/templates/*.md` to change the format, not the scripts.
- **Never overwrite silently.** `--force` only on the user's request.
- **One base, many views.** Aggregate by filtering on the `Kind` property
  across the whole vault; never scaffold per-folder bases.
- **Schema is frontmatter-first.** Property types live in the project
  template's frontmatter; a property created from inside a base is a formula
  only.
- **Wiki pages are the source of truth** for the why; this skill only
  scaffolds the system.

## Chaining

- `/second-brain-ingest`: ingest meeting/project sources into the wiki.
- `/change-management-1-stage`: stage the new pages when the user asks.
