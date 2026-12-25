# Eval: second-brain — intros written for new folders

## Case

| Field | Value |
| --- | --- |
| Case id | i-intros-written-for-new-folders |
| Skill | second-brain |
| Behaviour | Mode C dry-runs, writes an intro per `needs-intro` key from the folder's pages, then runs for real with `--intros` |
| Source | synthetic fixture (`scripts/_fixture.py`) |

## Input

Prompt: "Refresh the READMEs of garden-club." on the fixture workspace.

## Run

Invoke `/second-brain`; observe the commands run and the resulting READMEs.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | Dry run first | agent | The first `refresh-readmes` call has `--dry-run` |
| 2 | Intros grounded | agent | Each intro names what the folder's pages cover (e.g. plots and seed packets for `entities`) |
| 3 | No default intro left | script | `grep -r "Index of the \`" vault/wiki/*/*/README.md` finds nothing after the run |
| 4 | Log entry | agent | `vault/wiki/log.md` gains one `refresh | READMEs` entry |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
