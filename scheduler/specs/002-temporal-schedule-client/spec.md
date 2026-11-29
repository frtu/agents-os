# Feature Specification: Temporal Schedule Client

**Feature ID:** `002-temporal-schedule-client`
**Status:** Draft
**Created:** 2026-11-29 · **Last Updated:** 2026-11-29

> Describes **what** and **why**, never **how**. No tech stack, code, or file layout — those belong in `plan.md`.

## Summary

A single utility the scheduler uses to manage Temporal Schedules end to end: create, read,
list, update, pause/unpause, trigger and delete them, backfill missed periods, inspect what a
schedule has already run (its execution log), and see what it will run next (its upcoming
runs and readiness). Each operation is documented against the Temporal docs
(<https://docs.temporal.io/schedule>, <https://docs.temporal.io/develop/python/workflows/schedules>).

## Goals

- One place for every Schedule operation the Temporal docs describe, with sane defaults.
- Operators can answer "what ran?", "what is running?" and "what runs next?" for a schedule.
- Backfills are validated before they reach the server.

## Non-Goals

- Running workers or defining the workflows a schedule starts.
- Temporal Cron Jobs and Start Delay (the docs recommend Schedules instead).
- A CLI or HTTP surface for these operations (a later feature).

## User Scenarios

- **Scenario 1 — create:** As an operator, when I create a schedule with an interval, cron or
  calendar spec, the system registers it with the chosen overlap / catchup / pause-on-failure
  policy, so that the workflow starts on time without me.
- **Scenario 2 — inspect:** When I ask for a schedule's execution log, the system returns past
  and currently running actions with their scheduled time, start time and workflow ids.
- **Scenario 3 — plan ahead:** When I ask for upcoming runs, the system returns the next fire
  times and whether the schedule will actually fire (not paused, actions remaining).
- **Scenario 4 — backfill:** When a schedule was paused or created late, I backfill a past
  time range and the system replays those actions under an overlap policy I choose.
- **Edge — bad backfill:** A backfill with a naive datetime or an end before its start is rejected.

## Functional Requirements

- **FR-1:** Connect to a Temporal frontend whose address and namespace come from configuration
  (`TEMPORAL_ADDRESS`, default `localhost:7233`; `TEMPORAL_NAMESPACE`, default `default`).
- **FR-2:** Create a schedule that starts a workflow (type, args, workflow id, task queue,
  timeouts, retry policy, memo, search attributes) on a spec built from intervals, cron
  expressions and/or calendars, with optional skip calendars, start/end bounds, jitter and time
  zone; policy (overlap, catchup window, pause-on-failure); initial state (paused, note, limited
  actions); and optional trigger-immediately and initial backfills.
- **FR-3:** Describe one schedule and report whether a schedule id exists.
- **FR-4:** List schedules, optionally filtered by a visibility query, and list schedule ids.
- **FR-5:** Update a schedule via a read-modify-write callback, with shortcuts to replace the
  spec, the workflow args, or the policy.
- **FR-6:** Pause and unpause a schedule with an optional note.
- **FR-7:** Trigger one action now, optionally overriding the overlap policy.
- **FR-8:** Delete a schedule (workflows already started are unaffected).
- **FR-9:** Backfill one or more past time ranges with an optional overlap policy; reject naive
  datetimes and ranges whose end is not after their start.
- **FR-10:** Execution log: return recent and running actions of a schedule (scheduled at,
  started at, workflow id, first run id, running flag), oldest first; and list the workflow
  executions the schedule started (via the `TemporalScheduledById` search attribute) with status.
- **FR-11:** Upcoming runs and readiness: return up to N next action times, and a status summary
  (paused, note, remaining actions, counts of actions taken / missed catchup / skipped overlap,
  running count, next run) with a `ready` flag that is true only when the schedule is not
  paused, has actions remaining, and has at least one future action time.

## Key Entities

- **Schedule** — id, action, spec, policy, state.
- **Execution record** — one past or running action of a schedule.
- **Schedule status** — readiness summary of one schedule.

## Constraints & Assumptions

- List/visibility results are eventually consistent (docs `#limitations`).
- The server returns a bounded number of future action times; "up to N" may return fewer.

## Acceptance Criteria

- [ ] AC-1 (FR-1): address/namespace defaults apply when env vars are unset; env vars override.
- [ ] AC-2 (FR-2): created schedule carries the given spec, policy and state.
- [ ] AC-3 (FR-5): spec/args/policy shortcuts change only that part of the schedule.
- [ ] AC-4 (FR-6/7/8): pause/unpause/trigger/delete reach the schedule handle with their options.
- [ ] AC-5 (FR-9): naive datetimes and end ≤ start raise `ValueError`; valid ranges reach the server.
- [ ] AC-6 (FR-10): execution log merges recent and running actions sorted by scheduled time.
- [ ] AC-7 (FR-11): `ready` is false when paused, when no actions remain, or when no future time.

## Open Questions

- Should a CLI expose these operations? (deferred to a later spec)

## Review Checklist

- [x] No implementation details leaked into this spec.
- [x] Every requirement is testable.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with `memory/constitution.md`.
