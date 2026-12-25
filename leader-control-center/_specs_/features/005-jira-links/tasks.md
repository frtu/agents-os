# Tasks: 005 — Jira Links and Sync

**Feature ID:** `005-jira-links` · **Plan:** [`plan.md`](plan.md)
**Last Updated:** 2026-12-25

## Legend

- `[ ]` pending · `[x]` done
- `[P]` parallelizable

## Spec

- [x] T001 `spec.md` (with the 2026-12-25 amendment), `plan.md` and `tasks.md`. Amend
  `api/rest-api.md`, `api/realtime.md`, `deployment/deployment.md`,
  `domain/domain-model.md` and `backend/storage.md`.

## Backend

All backend work lives in `backend/app/extensions/jira/`; no core module changes.

- [x] T010 `models.py`: subclassed wire types (`JiraStory(Story)`, …), extended
  bodies, `Assignee`, `JiraLink`, the sync report (FR-8, FR-19, FR-21)
- [x] T011 `repository.py`: the `ext_jira` sidecar table on SQLite and Postgres (FR-10)
- [x] T012 `config.py` + `links.py`: settings, attach/detach/find, decoration (FR-1…FR-9, FR-13, FR-14, FR-20); assignee is core (spec 006)
- [x] T013 `sync.py`: `JiraPort` + `JiraSyncService`: pull, push, sync, dry run, report (FR-15…FR-19, FR-22, FR-23)
- [x] T014 [P] `http.py`: `HttpJira` adapter for cloud and server (FR-14)
- [x] T015 `control_center.py` (`JiraControlCenter(ControlCenter)`), `router.py`,
  `install()` + `main.py`: route replacement and lifespan wrap (FR-11)
- [x] T016 `.env.example`, and the backend README configuration table, endpoints and launch

## Frontend

- [x] T020 `types/jira.ts`: extension types extending `types/domain.ts`, which is unchanged (P6)

## Skill

- [x] T025 `skills/management`: `jira-links` and `jira` concepts; `jiraKey`/`jiraUrl` on rows (FR-12)

## Validation

- [x] T030 `tests/test_jira.py`: AC-1…AC-24 (offline, FakeJira + MockTransport)
- [x] T031 Full backend suite, frontend typecheck
