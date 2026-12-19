# Eval: meeting-minutes — mode selection

## Case

| Field | Value |
| --- | --- |
| Case id | a-mode-selection |
| Skill | meeting-minutes |
| Behaviour | The user asking for a postable recap ("key points", "draft my response for the thread", "what did we agree on") produces the key-points template, not full Q&A minutes |
| Source | Synthetic (derived from a real session's phrasing pattern) |

## Input

> "Draft my response for the sign-off thread — keep it short, express what we agreed on." (with a meeting transcript attached)

## Run

Invoke `/meeting-minutes` with the prompt above.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Template selected | agent | Output follows `minutes-key-points.md` (opening line + 3-6 agreement bullets + pointers), no Themes table, no Q&A sections |
| 2 | Tone rule applied | agent | If a tone/format reference note was named, output mirrors its opening style and bullet density |
| 3 | Boundary respected | agent | No judgments added beyond the source; every bullet traceable to transcript |

## Result (filled on each run)

| Date       | Skill version | Outcome | Notes                                                                                |
| ---------- | ------------- | ------- | ------------------------------------------------------------------------------------ |
| 2026-12-19 | 0.1.0         | pass    | Manual run against synthetic transcript; key-points template selected, tone mirrored |
