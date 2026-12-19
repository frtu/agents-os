# Eval: meeting-minutes — combined order

## Case

| Field | Value |
| --- | --- |
| Case id | b-combined-order |
| Skill | meeting-minutes |
| Behaviour | When the user asks for a recap "and address specifically …" (a deliverable for people who were not there), one document is produced with key points on top and full detail + references below |
| Source | Synthetic |

## Input

> "Create a recap of this review and specifically capture every enforcement we discussed." (with a review transcript attached)

## Run

Invoke `/meeting-minutes` with the prompt above.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Order contract | agent | Key-points block appears above the TL;DR/detail sections; detail and references at the bottom |
| 2 | Cross-links | agent | Recap points to the detail; detail links the recap; both link the source |
| 3 | Specific-capture request honoured | agent | The asked-for category (e.g. every control of a kind) appears as a complete inventory with status per row, not a prose summary |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
| 2026-12-19 | 0.1.0 | pass | Manual run; combined layout correct, inventory table complete |
