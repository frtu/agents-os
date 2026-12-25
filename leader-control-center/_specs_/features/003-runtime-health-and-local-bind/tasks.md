# Tasks: Runtime Health Probes & Local-Only Bind

**Feature ID:** `003-runtime-health-and-local-bind` · **Plan:** [`plan.md`](plan.md)
**Last Updated:** 2026-12-25

## Legend

- `[ ]` pending · `[x]` done
- `[P]` parallelizable

## Spec

- [x] T001 Write `spec.md`, `plan.md`, `tasks.md`; amend observability,
  deployment and `api/rest-api.md`.

## Backend

- [x] T010 `Database.ping()` (FR-3)
- [x] T011 `ControlCenter.readiness()` (FR-3, FR-4)
- [x] T012 Probe schemas + `api/routers/ops.py` outside `/api/v1` (FR-1, FR-2, FR-5)
- [x] T013 `HOST` default `127.0.0.1`; non-loopback warning in lifespan (FR-6, FR-7)

## Scripts & docs

- [x] T020 [P] `backend/start.sh`: loopback default, warning, probe endpoints,
  `status` probes `/health`; root `start.sh` help (FR-7, FR-8)
- [x] T021 [P] `.env.example`, `backend/README.md`, `getting-started.md`

## Validation

- [x] T030 `tests/test_health.py` (AC-1–AC-6), `tests/test_start_script.py` (AC-7)
- [x] T031 Full backend suite green (`uv run --extra dev pytest`)
