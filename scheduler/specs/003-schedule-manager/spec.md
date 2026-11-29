# Feature Specification: Schedule Manager

**Feature ID:** `003-schedule-manager`
**Status:** Draft
**Created:** 2026-11-29 · **Last Updated:** 2026-11-29
**Builds on:** [`002-temporal-schedule-client`](../002-temporal-schedule-client/spec.md)

> Describes **what** and **why**, never **how**. No tech stack, code, or file layout — those belong in `plan.md`.

## Summary

A high-level schedule manager, plus validated schedule models, for people who think in
calendar-invite terms ("every Monday and Wednesday at 09:30", "monthly on the 2nd Tuesday")
rather than in Temporal specs. It exposes only what operators need: read, create, modify,
toggle, soft delete / restore, run now, and read executions. Everything else stays in spec 002.

## Goals

- Human-friendly schedules: a display name plus a stable id used to modify them.
- No accidental duplicates: block same-name or same-job/same-trigger schedules unless forced.
- Deletion is reversible and unambiguous, and never makes past executions disappear.

## Non-Goals

- Exposing every Temporal option (catchup window, jitter, retry policy, …) — use spec 002.
- "Every N weeks/months" and "last weekday of the month" recurrences (Temporal calendars cannot
  express them; the raw cron fallback cannot either).
- Hard delete (remains available in spec 002 for operators who really want it).

## User Scenarios

- **Scenario 1 — create:** As an operator, I create "Weekly report" every Monday at 09:00
  Europe/Paris; the system derives the id `weekly-report` and starts it active.
- **Scenario 2 — duplicate blocked:** Creating another "weekly report", or the same workflow on
  the same trigger, is refused and names the existing schedule; with `force` it is created under
  a free id (`weekly-report-2`).
- **Scenario 3 — modify by id:** I change the recurrence or rename `weekly-report`; its id and
  history stay.
- **Scenario 4 — toggle:** I deactivate then reactivate `weekly-report` by id.
- **Scenario 5 — soft delete & restore:** I delete `weekly-report`; it disappears from listings,
  shows as `DELETED-weekly-report` in the Temporal UI, cannot run, and its execution history
  stays readable. Restoring brings it back under its original id in its previous state.
- **Scenario 6 — executions:** I see a schedule's recent runs (scheduled time, start/close,
  status) and when the next run is.
- **Edge:** an explicit id that already exists is always refused (modify it instead); restoring
  is refused when the original id has been reused meanwhile.

## Functional Requirements

- **FR-1 (models):** A schedule request is validated before any server call: a non-empty name;
  an optional id (letters, digits, `.`, `_`, `-`; max 200; MUST NOT start with `DELETED-`); a
  workflow type and task queue; workflow args; a recurrence; an IANA time zone (default UTC);
  optional aware start/end bounds (end after start); optional max runs (≥ 1); an overlap policy;
  initial active flag; an optional human note.
- **FR-2 (recurrences):** Supported recurrences, each with a human-readable description:
  once at a date-time; daily (optionally weekdays only); weekly on chosen weekdays; monthly on a
  day of the month; monthly on the Nth (1–4) weekday; yearly on a month/day; fixed interval
  (e.g. every 15 minutes); raw cron expression as the fallback. Calendar recurrences fire at a
  wall-clock time in the schedule's time zone. Monthly on day 29–31 skips months lacking that day.
- **FR-3 (read):** List schedules filtered by `active` (default), `inactive` or `all`. Soft-deleted
  schedules are never returned by this listing; a separate listing returns only soft-deleted
  ones. Reading one schedule by id works for any schedule, including soft-deleted ones.
- **FR-4 (create):** Create from a request. Without an id, derive one from the name (slug). An id
  that already exists is always refused. A conflict is an existing non-deleted schedule with the
  same name (case-insensitive) or the same workflow type and the same trigger (recurrence + time
  zone); conflicts are refused unless `force`, in which case a derived id gets the first free
  numeric suffix.
- **FR-5 (modify):** Modify a schedule by id: name, recurrence, time zone, start/end bounds, args,
  task queue, overlap policy, note. Unspecified fields stay unchanged. The same conflict rule as
  FR-4 applies (excluding the schedule itself), overridable with `force`.
- **FR-6 (toggle):** Activate, deactivate, or force a given active state by id.
- **FR-7 (run now):** Start one run immediately by id.
- **FR-8 (soft delete):** Soft delete by id: the schedule is replaced by an inactive copy with id
  `DELETED-<id>` (or `DELETED-<id>-<UTC timestamp>` if taken), whose note states it is deleted,
  when, its former name and id, and the reason. It keeps the original definition and the
  previous active state so it can be restored.
- **FR-9 (deleted is inert):** Toggle, modify and run-now on a soft-deleted schedule are refused.
- **FR-10 (restore):** Restore by deleted id (or by original id when exactly one deleted copy
  matches): recreate it under the original id with its previous active state (or an explicit
  one) and remove the deleted copy. Refused if the original id is in use.
- **FR-11 (executions):** For one schedule (soft-deleted included), return its recent runs newest
  first (workflow id, run id, scheduled time, start/close time, status) and its upcoming run
  times; upcoming times are empty when the schedule is inactive or deleted. An overview returns
  this for every schedule matching a FR-3 filter.

## Key Entities

- **Schedule request / changes** — what an operator asks for (FR-1, FR-5).
- **Recurrence** — when it fires, in calendar-invite terms (FR-2).
- **Schedule view** — what READ returns: id, name, workflow, recurrence + description, time zone,
  active, deleted (+ original id, deleted at), note, next run, last run, managed flag.
- **Execution report** — a schedule view, its recent runs and upcoming times (FR-11).

## Constraints & Assumptions

- Listing is eventually consistent (spec 002): a schedule created a moment ago may not be seen by
  the conflict check yet.
- Schedules not created by the manager are listed (managed = false, name = id) but have no
  recurrence; they never trigger a trigger-conflict.
- Execution history comes from the runs Temporal tags with the schedule id; if a new schedule
  later reuses a soft-deleted schedule's original id, their histories are shared.
- With max runs, Temporal may remove the schedule once its last run is taken.

## Acceptance Criteria

- [ ] AC-1 (FR-1): invalid ids, `DELETED-` ids, naive bounds, end ≤ start, unknown time zones are rejected.
- [ ] AC-2 (FR-2): each recurrence produces the expected trigger and description; nth weekday uses day ranges 1–7 … 22–28.
- [ ] AC-3 (FR-3): default listing returns active only; `inactive`/`all` work; deleted never appear; deleted listing returns them.
- [ ] AC-4 (FR-4): derived id from name; existing id refused; same-name and same-trigger conflicts refused; `force` creates `<id>-2`.
- [ ] AC-5 (FR-5): modify changes only given fields and keeps the id; conflict rule applies.
- [ ] AC-6 (FR-6/7/9): toggle and run-now work on live schedules and are refused on deleted ones.
- [ ] AC-7 (FR-8/10): soft delete yields `DELETED-<id>`, inactive, absent from listing; restore returns the original id and state; restore refused when id reused.
- [ ] AC-8 (FR-11): executions newest first with scheduled time; upcoming empty when inactive or deleted.

## Open Questions

- Should conflicts on trigger also apply across different workflows? (Decided: no — same trigger
  only conflicts for the same workflow type, else every "daily 09:00" job would collide.)

## Review Checklist

- [x] No implementation details leaked into this spec.
- [x] Every requirement is testable.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with `memory/constitution.md`.
