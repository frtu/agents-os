# Implementation Plan: Jira Scoped Pull & Sprint

**Feature ID:** `013-jira-scoped-pull` · **Spec:** [`spec.md`](spec.md)
**Last Updated:** 2026-12-28

## Constitution Check

- [x] P1 Human first — filters only narrow what is read; nothing new is written to Jira.
- [x] P2 Planning/Runtime/History — `sprint` is planning information, pulled only.
- [x] P3 Thin routers — handlers pass the filter to `JiraSyncService`; JQL is built in
  `extensions/jira/scope.py`.
- [x] P4 / P5 — engine and providers not affected.
- [x] P6 Contract lockstep — Story `sprint` in `domain/models.py` and `domain.ts`.
- [x] P7 Spec first · P8 Tested — offline: fake port, `httpx.MockTransport`, the real
  skill on temporary workspaces.
- [x] P9 Error transparency — a refused filter names its value; a failed bulk read falls
  back to single reads, which report their own errors.
- [x] P10 Simplest thing — the reconciliation rules are unchanged; the run only reads less,
  and reads it in bulk.
- [x] P11 Ubiquitous language — Sprint.

## Components

| Component | Change |
| --- | --- |
| `extensions/jira/scope.py` (new) | `ScopeFilter`, validation, `build_jql()`, `split_order_by()` |
| `extensions/jira/sync.py` | `pull`/`sync` take a filter; narrow run (FR-6); `_prefetch` by `key in` (FR-7); epic sub-tasks (FR-4); `sprint` on Stories (FR-10) |
| `extensions/jira/http.py` | sprint field: configured, discovered by `GET /field`, or by shape (FR-9) |
| `extensions/jira/config.py` | `JIRA_SPRINT_FIELD` |
| `extensions/jira/models.py`, `router.py` | filter fields on pull/sync bodies; `GET /jira/jql` |
| core `Story`, `Store.create_story` | optional `sprint` |
| `extensions/obsidian/*` | `Sprint` read from and written to notes |
| skill `project-management` 0.11.0 | `Sprint` on story/bug pages, settable, in the Stories views |
| skill `jira-sync` 0.2.0 | slice imports by sprint / time frame / epic with `/jira/jql`; ask for the sprint field |

## Test Plan

`backend/tests/test_jira_scope.py`: AC-1 … AC-10 (fake port, mock transport, skill on a
temporary workspace for AC-10). Skill `scripts/test_pm_lib.py`: AC-11. Full backend suite,
skill tests, frontend typecheck/build.
