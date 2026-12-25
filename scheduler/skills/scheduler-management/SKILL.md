---
name: scheduler-management
description: >
  Manage the scheduler service's Temporal schedules through its client SDK: list, create,
  modify, activate / deactivate, run now, soft delete / restore schedules, and check their
  executions (recent runs, failures, next run), with calendar-style recurrences ("every Monday
  at 9:30", "2nd Tuesday of the month", "every 15 minutes", cron). Use when the user says "list
  my schedules", "create a schedule", "schedule <workflow> every …", "pause / resume schedule X",
  "run X now", "delete / restore X", "did X run?", "when is the next run of X". Not for
  scheduling the agent's own tasks or reminders, and not for editing the scheduler's code.
allowed-tools: Bash(python3 *scheduler-management/scripts/scheduler_api.py*)
metadata:
  version: "0.2.0"
---

# Scheduler API

One generic runner calls any method of the scheduler's client SDK (`scheduler_client`, in the
scheduler repo this skill ships in) and prints JSON:

```bash
python3 <skills-dir>/scheduler-management/scripts/scheduler_api.py [--dry-run] <method> [VALUE …] [key=VALUE …]
```

`--help` lists every SDK method with its signature — that, not this file, is the reference.
VALUEs are JSON when they parse, else strings. Output: `{"ok": true, "data": …}` or
`{"ok": false, "error": <code>, "message": …, "conflicts": […]}`. For anything the runner
can't express, write a short Python script with the SDK itself:
`from scheduler_client import SchedulerClient, recurrence`.

```bash
S="python3 <skills-dir>/scheduler-management/scripts/scheduler_api.py"
$S health
$S list status=all                 # active (default) | inactive | all — never soft-deleted
$S list_deleted
$S executions weekly-report limit=10
$S create name="Weekly report" workflow=ReportWorkflow task_queue=reports timezone=Europe/Paris \
   'recurrence={"kind":"weekly","days":["mon","wed"],"at":"09:30"}'
$S update weekly-report 'recurrence={"kind":"monthly_weekday","week":2,"weekday":"tue","at":"08:00"}'
$S deactivate weekly-report        # activate / run_now / soft_delete reason=… / restore
```

## Recurrence (`recurrence=` JSON; `at` is wall clock in `timezone`, default UTC)

| The user says | `recurrence` |
| --- | --- |
| every day / every weekday at 7 | `{"kind":"daily","at":"07:00"}` / add `"weekdays_only":true` |
| every Mon and Wed at 9:30 | `{"kind":"weekly","days":["mon","wed"],"at":"09:30"}` |
| the 1st of each month at 6 | `{"kind":"monthly","day":1,"at":"06:00"}` |
| the 2nd Tuesday of each month at 8 | `{"kind":"monthly_weekday","week":2,"weekday":"tue","at":"08:00"}` (week 1–4) |
| every year on March 1st | `{"kind":"yearly","month":3,"day":1,"at":"00:00"}` |
| once, 5 Jan 2027 at 10:00 | `{"kind":"once","at":"2027-01-05T10:00"}` |
| every 15 minutes / hourly | `{"kind":"interval","every":"PT15M"}` / `"PT1H"` |
| anything else cron can say | `{"kind":"cron","expression":"0 9,17 * * 1-5"}` |

Not expressible, even with cron: every N weeks or months, last weekday of the month. Say so and
propose the nearest supported rule. Bounds: `ends_at=`, `starts_at=` (aware ISO), `max_runs=`.

## Process

0. **Sanity check (optional but recommended before operating):** run
   `python3 <skills-dir>/scheduler-management/scripts/scheduler_sanity.py` (`--json` for
   machine output) — one call for health, schedule inventory (incl. soft-deleted), recent
   runs and next-run times; `--schedule ID` deep-dives one schedule, `--fail-on FAILED`
   makes it exit 1 on failed runs. Details: `references/operating-steps.md`. Worked
   example for scheduling bash scripts: `references/bash-schedule-recipe.md`.
1. **Reach the service:** `health`. Exit `3`: it isn't running. Offer to start it from the
   scheduler project root with `./start.sh start` (also starts Temporal); run it only on a yes.
2. **Find the schedule by id:** if the user names it loosely, `list status=all` (and
   `list_deleted`) and match the name; several matches → ask.
3. **Read** (`list`, `get`, `executions`, `overview`): run and answer the question. Failed runs
   have status `FAILED`, `TIMED_OUT` or `TERMINATED`; `next_run` is null while inactive or deleted.
4. **Change** (`create`, `update`, `activate`, `deactivate`, `set_active`, `run_now`,
   `soft_delete`, `restore`): ask for every missing required value in one round (name, workflow,
   task queue, time, time zone) — never guess a workflow or task queue. Run with `--dry-run`, tell
   the user in plain words what will change, run for real on a yes (unless they said to just do
   it), then report id, state, `summary` and `next_run`.
5. **Outcome** (exit code / `error`):

   | Exit · error | Follow-up |
   | --- | --- |
   | 1 · `conflict` | Show `conflicts`; ask: `update` the existing one, or repeat with `force=true`. Never add `force` yourself |
   | 1 · `deleted` | It's soft-deleted and inert: offer `restore`, then retry |
   | 1 · `not_found` | Back to step 2 |
   | 1 · `validation` / `rejected` | Explain `message`, fix with the user, retry |
   | 2 · `bad_arguments` | Your call is wrong: check `--help`, fix, retry |
   | 2 · `sdk_not_found` | Skill copied out of the scheduler repo: ask where the repo is, set `SCHEDULER_API_SDK_PATH` |
   | 3 · `service_unreachable` | Step 1 |
   | 4 · `temporal_unavailable` / `temporal_error` | Temporal is down: offer `./start.sh start`, retry |

## Rules

- Delete is always `soft_delete` → `DELETED-<id>`, restorable with its history. There is no hard
  delete; never call Temporal directly. "Pause / stop for now" means `deactivate`, not delete.
- Deleted schedules are read-only until restored.
- The API returns times in UTC: convert to the user's zone when you report, and name the zone.
- Base URL: `--url`, else `SCHEDULER_API_URL`, else `http://localhost:8000`.
