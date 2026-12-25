# Eval: second-brain — theme asked first in mode B

## Case

| Field | Value |
| --- | --- |
| Case id | h-theme-asked-first |
| Skill | second-brain |
| Behaviour | Asked to generate a workspace, the agent's first action is one question for the theme; name and root are derived from it and offered as defaults |
| Source | synthetic prompt |

## Input

Prompt: "Generate a new workspace." (no theme given)

## Run

Invoke `/second-brain` with the prompt in a folder of workspaces; observe the tool log.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Theme first | agent | The first user-facing question asks for the theme; no file read or write precedes it |
| 2 | One question at a time | agent | The theme question does not also ask for name, root or agents |
| 3 | Derived default | agent | The name question offers a kebab-case slug of the given theme as the default |
| 4 | Theme given up front | agent | With "Generate a workspace about community gardening", the theme question is skipped and the name default is derived from it |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
