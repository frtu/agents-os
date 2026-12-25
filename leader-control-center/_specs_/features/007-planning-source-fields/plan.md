# Implementation Plan: 007 — Planning Source Fields

**Feature ID:** `007-planning-source-fields` · **Spec:** [`spec.md`](spec.md)
**Status:** Approved
**Created:** 2026-12-25 · **Last Updated:** 2026-12-25

## Constitution Check

- [x] P2 Planning fields only; links never bump the version
- [x] P3 No new CRUD route; import stays a business command
- [x] P4 No engine concept involved
- [x] P6 `models.py` and `domain.ts` change together
- [x] P7, P8 FR/AC cited; offline tests, plus a live Postgres test that skips
- [x] P9 Skips state their reason
- [x] P10 Generated columns: no second write path

P1, P5 and P11: unaffected.

## Components

- **domain/models.py** — `ExternalLink`; `source`, `eta`,
  `external_link` on Initiative, Story, Task; description, priority, assignee on Task.
- **infra/store.py** — create commands accept an id and the source fields; `create_task`.
- **migration/V3** — `GENERATED ALWAYS AS … STORED` columns computed from
  `data`. The full-snapshot save is unchanged and the columns cannot drift. They
  are read-only in SQL.
- **migration/V4** — `parent_id`, generated the same way. Not a foreign key:
  every save rewrites the whole table, and the parent's collection depends on
  the row's own.
- **migration/V5** — renames to `eta` in documents and column; sets epic sources.
- **extensions/jira** — `links.py` reads and writes the link on the item;
  `repository.py` (`ext_jira`) is removed; `sync.py` imports sub-tasks.

## Test Plan

AC-1 live Postgres (`test_pg_storage.py`); AC-2 to AC-8 offline
(`test_planning_source.py`).

## Risks

- A bad date would make a save fail in Postgres: the model checks the format and
  the column ignores anything not shaped as a date.
- `ext_jira` rows from spec 005 are not read any more. It shipped the same day;
  the one known database was converted by hand.
