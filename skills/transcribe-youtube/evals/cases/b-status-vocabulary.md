# Eval: transcribe-youtube — Each failure shape maps to its fixed status and hint

## Case

| Field | Value |
| --- | --- |
| Case id | b-status-vocabulary |
| Skill | transcribe-youtube |
| Behaviour | Each failure shape maps to its fixed status and hint |
| Source | synthetic fixture (`scripts/_fixture.py`) |

## Input

A non-YouTube URL, video `ccccccccccc` (no captions), video `ddddddddddd` (yt-dlp "Video unavailable"), a playlist URL without `--playlist`.

## Run

`run_evals.py` E2

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Statuses are `not-youtube`, `no-captions`, `error` (hint `unavailable`), `not-youtube` | script | exact list |
| 2 | Exit code is 1 | script | code = 1 |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
