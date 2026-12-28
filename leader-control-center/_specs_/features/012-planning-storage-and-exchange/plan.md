# Implementation Plan: Planning Storage & Exchange

**Feature ID:** `012-planning-storage-and-exchange` · **Spec:** [`spec.md`](spec.md)
**Created:** 2026-12-27 · **Last Updated:** 2026-12-27

## Constitution Check

- [x] P1 Human first — export is listed and confirmed before anything is created.
- [x] P2 Planning/Runtime/History — `progress` is planning information; an execution's
  column wins, and no runtime code writes it.
- [x] P3 Thin routers · P4 / P5 — engine and providers not affected.
- [x] P6 Contract lockstep — `progress`, `priority` in `domain/models.py` and `domain.ts`.
- [x] P7 Spec first · P8 Tested — offline, the real skill on temporary workspaces.
- [x] P9 Error transparency — unknown names and unusable settings are named.
- [x] P10 Simplest thing — the sync code is unchanged in its rules; notes are presented to
  it behind the interface it already uses.
- [x] P11 Ubiquitous language — Progress, Priority.

## Components

- **domain** — `Progress`, `PlanningPriority`; `board.column_for` (FR-1, FR-2).
- **migration/V6** — documents converted, `priority` column becomes text (FR-2).
- **skills/project-management** — `config/labels.json`, `--with`, `--title`, `--convert`,
  folder rule (FR-3, FR-8, FR-9).
- **extensions/jira/mapping.json, mapping.py** — tracker names → core (FR-4, FR-11).
- **extensions/together/notes.py** — `NoteStore`, `NoteLinks`: notes behind the interface
  the sync uses. The baseline of each linked note is a row of the application store.
- **extensions/together** — picks the side: storage for new items, holder for the others.

## Test Plan

`tests/test_exchange.py` (all ACs but AC-3, AC-9: `tests/test_obsidian.py`), the migration
in `tests/test_pg_storage.py`, the skill's unit tests and evals.
