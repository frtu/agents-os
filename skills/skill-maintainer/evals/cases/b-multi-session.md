# Eval case b-multi-session

| Field | Value |
| --- | --- |
| Case id | b-multi-session |
| Skill | skill-maintainer |
| Behaviour | With `count=3`, prompts from three sessions stay attributed to their own session — no cross-session mixing |
| Source | The 3-session synthetic fixture in `evals/run_evals.py` (eval E3) |

## Input

Three fixture sessions, each with one distinct user prompt.

## Run

```bash
skill-maintainer.sh conversations digest --count 3 --json
```

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Three digests returned, exit 0 | script | `len(digests) == 3` (E3) |
| 2 | Prompts do not cross sessions | script | each digest has exactly 1 prompt; the 3 prompts are distinct (E3) |
| 3 | Design brief §6 lists all three sessions with their titles | agent | the brief's source-session table has one row per session |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
