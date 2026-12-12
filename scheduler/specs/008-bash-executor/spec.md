# Feature Specification: Bash executor (run shell scripts)

**Feature ID:** `008-bash-executor`
**Status:** Approved
**Created:** 2026-12-12 · **Last Updated:** 2026-12-12

> Describes **what** and **why**, never **how**. No tech stack, code, or file layout — those belong in `plan.md`.

## Summary

Spec 006 gave every request exactly one executor: an LLM call. Real agent folders also own plain
automation — scripts like `batch_transcribe.sh` that must run on a schedule (see the unresolved
caveat of the `transcribe-voice-memos` schedule). This feature adds a second executor id, **`bash`**:
when the request's executor (first argument, spec 006 FR-2) is `bash`, the worker runs the shell
command or `.sh` script named in the request object instead of calling the LLM, and completes with
the exit code and truncated output.

Execution is **opt-in** (`SKILL_BASH_ENABLED`): a worker without the flag never runs commands, and
`bash` requests fail as a business error with a message that says how to enable it.

## Goals

- Schedules can run local automation (executable `.sh` files or inline shell commands) through the
  same catch-all workflow, request shape, and failure taxonomy as LLM skills.
- Explicit opt-in so command execution is never silently available.
- Deterministic failure classification reusing spec 006's two buckets.
- No secrets or command/output payloads in structured logs (carrying forward spec 006 FR-7).

## Non-Goals

- A general remote-shell service: commands run only on the worker's own machine, only for requests
  dispatched by this scheduler's workflows.
- Sandboxin, resource limits, or per-user isolation beyond the timeout and opt-in gate.
- Changes to the schedule CRUD API, client SDK, or the LLM executor's behaviour (specs 002–006).
- Streaming output or incremental heartbeats from long-running scripts.

## User Scenarios

- **Scenario 1 — scheduled script:** A schedule starts the catch-all workflow with args
  `("bash", {"script": "/path/batch_transcribe.sh", "args": ["/out/dir"]})`. A worker with
  `SKILL_BASH_ENABLED=true` runs the script and completes with its exit code and output tails.
- **Scenario 2 — inline command:** The request carries `{"command": "echo hello"}`; the worker
  executes it via bash and returns `exit_code: 0` with `stdout_tail`.
- **Scenario 3 — disabled:** With `SKILL_BASH_ENABLED` unset, a `bash` request fails immediately as
  a business error naming the env flag; nothing executes.
- **Scenario 4 — failing script:** The script exits non-zero (e.g. a transcription error). The run
  fails as a business error without retrying; the schedule's next run still fires on time.
- **Scenario 5 — hung script:** The script outlives its timeout. The whole process group is killed,
  the attempt fails as a technical error and is retried at most a couple of times per the started
  retry policy.

## Functional Requirements

- **FR-1 — `bash` executor routing.** When the request executor id is `bash`, the dynamic workflow
  MUST dispatch a dedicated shell-execution activity instead of the LLM activity. All other
  executor ids MUST keep their existing behaviour (specs 006/007) unchanged.
- **FR-2 — Request shape.** The request object MUST carry exactly one of:
  - `command` — a non-empty shell command string, executed via bash; or
  - `script` — a path to a `.sh` file, executed directly when it is executable, otherwise via bash.
  Optional: `args` (list of scalars appended to the command/script), `cwd` (existing working
  directory), `timeout` (seconds). Anything else (neither key, both keys, empty `command`, missing
  `script` file, bad `cwd`/`args`/`timeout`) is a **BusinessException**.
- **FR-3 — Opt-in gate.** Shell execution MUST happen only when `SKILL_BASH_ENABLED` is truthy
  (same truthy set as spec 006 FR-6). When it is not, every `bash` request MUST fail as a
  **BusinessException** whose message names the flag, and no process MUST be spawned.
- **FR-4 — Exception classification.** Every failure MUST be classified as exactly one of:
  - **BusinessException** — do not retry: a request that violates FR-2, the opt-in gate (FR-3), or
    a non-zero script exit code.
  - **TechnicalException** — retry the attempt with backoff: a timeout (FR-6) or a failure to spawn
    the process.
- **FR-5 — Durable call.** Shell execution MUST run as a Temporal **activity** with a finite retry
  policy so attempts survive worker restarts (spec 006 FR-5). Because a script run can be long, the
  bash dispatch MUST NOT reuse the LLM activity's retry cadence: few attempts (a handful at most),
  so a hung script does not consume hours of retries.
- **FR-6 — Timeout bound.** Every run MUST be bounded by a timeout: the request's `timeout`
  (FR-2) capped by an implementation constant that stays below the bash dispatch's own
  start-to-close timeout, so Temporal's timeout never fires first. On timeout the whole process
  group MUST be killed (children included).
- **FR-7 — Observability without payloads.** Each execution MUST log structured events (start,
  finish with exit code and duration, failure with classification, one JSON object per line). Logs
  MUST NOT contain the command/script path content, stdout, or stderr. A non-zero exit error
  message MAY carry a short truncated stderr tail so failures are debuggable in the Temporal UI.

## Key Entities

- **BashRequest** — `{command | script, args?, cwd?, timeout?}` inside the standard
  `(executor, params)` request shape (spec 006 FR-2).
- **BashResult** — `{exit_code, stdout_tail, stderr_tail, duration_seconds}`; output tails are
  truncated to a bounded character count.

## Constraints & Assumptions

- Commands run as the worker's OS user with no sandbox; enabling `SKILL_BASH_ENABLED` means trusting
  everyone who can create schedules on the worker's queue.
- The workflow's bash-dispatch start-to-close timeout bounds the longest run; scripts needing longer
  must be split or supervised externally.
- No new third-party dependencies; subprocess execution uses the standard library only.

## Acceptance Criteria

- [ ] AC-1 A request `("bash", {"command": "…"})` on a polled queue executes and completes with
      `exit_code: 0` and a stdout tail (FR-1, FR-2).
- [ ] AC-2 `script` mode runs an executable `.sh` directly and a non-executable one via bash;
      `args` are appended (FR-2).
- [ ] AC-3 With `SKILL_BASH_ENABLED` unset, a `bash` request fails as a non-retryable business
      error naming the flag and spawns nothing (FR-3).
- [ ] AC-4 Malformed requests (neither/both of `command`/`script`, empty command, bad `cwd`,
      missing script) fail as business errors without spawning a process (FR-2).
- [ ] AC-5 A non-zero exit code fails the run as a non-retryable business error (FR-4).
- [ ] AC-6 A timeout or spawn failure fails the attempt as technical and is retried per the retry
      policy (FR-4, FR-5, FR-6).
- [ ] AC-7 Structured logs show start/finish/failure events and never the command or its output
      (FR-7).

## Open Questions

- Should a future spec add an allow-list of command prefixes or script directories? (Deferred;
  the opt-in gate is the only control for now.)

## Review Checklist

- [x] No implementation details leaked into this spec.
- [x] Every requirement is testable.
- [x] Scenarios cover the golden path and key edge cases.
- [x] Complies with `memory/constitution.md` (P1 spec-first; this file precedes the code).
