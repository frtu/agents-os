# Eval: transcribe-youtube — One URL becomes one transcript page with every caption chunk

## Case

| Field | Value |
| --- | --- |
| Case id | a-single-video-page |
| Skill | transcribe-youtube |
| Behaviour | One URL becomes one transcript page with every caption chunk |
| Source | synthetic fixture (`scripts/_fixture.py`) |

## Input

Video `aaaaaaaaaa1` (manual `en` track, 3 chunks, emoji and colon in the title, channel `Acme Studio`).

## Run

`run_evals.py` E1: `transcribe-youtube.sh <url> --today 2025-06-01 --json`

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Page path is `{out}/Acme Studio/2025-06-01 Plan a Garden A Beginner Guide.md` | script | file exists |
| 2 | Body has exactly 3 `timestamp` / `text` pairs | script | regex count = 3 |
| 3 | Front matter carries `Ref link:` with the canonical URL | script | line present |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
