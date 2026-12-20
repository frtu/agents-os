# Eval: transcribe-youtube — Re-runs and dry runs never change existing files

## Case

| Field | Value |
| --- | --- |
| Case id | c-idempotent-safe-writes |
| Skill | transcribe-youtube |
| Behaviour | Re-runs and dry runs never change existing files |
| Source | synthetic fixture (`scripts/_fixture.py`) |

## Input

Video `aaaaaaaaaa1` pulled twice; video `bbbbbbbbbb2` with `--dry-run`.

## Run

`run_evals.py` E3

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Second run reports `skipped-exists` and the page bytes are unchanged | script | equal bytes |
| 2 | `--dry-run` reports `would-write` and the path does not exist | script | no file |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
