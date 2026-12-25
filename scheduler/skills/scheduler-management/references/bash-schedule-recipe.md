# Recipe — Schedule a Bash Script (worked example)

End-to-end record of scheduling a local shell script via the bash executor
(spec 008): the exact requests, the gates that must be on, and the pitfalls.
Generic workflow: [operating-steps.md](operating-steps.md).

## Example actually in place (2026-12-14)

Hourly batch transcription of voice memos, Mon–Fri 11:00–19:00 Asia/Shanghai:

```bash
S="python3 skills/scheduler-management/scripts/scheduler_api.py"
$S --dry-run create \
  name="Voice memo batch transcription" \
  workflow="BashTranscribe" \
  task_queue="skills" \
  timezone="Asia/Shanghai" \
  'recurrence={"kind":"cron","expression":"0 11-19 * * 1-5"}' \
  'args=["bash", {"script": "/path/to/skills/transcribe-voice-memo/scripts/batch_transcribe.sh", "args": ["/path/to/vault/raw/transcripts/", "English", "10", "--skip"], "timeout": 3300}]'
# reviewed body → run again without --dry-run
```

Result: id `voice-memo-batch-transcription`, active, cron `0 11-19 * * 1-5`,
next run 03:00Z (= 11:00 Asia/Shanghai). Verify with
`python3 skills/scheduler-management/scripts/scheduler_sanity.py --schedule voice-memo-batch-transcription`.

## How it executes

1. The schedule starts workflow type `BashTranscribe` on queue `skills` with
   args `["bash", {params}]` — any type name works: the catch-all dynamic
   `SkillWorkflow` (workers/workflows.py) dispatches on the **first argument**,
   never the workflow type name.
2. `"bash"` routes to the `execute_bash` activity (workers/bash.py) with a 1h
   start-to-close and 2 retry attempts.
3. The activity spawns the script in its own process group. Executable `.sh`
   runs directly; non-executable runs via `bash`. Timeout kills the whole group.
4. Result: `{"exit_code": 0, "stdout_tail": …, "stderr_tail": …,
   "duration_seconds": …}`; a non-zero exit is a `BusinessException`
   (non-retryable), spawn failure / timeout a `TechnicalException` (retried).

## Gates (must be on before the workflow type was chosen)

| Env | Required value | Where |
| --- | --- | --- |
| `SKILL_WORKER_ENABLED` | truthy — without it nothing polls the queue | `.env` |
| `SKILL_BASH_ENABLED` | truthy — without it bash requests fail fast, nothing spawns | `.env` |
| `SKILL_TASK_QUEUES` | must include the schedule's `task_queue` (default `skills`) | `.env` |

## Rules & pitfalls

- `params` carries **either** `command` **or** `script`, never both; optional
  `args` (list of scalars), `cwd` (must exist), `timeout` seconds
  (default 240, capped at 3300 — keep below the 3600s Temporal start-to-close).
- Long scripts: set `timeout: 3300`; hourly+ schedules default to overlap SKIP,
  so a run longer than the interval means later ticks are skipped, not queued.
- `~` in `script`/`cwd` is expanded, but args are passed verbatim — prefer
  absolute paths everywhere (dry-run body is the place to double-check).
- Secrets: the activity returns only 2000-char output tails; never put secrets
  in `command` (they would land in schedule args / history in plain text).
- Verify with sanity (`--fail-on FAILED` after the first run) rather than
  trusting the create response.
