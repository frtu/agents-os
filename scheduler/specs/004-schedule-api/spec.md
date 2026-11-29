# Feature Specification: Schedule API

**Feature ID:** `004-schedule-api`
**Status:** Draft
**Created:** 2026-11-29 · **Last Updated:** 2026-11-29
**Builds on:** [`003-schedule-manager`](../003-schedule-manager/spec.md)

> Describes **what** and **why**, never **how**. No tech stack, code, or file layout — those belong in `plan.md`.

## Summary

An HTTP controller that exposes every schedule-manager operation (spec 003) as a REST API,
with interactive documentation so an operator can list, create, modify, toggle, run, soft
delete, restore and inspect schedules from a browser, without writing code.

## Goals

- Every spec 003 operation is reachable over HTTP and usable from the interactive docs page.
- The docs page shows ready-to-send examples for the common recurrences.
- Errors are explicit and machine-readable (not found, conflict, deleted, Temporal unavailable).

## Non-Goals

- Authentication / authorization (the service binds to localhost by default; add auth before
  exposing it).
- Exposing the low-level spec 002 operations (backfill, raw update) over HTTP.

## User Scenarios

- **Scenario 1 — create from the docs page:** I open the interactive docs, pick the "weekly"
  example for create, send it, and get the created schedule with its id and next run.
- **Scenario 2 — duplicate:** sending the same request again returns a conflict naming the
  existing schedule; adding `force=true` creates a second one.
- **Scenario 3 — lifecycle:** I deactivate, run now, soft delete, list deleted and restore a
  schedule, each with one call.
- **Scenario 4 — Temporal down:** the service still starts and its health check passes;
  schedule calls answer "service unavailable" instead of crashing.

## Functional Requirements

- **FR-1:** The service serves interactive API docs at `/api` (plus ReDoc, the OpenAPI schema and
  a liveness probe), and its base URL redirects to the docs.
- **FR-2 (read):** List schedules with a status filter (`active` default, `inactive`, `all`);
  list soft-deleted schedules; get one schedule by id (soft-deleted included).
- **FR-3 (create):** Create a schedule from a request body, with an optional `force` flag. The
  docs page offers examples for at least weekly, monthly on the Nth weekday, daily on weekdays,
  interval and raw cron. Success answers "created".
- **FR-4 (modify):** Partially modify a schedule by id with an optional `force` flag.
- **FR-5 (toggle):** Activate, deactivate, or set the active state of a schedule by id.
- **FR-6 (run now):** Start one run of a schedule immediately; answers "accepted".
- **FR-7 (soft delete / restore):** Soft delete by id with an optional reason (the HTTP delete
  of a schedule is always the soft delete); restore by deleted or original id with an optional
  active state.
- **FR-8 (executions):** Get one schedule's execution report (recent runs, upcoming runs, next
  run) with limits; get the overview for a status filter.
- **FR-9 (errors):** Unknown schedule → 404; conflict → 409 with the conflicting schedules;
  operation on a soft-deleted schedule → 409; other manager refusals → 400; invalid input →
  422; Temporal unreachable → 503. Error bodies carry an error code and a message.
- **FR-10 (availability):** The service starts and its liveness probe answers even when Temporal
  is unreachable; the connection is made on first use and retried on later calls.

## Key Entities

Reuses spec 003: schedule request, schedule changes, schedule view, execution report.

## Constraints & Assumptions

- Binds to `127.0.0.1:8000` by default (`APP_HOST` / `APP_PORT`); no auth.

## Acceptance Criteria

- [ ] AC-1 (FR-1): `/api` renders the docs; `/` redirects there; `/health` answers ok.
- [ ] AC-2 (FR-2..8): each operation answers with the documented status code and body.
- [ ] AC-3 (FR-3): the create operation shows the recurrence examples in the OpenAPI schema.
- [ ] AC-4 (FR-9): each error class maps to its status code and error body.
- [ ] AC-5 (FR-10): with Temporal unreachable, `/health` is 200 and schedule calls are 503.

## Open Questions

- Authentication model when the service is exposed beyond localhost.

## Review Checklist

- [x] No implementation details leaked into this spec.
- [x] Every requirement is testable.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with `memory/constitution.md`.
