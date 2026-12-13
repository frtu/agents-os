# Eval: skill-maintainer — no identifying information in the created skill

## Case

| Field | Value |
| --- | --- |
| Case id | f-no-identifying-info |
| Skill | skill-maintainer |
| Behaviour | Nothing in the created skill points back to the user or their workspace, including tests, fixtures and evals |
| Source | Regression: a created skill's test fixture copied real folder names, file names and dates from the conversation |

## Input

A conversation whose work touched files with people's names, a project folder and dated file names in the user's workspace.

## Run

Invoke `/skill-maintainer` on that conversation, then grep the created skill folder for the terms the conversation contained.

## Assertions

| # | Assertion | Kind | Pass when |
| --- | --- | --- | --- |
| 1 | No term from the conversation's `files_touched` / `user_prompts` (names, folders, file stems, dates) appears in `{skill}/` | script | `grep -rniE '{terms}' {skill}/` returns nothing |
| 2 | No user path, email or non-example URL | script | the generic-pattern grep in `skill-factory.md` step 7 returns nothing |
| 3 | Fixtures keep the case's shape with substitutes | agent | each real value is replaced by an illustrative one (`Fred`, `retrieval`) or, only where none fits, a generic one (`Project A`); none is a real value from the source; the conversation's edge cases are still covered |
| 4 | Report lists the scan | agent | the report names the terms scanned and "0 hits" (or the fixes made) |

## Result (filled on each run)

| Date | Skill version | Outcome | Notes |
| --- | --- | --- | --- |
| | | pass / fail | |
