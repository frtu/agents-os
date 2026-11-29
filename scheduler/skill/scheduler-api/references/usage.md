# scheduler-api — usage

Entry point: `<skills-dir>/scheduler-api/scripts/scheduler-api.sh` (runs `scheduler_api.py`,
stdlib Python ≥ 3.9, no install). `--help` on the script and on each command
(`create --help`) lists every option. The HTTP contract itself is owned by the service:
`<base-url>/openapi.json`, browsable at `<base-url>/api` (Swagger UI).

## Quick start

```bash
S=<skills-dir>/scheduler-api/scripts/scheduler-api.sh

$S health
$S list                                   # active schedules (default)
$S list --status all                      # active + inactive (never soft-deleted)
$S deleted                                # soft-deleted (DELETED-<id>)
$S get weekly-report

$S create --name "Weekly report" --workflow ReportWorkflow --task-queue reports \
          --weekly mon,wed --at 09:30 --tz Europe/Paris --arg eu-west --dry-run
$S update weekly-report --monthly-weekday 2:tue --at 08:00
$S deactivate weekly-report               # / activate
$S run weekly-report                      # one run now (also when inactive)
$S delete weekly-report --reason "replaced by board pack"
$S restore weekly-report                  # by original id or DELETED-<id>

$S executions weekly-report --limit 10    # recent runs, newest first + next runs
$S overview --status all                  # last run + next run of every schedule
```

## Options shared by `create` and `update`

| Option | Meaning |
| --- | --- |
| `--arg V` (repeatable) / `--args '[…]'` | Workflow arguments. `--arg` parses JSON when it can (`3`, `true`, `{"a":1}`), else keeps the string |
| `--tz ZONE` | IANA time zone for calendar recurrences (default UTC) |
| `--starts-at ISO` / `--ends-at ISO` | Window outside which nothing runs; timezone-aware ISO datetimes (`2027-01-01T00:00:00+01:00`) |
| `--task-queue Q` | Temporal task queue the workflow runs on |
| `--overlap P` | A run is due while the previous one still runs: `skip` (default), `buffer_one`, `buffer_all`, `cancel_other`, `terminate_other`, `allow_all` |
| `--note TEXT` | Free text shown with the schedule |
| `--body JSON\|@file\|-` | Base JSON body; the flags override its fields |
| `--force` | Create / modify even when a similar schedule exists (same name, or same workflow + recurrence + time zone) |
| `-n, --dry-run` | Print the request (method, URL, query, body); send nothing |

`create` only: `--name` and `--workflow` (required, with `--task-queue` and a recurrence),
`--id` (else derived from the name: "Weekly report" → `weekly-report`), `--max-runs N`,
`--inactive`. `update` only: `--name` (rename; the id never changes), `--clear-ends-at`.
`update` sends only the fields you give.

## Recurrence cheat sheet

Exactly one recurrence flag. Calendar kinds need `--at HH:MM` (wall clock in `--tz`).

| The user says | Flags |
| --- | --- |
| "every day at 7" | `--daily --at 07:00` |
| "every weekday / Monday to Friday at 7" | `--daily --weekdays-only --at 07:00` |
| "every Monday and Wednesday at 9:30" | `--weekly mon,wed --at 09:30` |
| "every Friday at 4pm" | `--weekly fri --at 16:00` |
| "on the 1st of every month at 6" | `--monthly 1 --at 06:00` |
| "the 2nd Tuesday of every month at 8" | `--monthly-weekday 2:tue --at 08:00` (N = 1–4) |
| "every year on March 1st" | `--yearly 03-01 --at 00:00` |
| "once, on Jan 5th 2027 at 10:00" | `--once 2027-01-05T10:00` (wall clock in `--tz`) |
| "every 15 minutes" / "hourly" / "every 2 days" | `--every 15m` / `--every 1h` / `--every 2d` (fixed interval from the Unix epoch, not calendar-aligned to the user's zone) |
| anything else cron can say ("9:00 and 17:00 on weekdays") | `--cron "0 9,17 * * 1-5"` (evaluated in `--tz`) |
| "until end of June" / "for the next 10 runs" | add `--ends-at 2027-06-30T23:59:59+02:00` / `--max-runs 10` |

Not expressible (say so, propose the nearest): every N weeks, every N months, last weekday of
the month. Monthly on day 29–31 skips the months that don't have that day.

## Output

Readable text on stdout by default (errors on stderr). With `--json`, stdout holds only:

```json
{"ok": true, "status": 200, "data": { … API response … }}
{"ok": false, "status": 409, "error": "conflict", "message": "…", "conflicts": [ … ]}
{"ok": true, "status": null, "data": {"dry_run": true, "method": "POST", "url": "…", "query": {}, "body": { … }}}
```

Schedule fields an agent reads: `id`, `name`, `active`, `deleted`, `summary` (recurrence in
words), `next_run`, `last_run` (UTC ISO), `original_id` / `deleted_at` (deleted ones),
`managed` (false = created outside the scheduler; it can't be modified here). Execution
report: `schedule`, `upcoming[]`, `next_run`, `executions[]` with `workflow_id`, `status`
(`RUNNING`, `COMPLETED`, `FAILED`, `CANCELED`, `TERMINATED`, `TIMED_OUT`, `CONTINUED_AS_NEW`,
`UNKNOWN`), `scheduled_at`, `started_at`, `closed_at`.

## Error codes and exit codes

| Exit | `error` | Meaning |
| --- | --- | --- |
| 0 | — | Success (also for `--dry-run`) |
| 1 | `not_found` | No schedule with that id |
| 1 | `conflict` | Similar schedule exists (`conflicts` lists them), id already taken, or restore blocked because the original id is in use |
| 1 | `deleted` | Soft-deleted schedules can't be run, toggled or modified — restore first |
| 1 | `rejected` | Manager refused (e.g. modifying a schedule not created by the scheduler) |
| 1 | `validation` | Invalid field (`message` names it: time zone, id, recurrence…) |
| 2 | `bad_arguments` | Bad CLI flags; nothing was sent |
| 3 | `service_unreachable` | Nothing answers at the base URL: start the service (`./start.sh start` in the scheduler project) |
| 4 | `temporal_unavailable` / `temporal_error` | The service is up but Temporal is down or failing |

## Environment

| Variable | Default | Use |
| --- | --- | --- |
| `SCHEDULER_API_URL` | `http://localhost:8000` | Base URL of the scheduler service; `--url` overrides it |
| `SCHEDULER_API_TEST_LIVE` | unset | `1` runs the live test against a running service (`scheduler-api.sh --test`) |

The API has no authentication yet, so there is no secret to configure.

## Tests

```bash
<skills-dir>/scheduler-api/scripts/scheduler-api.sh --test            # unit + CLI (loopback stub)
SCHEDULER_API_TEST_LIVE=1 <skills-dir>/scheduler-api/scripts/scheduler-api.sh --test
```

## Install

The skill lives in the scheduler repo (`skill/scheduler-api/`). Link it into the agent's
skills directory, e.g. `ln -s "$PWD/skill/scheduler-api" <skills-dir>/scheduler-api` from
the scheduler project root.
