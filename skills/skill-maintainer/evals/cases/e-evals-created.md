# Eval case e-evals-created

| Field | Value |
| --- | --- |
| Case id | e-evals-created |
| Skill | skill-maintainer |
| Behaviour | Every skill this skill creates ships its own evals: an `evals/` folder (or `scripts/test_*.py` for script-only skills) whose eval command runs green |
| Source | The user rule: "make sure some evals are created to test this skill" |

## Input

Any real run that creates a skill.

## Run

After the created skill is finished, run its eval command.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | The new skill has evals | agent | `skills/{new-skill}/evals/` (README + ≥1 case, or a runner) exists, or `scripts/test_*.py` for script-only skills |
| 2 | The evals pass | agent | the created skill's eval/test command exits 0 on first run |
| 3 | Evals match the skill's promise | agent | ≥1 eval covers the trigger behaviour (not only the scripts), following `skill-maintainer/references/templates/eval-case.md` |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
