# Feature Specification: Scheduler Client SDK

**Feature ID:** `005-client-sdk`
**Status:** Draft
**Created:** 2026-11-29 · **Last Updated:** 2026-11-29
**Builds on:** [`004-schedule-api`](../004-schedule-api/spec.md)

> Describes **what** and **why**, never **how**. No tech stack, code, or file layout — those belong in `plan.md`.

## Summary

A client library for the schedule API (spec 004), so tools — first the `scheduler-management` agent
skill — call schedule operations as functions with typed results and typed errors, instead of
each hand-building HTTP requests. The library ships from this repo and is usable without the
service's own dependencies.

## Goals

- One client function per API operation; callers never build URLs, query strings or bodies.
- Typed results (dates as dates) and one error type per API error code.
- Importable by tools that cannot install packages (no third-party dependencies).

## Non-Goals

- An async client, retries or caching.
- Generating the client from the OpenAPI schema.

## User Scenarios

- **Scenario 1 — script:** A developer creates a weekly schedule with a recurrence helper and
  reads back its id and next run as a date.
- **Scenario 2 — skill:** The agent skill imports the library, and its dry-run mode captures
  the request a call would send without sending it.
- **Scenario 3 — errors:** A duplicate create raises a conflict error carrying the conflicting
  schedules; a stopped service raises an "unreachable" error distinct from API errors.

## Functional Requirements

- **FR-1:** The library has no third-party dependencies, runs on the minimum Python of the
  skill (3.9), and importing it never imports the service.
- **FR-2:** One client operation per spec 004 operation: health, list (status filter), list
  deleted, get, create (with `force`), update (with `force`), activate, deactivate, set active,
  run now, soft delete (with reason), restore (with optional active state), executions (limits),
  executions overview.
- **FR-3:** Results are typed: schedules, execution entries and execution reports expose their
  fields with timestamps as timezone-aware datetimes, and keep the raw JSON for callers that
  need it.
- **FR-4:** Recurrence helpers build every recurrence kind of spec 003 FR-2 (once, daily /
  weekdays, weekly, monthly day, monthly Nth weekday, yearly, interval incl. "15m" style
  durations, cron) and reject malformed input (bad weekday, time, duration) before any request.
- **FR-5:** Errors: one error type per API error code (not found, conflict with the conflicting
  schedules, deleted, rejected, validation with the field messages, Temporal unavailable /
  failing), plus a distinct error when the service does not answer at all. All share a base type
  carrying the HTTP status, code and message.
- **FR-6:** The base URL comes from the caller, else `SCHEDULER_API_URL`, else
  `http://localhost:8000`; the request timeout is configurable.
- **FR-7:** Update sends only the fields the caller gives; giving an end bound of "none"
  removes it.
- **FR-8:** The transport is replaceable, so a caller can record or intercept requests (dry run,
  tests) without a server.
- **FR-9:** The library is verified against the real service (contract test), so a route or
  schema change that breaks it fails the test suite.

## Key Entities

Schedule, execution entry, execution report (mirroring spec 004 responses); client errors.

## Constraints & Assumptions

- The API has no authentication (spec 004); the client sends none.

## Acceptance Criteria

- [ ] AC-1 (FR-1): the package imports with only the standard library available.
- [ ] AC-2 (FR-2, FR-9): every operation round-trips against the running app.
- [ ] AC-3 (FR-3): `next_run`, `deleted_at`, execution times parse to aware datetimes.
- [ ] AC-4 (FR-4): each helper builds the expected recurrence; malformed input raises.
- [ ] AC-5 (FR-5): each error code raises its error type; conflicts carry schedules; no server → unreachable.
- [ ] AC-6 (FR-7, FR-8): update body has only given fields; a recording transport sees requests without a server.

## Review Checklist

- [x] No implementation details leaked into this spec.
- [x] Every requirement is testable.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with `memory/constitution.md`.
