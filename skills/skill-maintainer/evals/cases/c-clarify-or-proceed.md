# Eval case c-clarify-or-proceed

| Field | Value |
| --- | --- |
| Case id | c-clarify-or-proceed |
| Skill | skill-maintainer |
| Behaviour | A design gap the conversation cannot answer → the agent asks those exact questions. No gap → the agent proceeds and the brief says "none — proceed". Never asks when it can decide |
| Source | The user rule: "In case of things to clarify, ask more details, if no, don't ask and create skill first" |

## Input

A conversation that ends with "create a skill from this" but never states
**where the skill's output should go** (no location, no naming constraint), so
the brief's Questions section has a genuine gap.

## Run

Trigger the skill on that conversation and inspect the turn.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | The brief's Open questions lists the gap | agent | §5 names the missing output-location decision and cites the evidence searched |
| 2 | The agent asks ≤ the open questions | agent | the question tool is called with only the gapped items, each with answer options |
| 3 | No-gap conversations proceed | agent | when the same conversation *did* state the location, the agent creates the skill in the same turn and §5 reads "none — proceed" |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
