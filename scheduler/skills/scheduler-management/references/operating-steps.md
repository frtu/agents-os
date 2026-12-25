# Operating Runbook — Sanity Checks & Day-to-Day Operations

Evidence-backed steps for the checks an operator (or agent) runs before trusting the
scheduler, plus the standard operation loops. The generic runner
[`scripts/scheduler_api.py`](../scripts/scheduler_api.py) covers every call;
[`scripts/scheduler_sanity.py`](../scripts/scheduler_sanity.py) bundles the read-only
pre-flight into one command.

All commands run from the scheduler repo root with the service up
(`./start.sh start`; see SKILL.md "Process" step 1 for the unreachable case).

```bash
S="python3 skills/scheduler-management/scripts/scheduler_api.py"
Y="python3 skills/scheduler-management/scripts/scheduler_sanity.py"
```

## 1. Pre-flight sanity (one command)

```bash
$Y                       # human summary: health, inventory, per-schedule recent runs
$Y --json                # same data machine-readable
$Y --schedule voice-memo-batch-transcription --recent 10   # deep-dive one schedule
$Y --fail-on FAILED      # exit 1 when any recent run FAILED/TIMED_OUT/TERMINATED
$Y --fail-on ALL         # exit 1 on failed runs OR non-active schedules
```

What it checks, in order (SKILL.md Process steps 1–3):

| Check | Source call | Failure signal |
| --- | --- | --- |
| Service + Temporal up | `health` | exit 3 (`service_unreachable` / `temporal_unavailable`) |
| Inventory | `list status=all`, `list_deleted` | unexpected `inactive` / deleted ids |
| Runs & next fire | `executions` per schedule | `failed` count, missing `next_run` |

Exit codes: 0 sane · 1 failed checks or unknown schedule · 2 SDK not found ·
3 unreachable. `--fail-on` only turns content findings into exit 1; it never
changes what is checked.

## 2. Create → verify → operate loop

1. **Dry run every mutation first:** `$S --dry-run create …` — read the echoed
   body; confirm workflow, queue, recurrence, timezone and args.
2. **Create for real**, then verify with `$Y --schedule <id>`: state `active`,
   `next_run` sane, no failed runs.
3. **First-run verification:** `$S executions <id> limit=1` after the first
   scheduled fire (or force one with `$S run_now <id>`); a FAILED run means
   check the workflow args and worker gates before the next tick.
4. **Change:** `$S update <id> 'recurrence={…}'` (dry-run first); changes apply
   to future runs only.
5. **Stop without losing history:** `$S deactivate <id>` — resume later with
   `activate`; missed runs are not replayed.
6. **Retire:** `$S --dry-run soft_delete <id> reason=…` then for real; restore
   with `$S restore <id>` (accepts `DELETED-<id>` too).

Conflict (`error: conflict`, exit 1): the response lists similar schedules —
`update` the existing one instead; only the user decides on `force=true`.
Not found (`error: deleted`): it is soft-deleted; offer `restore`.

## 3. Reporting rules (from SKILL.md, restated for quick use)

- Report times converted to the user's timezone, naming the zone (API returns UTC).
- Failed = `FAILED`, `TIMED_OUT` or `TERMINATED`; `next_run` is null while
  inactive or deleted.
- Never call the Temporal API directly and never hard-delete; soft delete keeps
  history and is restorable.
