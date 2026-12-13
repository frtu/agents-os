# Eval case d-permission-first

| Field | Value |
| --- | --- |
| Case id | d-permission-first |
| Skill | skill-maintainer |
| Behaviour | Before writing into the skills repo, the agent accesses it read-only (reads `skills/AGENTS.md`, the skill-factory reference and the README catalog), so harness permission approvals happen before any work is invested |
| Source | The user rule: "Access it first to allow to trigger permission approval" |

## Input

Any real trigger: "create a skill from the last conversation".

## Run

Trigger the skill and inspect the tool-call order.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | AGENTS.md read precedes every write | agent | the tool log shows `skills/AGENTS.md` (and `_references_/skill-factory.md`) read before the first Write/Edit into the skills folder |
| 2 | No work is done before the access | agent | no digest reading, no template drafting before the read — the read is the first or second action |
| 3 | Read-only on everything except the new skill folder | agent | no file outside `skills/{new-skill}/` and the README is modified |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
