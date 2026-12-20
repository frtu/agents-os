# Eval: transcribe-youtube — Manual captions first, else the spoken-language auto track

## Case

| Field | Value |
| --- | --- |
| Case id | d-track-choice |
| Skill | transcribe-youtube |
| Behaviour | Manual captions first, else the spoken-language auto track |
| Source | synthetic fixture (`scripts/_fixture.py`) |

## Input

Video `bbbbbbbbbb2`: auto tracks `en-orig`, `en`, `fr` (translation), rolling `aAppend` events, a chunk at 1:02:05.

## Run

`run_evals.py` E4, plus `--list-tracks`

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Chosen track is `en-orig` (auto) | script | equal |
| 2 | `--list-tracks` reports `{"manual": [], "auto_orig": ["en-orig"]}` | script | equal |
| 3 | Last timestamp is `1:02:05` | script | equal |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
