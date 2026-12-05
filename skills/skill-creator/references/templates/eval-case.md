# Eval: {skill-name} — {behaviour under test}

*Use for: one eval case in `evals/cases/`. Each case feeds a concrete input to
the skill and checks the output against assertions. Copy this file per case and
register it in `evals/cases/README.md`.*

## Case

| Field | Value |
| --- | --- |
| Case id | {letter}-{slug} |
| Skill | {skill-name} |
| Behaviour | [the single behaviour this case pins: a trigger, a status mapping, a format rule, a boundary] |
| Source | [where the input came from: a real session, a synthetic fixture, a regression someone hit] |

## Input

[The exact input the eval feeds the skill: a fixture path, a pasted prompt, a
command line. For script-backed checks, the literal command.]

## Run

[How to execute the skill for this case — the command the runner or agent
invokes, with `--json` / `--dry-run` where applicable.]

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | [what is checked] | script / agent | [objective check or review criterion] |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
| | | pass / fail | |
