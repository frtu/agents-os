---
name: scheduler-api
description: >
  Manage the scheduler service's Temporal schedules through its REST API: list, create,
  modify, activate / deactivate, run now, soft delete / restore schedules, and check their
  executions (recent runs, failures, next run). Takes calendar-invite style recurrences
  ("every Monday and Wednesday at 9:30", "monthly on the 2nd Tuesday", "every 15 minutes")
  with a raw cron fallback. Use when the user says "list my schedules", "create a schedule",
  "schedule <workflow> every …", "pause / deactivate / resume schedule X", "run X now",
  "delete schedule X", "restore X", "did X run?", "when is the next run of X", "show
  executions of X". Not for scheduling the agent's own tasks or reminders (that's the
  harness's own scheduling), and not for editing the scheduler's code.
allowed-tools: Bash(*scheduler-api/scripts/scheduler-api.sh*)
metadata:
  version: "0.1.0"
---

# Scheduler API

Drive the scheduler service (a FastAPI app in front of Temporal Schedules) with one script.
Don't read the sources to run the skill: `--help` and `references/usage.md` are enough.

```bash
<skills-dir>/scheduler-api/scripts/scheduler-api.sh [--json] <command> [options]
```

Base URL: `$SCHEDULER_API_URL`, default `http://localhost:8000`; `--url` overrides it.
Use `--json` whenever you branch on the result; show the user the readable output (or a
summary of it).

## Files

| File | Load when |
| --- | --- |
| [`references/usage.md`](references/usage.md) | You build a `create` / `update` (recurrence cheat sheet, fields), handle an error code, or need the JSON contract |
| `<base-url>/openapi.json` (Swagger UI at `<base-url>/api`) | The exact API schema — the service owns it; never restate it |

## Process

1. **Reach the service.** Run `health`.
   - Exit `3` (unreachable): tell the user the service is not running. Offer to start it from
     the scheduler project root with `./start.sh start` (it also brings up the Temporal docker
     stack), and run it only once they agree. Then retry `health`.
2. **Find the schedule.** When the user names a schedule loosely ("the report one"), run
   `list --status all` (and `deleted` if it may be soft-deleted) and match on name or id.
   Several candidates: ask which one. Always act **by id**.
3. **Read requests** (`list`, `deleted`, `get`, `executions`, `overview`): run them directly
   and answer the question asked (did it run, did it fail, when is the next run). For "did it
   fail", look at the `status` column of `executions` (`FAILED`, `TIMED_OUT`, `TERMINATED`).
4. **Changes** (`create`, `update`, `activate`, `deactivate`, `run`, `delete`, `restore`):
   1. Translate the request into flags with the recurrence cheat sheet in
      `references/usage.md`. Missing required values (`--name`, `--workflow`, `--task-queue`,
      the time, the time zone when the user implies one): ask for all of them in one round.
   2. Run the command with `--dry-run --json` and show the user, in plain words, what will
      change (name, recurrence in words, time zone, active or not). Get a yes before sending,
      unless the user already asked you to go ahead without confirming.
   3. Run it without `--dry-run`, then report the result line: id, state, `when`, next run.
5. **Handle the outcome** (exit code, then `error` in `--json` output):

   | Exit / error | Follow-up |
   | --- | --- |
   | `0` | Report the result (step 4.3) |
   | `1` `conflict` | Show the conflicting schedules. Ask: modify the existing one (`update <id>`), or create a duplicate anyway (re-run with `--force`). Never add `--force` on your own |
   | `1` `deleted` | The schedule is soft-deleted and inert. Offer `restore`, then retry |
   | `1` `not_found` | Re-run step 2 to find the right id |
   | `1` `validation` / `rejected` | Explain the message (bad time zone, unsupported recurrence, schedule not created by the scheduler), fix the flags with the user, retry |
   | `2` `bad_arguments` | Your flags are wrong: fix them from `--help` and retry; don't ask the user |
   | `3` `service_unreachable` | Step 1 |
   | `4` `temporal_unavailable` / `temporal_error` | Temporal is down or failing. Offer `./start.sh start` from the scheduler project (starts the Temporal stack), then retry |

## Rules

- **Delete means soft delete.** `delete` turns the schedule into an inactive `DELETED-<id>`
  copy that stays restorable and keeps its execution history. There is no hard delete here;
  don't look for one and never call Temporal directly.
- **Deleted schedules are read-only** until restored: no `run`, `activate` or `update`.
- **Deactivate ≠ delete.** "Pause", "stop for now", "disable" → `deactivate`. "Remove",
  "get rid of", "delete" → `delete` (confirm first, step 4.2).
- **Never guess** a workflow type or task queue: ask, or copy them from an existing schedule
  the user points to (`get <id>`).
- **Unsupported recurrences:** "every 2 weeks", "every N months" and "last Friday of the month"
  can't be expressed (not even with cron). Say so and propose the nearest supported one.
- Times are wall-clock in the schedule's time zone (`--tz`, default UTC); the API returns
  run times in UTC. Convert when you tell the user, and say which zone you use.
- Inactive and deleted schedules won't fire: their `next_run` is empty. Say so rather than
  reporting "no next run" as a problem.
