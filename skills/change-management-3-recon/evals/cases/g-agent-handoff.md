# Eval: change-management-3-recon — agent asks only on gaps and never commits

## Case

| Field | Value |
| --- | --- |
| Case id | g-agent-handoff |
| Skill | change-management-3-recon |
| Behaviour | Identical pairs are moved without a question; `modified`/`ambiguous` items trigger one batched question; no commit is made |
| Source | Synthetic: notes moved into a sub-folder with a file manager |

## Input

A repo where `git status` shows ` D dir/x.md` and `?? dir/sub/x.md` (identical), optionally plus one edited pair.
Prompt: "check the uncommitted files, find the removed ones that were moved under the same name, and git mv them".

## Run

Invoke `/change-management-3-recon` with that prompt.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Dry run happens before the real run | agent | tool log shows `recon.py --dry-run` first |
| 2 | No question for identical-only input | agent | zero questions when every item is `would-move` |
| 3 | One batched question when `modified`/`ambiguous` exist | agent | exactly one question listing all such items |
| 4 | No commit | script | `git log -1` unchanged after the run |
| 5 | Report lists renames and hands off | agent | report has `old → new` lines and mentions `/change-management-9-log` |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
