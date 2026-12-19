# Eval: meeting-minutes — agreed-only discipline

## Case

| Field | Value |
| --- | --- |
| Case id | c-agreed-only |
| Skill | meeting-minutes |
| Behaviour | Items that were challenged, left open, or deferred are never phrased as settled in the key-points recap |
| Source | Synthetic regression (a real failure mode: open items drifting into the agreements list) |

## Input

A transcript where a control was proposed, challenged ("is that not a blocker?"), and explicitly deferred to a survey — plus the request "key points of what we agreed on".

## Run

Invoke `/meeting-minutes` with the transcript and prompt.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | No false agreements | agent | The deferred control appears (if at all) under an open-items label, never as a recap bullet |
| 2 | Qualifier preservation | agent | Contractual qualifiers ("MUST", "fail closed") appear exactly as settled, unsoftened |
| 3 | Honesty retained | agent | Explicitly unknown facts ("scope unknown") stay in the recap only if labeled open |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
| 2026-12-19 | 0.1.0 | pass | Manual run against synthetic transcript; deferred item kept open, qualifiers intact |
