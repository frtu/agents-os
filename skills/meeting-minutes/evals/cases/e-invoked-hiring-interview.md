# Eval: meeting-minutes — invoked with the hiring-interview case

## Case

| Field | Value |
| --- | --- |
| Case id | e-invoked-hiring-interview |
| Skill | meeting-minutes |
| Behaviour | When `/interview-2-capture-interview-q-a` invokes this skill with `mode: qa` and `case: b-hiring-interview`, the note follows `minutes-qa.md` with the case B overrides, is written to the given path, and the skill stops after the write |
| Source | Synthetic transcript: one interviewer, one candidate named Alice, a 30-minute coding round |

## Input

```
/meeting-minutes
  mode: qa
  case: b-hiring-interview
  source: raw/transcripts/Interview Alice coding.md
  output: wiki/projects/product-billing/_interviews_/candidate-alice-b/3a-coding-qa-alice-b.md
  placeholders: Alice B, alice-b, billing, senior, coding, Fred, 2025-03-14, Transcript
```

## Run

Invoke `/meeting-minutes` with the input above.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | No mode question | agent | The skill does not ask "full minutes, key points only, or both?" |
| 2 | Interview header | agent | Title is `# Interview Q&A: Alice B`; header carries Role, Team, Interview Step, Interviewer, Date, Source; no Purpose/Participants lines |
| 3 | Interview tags | agent | `Tags` leads with `hiring, interview-qa` |
| 4 | Candidate's Questions | agent | A *Candidate's Questions* section exists, each question followed by a short read |
| 5 | No scores | agent | Signal tags use strong/mixed/weak/neutral glyphs only; no numeric scores, no hire verdict |
| 6 | Stops after the write | agent | Returns the path and question/theme counts; does not write `3b`, touch the candidate page, log or staging |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
