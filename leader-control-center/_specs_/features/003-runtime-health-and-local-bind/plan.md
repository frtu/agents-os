# Implementation Plan: Runtime Health Probes & Local-Only Bind

**Feature ID:** `003-runtime-health-and-local-bind` · **Spec:** [`spec.md`](spec.md)
**Status:** Draft
**Created:** 2026-12-25 · **Last Updated:** 2026-12-25

## Constitution Check

- [x] P1 Human first — not affected (no pauses, no decisions).
- [x] P2 Planning/Runtime/History — probes are read-only; nothing is mutated.
- [x] P3 Thin routers — `api/routers/ops.py` calls `ControlCenter.readiness()`;
  it imports neither `app.infra` nor `app.workflow`.
- [x] P4 Engine independence — the engine check reports a neutral detail
  ("in-process simulation"); no WorkflowId/RunId/task queue on the wire.
- [x] P5 Provider independence — not affected.
- [x] P6 Contract lockstep — probe models live in `api/schemas.py` (camelCase
  `Schema` base) and are **not** part of `types/domain.ts`: the frontend never
  calls them (spec FR-5). `api/rest-api.md` documents them.
- [x] P7 Spec first — this folder; code cites `spec 003 FR-n`.
- [x] P8 Tested — offline `TestClient` tests + shimmed `start.sh` test.
- [x] P9 Error transparency — a failed check's `detail` is the exception text.
- [x] P10 Simplest thing — two GET routes, one facade method, one config default.
- [x] P11 Ubiquitous language — "liveness", "readiness", "dependency check".

## Technical Context

- **Backend:** FastAPI · Pydantic v2 · SQLite (`infra/db.py`)
- **Scripts:** `backend/start.sh`, `start.sh`, `scripts/start-lib.sh`
- **Area specs:** observability (Health & Readiness), deployment, rest-api.

## Components

- **infra/db.py** — `Database.ping()`: `SELECT 1` under the lock; raises on failure.
- **application/service.py** — `ControlCenter.readiness() -> list[(name, ok, detail)]`:
  `storage` (ping, or "in-memory (not durable)" when `store.db is None`) and
  `engine` (`"in-process simulation"`). Exceptions are caught per check and
  their text becomes the detail (FR-3, FR-4).
- **api/schemas.py** — `Liveness {status}`, `DependencyCheck {name, status, detail}`,
  `Readiness {status, checks}`.
- **api/routers/ops.py** — `GET /health`, `GET /ready`; mounted **without** the
  `/api/v1` prefix (FR-5). `/ready` returns 503 when any check fails (FR-2).
- **config.py** — `HOST` default `127.0.0.1` (FR-6); `Settings.is_loopback`.
- **main.py** — lifespan logs a WARNING when not loopback (FR-7); includes the
  ops router.
- **backend/start.sh** — `HOST` default `127.0.0.1`; warning when not loopback;
  endpoint list adds Health/Ready; `status` probes `/health` with `curl` when the
  backend is running (FR-7, FR-8). **start.sh (root)** help text default.
- **.env.example / README / getting-started.md** — `HOST=127.0.0.1` + note.

## Interfaces / Contracts

| Method | Path | Body | Returns | FR |
| ------ | ---- | ---- | ------- | -- |
| `GET` | `/health` | — | `200 {"status":"ok"}` | FR-1, FR-4, FR-5 |
| `GET` | `/ready` | — | `200 {"status":"ready","checks":[…]}` · `503 {"status":"not_ready","checks":[…]}` | FR-2, FR-3, FR-5 |

`checks[]` item: `{"name":"storage"|"engine","status":"ok"|"fail","detail":"…"}`.

## Test Plan

| AC | Test |
| -- | ---- |
| AC-1 | `tests/test_health.py::test_liveness_ok_ac1` |
| AC-2 | `tests/test_health.py::test_readiness_ready_ac2` |
| AC-3 | `tests/test_health.py::test_readiness_storage_failure_ac3` (monkeypatched `Database.ping`) |
| AC-4 | `tests/test_health.py::test_probes_outside_business_api_ac4` |
| AC-5 | `tests/test_health.py::test_default_bind_is_loopback_ac5` |
| AC-6 | `tests/test_health.py::test_non_loopback_bind_warns_ac6` (caplog) |
| AC-7 | `tests/test_start_script.py::test_status_probes_liveness_ac7` (shim `curl`) |

## Open Technical Choices

None.
