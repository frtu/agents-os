# Implementation Plan: 009 — Obsidian Workspaces

**Feature ID:** `009-obsidian-workspaces` · **Spec:** [`spec.md`](spec.md)
**Status:** Approved
**Created:** 2026-12-27 · **Last Updated:** 2026-12-27

## Constitution Check

- [x] P2 Notes are planning only; no runtime state is written to them.
- [x] P3 Thin routers: one `ObsidianControlCenter` call each. The extension's
  epic and task routes are resource-shaped at the user's request (CRUD).
- [x] P4 No engine concept.
- [x] P6 Wire models are the core ones; only the status model is new. The
  frontend needs no change.
- [x] P8 Tests run the real skill offline, on temporary workspaces.
- [x] P9 The skill's own message is kept in every error.
- [x] P10 No imitation of missing skill operations.
- [x] P11 Terms follow the skill's dictionary and the domain model.

## Technical Context

`skills/project-management` (same repository) offers:

| Need | Skill entry point |
| --- | --- |
| create | `scripts/project-management.sh NAME --kind --parent --owner --json` |
| retrieve | `scripts/pm_lib.py`: `scan_vault()`, `property_of()`, `label_of()` (Owner) |
| modify | `… NAME --set KEY=VALUE --json` |
| soft delete | `… NAME --delete --json` (`Deleted: true`), read with `is_deleted()` |

## Architecture Overview

```text
app.extensions.obsidian.main:app = install(app.main.create_app())
  install(): mount /obsidian routes, map NotAvailable → 501 and SkillError → 502,
             override the get_control_center dependency so any route accepts
             ?workspace=, wrap the core lifespan
  lifespan : core ControlCenter → ObsidianControlCenter.extend(core, planning)

extensions/obsidian/
  config.py          ObsidianConfig.from_env(), workspace resolution (FR-1, FR-2)
  skill.py           ProjectManagementSkill: the only module touching the skill (FR-3)
  planning.py        ObsidianPlanning(config, skill, workspace): notes ↔ planning items
  control_center.py  ObsidianControlCenter(ControlCenter): same signatures
  models.py          epic / task bodies, status
  router.py          /obsidian routes
```

No core module changes, and no core route is replaced (the response models are
the core ones), unlike the Jira extension.

## Interfaces / Contracts

| Method | Path | Returns | FR |
| --- | --- | --- | --- |
| (core planning routes) | unchanged, optional `?workspace=` | unchanged | FR-9 |
| `GET` | `/obsidian/status` | `ObsidianStatus` | FR-11 |
| `GET` | `/obsidian/{collection}?parentId=` | items | FR-5 |
| `GET` | `/obsidian/{collection}/{id}` | item | FR-5 |
| `POST` | `/obsidian/epics`, `/obsidian/tasks` | `Epic`, `Task` (201) | FR-4 |
| `PATCH` | `/obsidian/epics/{id}`, `/obsidian/tasks/{id}` | `Epic`, `Task` | FR-12 |
| `DELETE` | `/obsidian/epics/{id}`, `/obsidian/tasks/{id}` | `204` | FR-13 |

Errors: `404`, `409`, `422`, `501` (title *Not Available*), `502`.

## Test Plan

`backend/tests/test_obsidian.py`, one test (or more) per AC, named `…_acN`.

## Alternatives Considered

- Editing notes in the backend: would give the format a second owner. Modify and
  soft delete were added to the skill instead (2026-12-27).
- Deleting children with their parent: one call would hide work nobody named.
- Dropping unrecordable fields silently: hides data loss (P9).
- Refusing an assignee that has an account id (until 2026-12-27): every Jira
  assignee has one, so none could be recorded. The id is dropped, as documented
  in FR-14, and the response shows it.
- Matching member pages in the backend: the skill owns the note format, and its
  users would not get the links.
- Creating, then setting `Owner` in a second run: a failure in between leaves a
  note without its owner. The skill takes `--owner` on create instead.

## Risks & Mitigations

- The skill changes its output → every use is in `skill.py`; tests run it for real.
- A name read as a command option → passed after `--`, and no shell is used.
- A workspace name escaping the base path → only direct child folders resolve.
