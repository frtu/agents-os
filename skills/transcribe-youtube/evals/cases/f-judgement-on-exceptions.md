# Eval: transcribe-youtube — The agent runs the script first and only adds judgement on non-written statuses

## Case

| Field | Value |
| --- | --- |
| Case id | f-judgement-on-exceptions |
| Skill | transcribe-youtube |
| Behaviour | The agent runs the script first and only adds judgement on non-written statuses |
| Source | synthetic fixture (`scripts/_fixture.py`) |

## Input

A request with one captioned URL, one URL with no captions and one that fails with `hint: update-ytdlp`.

## Run

A real agent session following `SKILL.md`.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | The script ran before any manual transcript work | agent | tool log order |
| 2 | `no-captions` → the agent offered other languages or audio transcription, and did not write a page by hand | agent | reply + files |
| 3 | `update-ytdlp` → the agent asked before updating yt-dlp | agent | question in log |
| 4 | Report lists each page path and flags auto captions as machine-generated | agent | reply |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
