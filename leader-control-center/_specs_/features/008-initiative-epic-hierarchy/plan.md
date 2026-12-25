# Implementation Plan: 008 — Initiative and Epic Hierarchy

**Feature ID:** `008-initiative-epic-hierarchy` · **Spec:** [`spec.md`](spec.md)
**Status:** Approved
**Created:** 2026-12-25 · **Last Updated:** 2026-12-25

## Constitution Check

- [x] P2 Planning only; runtime untouched
- [x] P3 No CRUD route added; Epics arrive through the import command
- [x] P6 `models.py`, `domain.ts` and `rest-api.md` change together
- [x] P7, P8 FR/AC cited; offline tests plus a live Postgres one
- [x] P9 Refusals and skips name the cause
- [x] P10 One rule for the parent, no migration

P1, P4, P5 and P11: unaffected.

## Components

- **domain/models.py** — `Epic` resource replaces the store's `EpicRow`; `epics`
  on `InitiativeSummary` and `InitiativeBoardView`.
- **infra/store.py** — `initiative_id_of(parent)` is the one place that resolves
  an Epic or Initiative id; `stories_of(initiative)`; `create_epic`.
- **infra/db.py, pg.py** — Epics persist like every other aggregate. `parent_id`
  (migration V4) already reads the Story's `epic_id`: no new migration.
- **extensions/jira** — syncs `epics` instead of `initiatives`.
- **skills/management** — `epics` reads the new list.

## Test Plan

`tests/test_initiative_epics.py` (AC-1 to AC-7), `test_pg_storage.py` (AC-8).
