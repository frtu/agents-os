# Feature Specification: Runtime Health Probes & Local-Only Bind

**Feature ID:** `003-runtime-health-and-local-bind`
**Status:** Draft
**Created:** 2026-12-25 · **Last Updated:** 2026-12-25

**Amends:** [observability/observability.md](../../observability/observability.md) (Health & Readiness) ·
[deployment/deployment.md](../../deployment/deployment.md) (Environments → Local) ·
[api/rest-api.md](../../api/rest-api.md) (Operational probes, Status codes)

## Summary

Operators and the local start script need to know two things about a running
backend: *is the process serving* (liveness) and *can it do its job right now*
(readiness). Today neither question has an answer short of calling a business
endpoint. This feature adds a liveness probe and a readiness probe that names
each dependency and why it failed, and makes the backend listen on the local
machine only unless the operator opts in — the API has no authentication yet,
so exposing it to the network must be a deliberate, visible choice.

## Goals

- A cheap liveness answer that never depends on anything but the process.
- A readiness answer listing every dependency the running configuration uses,
  with the actual cause of any failure.
- The backend is reachable only from the local machine by default.
- The local start script can tell "process running" from "API answering".

## Non-Goals

- Authentication or authorization (see [auth/auth.md](../../auth/auth.md)).
- Probing a remote workflow engine — no remote engine adapter exists yet; when
  one lands it adds its own readiness check under FR-3.
- Metrics, tracing, or alerting.
- Probes in the React frontend or the backend console.

## User Scenarios

- **Scenario 1 — Is it up?** As an operator, when I ask the backend for its
  liveness, it answers immediately that it is alive, even if its storage is
  failing, so a supervisor restarts the process only when the process itself
  is dead.
- **Scenario 2 — Can it work?** As an operator, when storage is broken, the
  readiness answer says *not ready* and names storage with the error it hit,
  so I fix the right thing.
- **Scenario 3 — Safe by default.** As a developer starting the backend on a
  laptop, it listens on the local machine only; when I explicitly bind it to
  all interfaces, the startup output warns me that the API has no
  authentication.
- **Scenario 4 — Start script status.** As a developer, `start.sh status`
  tells me whether the background backend is not only running but answering.

## Functional Requirements

- **FR-1:** The backend MUST expose a **liveness probe** that reports *alive*
  whenever the process can serve a request, without consulting storage or any
  other dependency.
- **FR-2:** The backend MUST expose a **readiness probe** that reports *ready*
  only when every dependency check passes, and *not ready* otherwise. A
  not-ready answer MUST be distinguishable by status alone (no body parsing).
- **FR-3:** The readiness answer MUST list each dependency check by name with
  its outcome and a human-readable detail. A failed check's detail MUST carry
  the actual cause (P9). The checks are: **storage** (the durable store can
  answer a trivial query; reports in-memory when not durable) and **engine**
  (the workflow engine in use is reachable; the in-process simulation engine is
  always reachable).
- **FR-4:** A failing dependency MUST NOT make the liveness probe fail or crash
  the API (Availability NFR).
- **FR-5:** The probes are operational, not business surfaces: they live
  outside the versioned business API path, need no authentication, expose no
  workflow-engine concepts (P4), and are not part of the frontend contract.
- **FR-6:** The backend MUST bind to the local loopback address by default.
  Binding to any other address is opt-in configuration.
- **FR-7:** When bound to a non-loopback address, the backend and the start
  script MUST log a warning at startup stating that the API has no
  authentication.
- **FR-8:** The start script's `status` command MUST report, for a running
  backend, whether its liveness probe answers; its endpoint list MUST include
  both probes.

## Key Entities & Concepts

- **Liveness** — the process is serving.
- **Readiness** — the process and every dependency it needs are usable.
- **Dependency check** — one named check (`storage`, `engine`) with an outcome
  (`ok` / `fail`) and a detail.

## Commands, Queries & Events

Queries only: `liveness`, `readiness`. No commands, no events.

## Constraints & Assumptions

- Constitution P3 (thin routers through the application facade), P4 (no engine
  concepts on the wire), P8 (offline tests), P9 (failure detail carries the
  cause).
- Assumes a single backend process; probes describe that process only.

## Acceptance Criteria

- [ ] AC-1: The liveness probe answers *alive* with a success status (FR-1).
- [ ] AC-2: With healthy storage, the readiness probe answers *ready* with a
  success status and lists `storage` and `engine` as `ok` (FR-2, FR-3).
- [ ] AC-3: When storage fails, the readiness probe answers *not ready* with a
  service-unavailable status, `storage` is `fail` and its detail contains the
  storage error, while the liveness probe still answers *alive* (FR-2–FR-4).
- [ ] AC-4: The probes are not under the business API path and their bodies
  carry no workflow-engine identifiers (FR-5).
- [ ] AC-5: With no bind address configured, the backend's default bind is the
  loopback address (FR-6).
- [ ] AC-6: Bound to `0.0.0.0`, startup logs a no-authentication warning; bound
  to loopback, it does not (FR-7).
- [ ] AC-7: `start.sh status` reports the liveness result for a running backend,
  and its endpoint list names both probes (FR-8).

## Open Questions

None.

## Review Checklist

- [x] No implementation details (how) leaked into this spec.
- [x] Every requirement is testable and has an id.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with [`constitution.md`](../../constitution.md).
- [x] Every amended area spec is listed under **Amends**.
