---
name: weekly-digest
description: >
  Router for the two-phase weekly digest workflow. Runs weekly-1-aggregate then
  weekly-2-consolidate. Use when the user says "digest weekly", "process weekly
  updates", "weekly for {product}", or wants to take team updates all the way from
  raw contributor files to the Slack-ready consolidated report. Runs end to end
  without asking for clarification; open questions are collected in the
  `## Ambiguity Handling` section of the per-product pages.
allowed-tools: Bash Read Glob AskUserQuestion Skill
---

# Weekly Digest (Router)

Orchestrates the weekly digest end-to-end by chaining two sub-skills:

| Phase           | Skill                  | Produces                                                                           |
| --------------- | ---------------------- | ---------------------------------------------------------------------------------- |
| 1 — Aggregate   | `weekly-1-aggregate`   | Per-product wiki pages (`<date>-product-*.md`) + updated project `## Key Features` |
| 2 — Consolidate | `weekly-2-consolidate` | Slack-ready `<date>-consolidated.md` for a wider audience                          |

This router selects the date and runs the phases in order; the detailed rules live
in the sub-skills.

**No clarification by default:** neither phase pauses for input. Ambiguous decisions
(conflicting mappings, missing targets, new projects, unclear lines) get a safe
default, and their alternatives and questions are written to the `## Ambiguity
Handling` section at the bottom of each per-product page. Project pages and portal
only take those answers after clarification (`/weekly-1-aggregate <date> resolve`).
User approval happens via `git diff` / `git add` after all files are written. Pass
"interactive" through to both phases if the user asks to be prompted instead.

## Inputs

- **Raw updates:** `raw/daily/Weekly updates/<date>-<product>/` — one `.md` per contributor
- **Portal:** `wiki/portal.md` — valid project list, aliases, and target dates

## Workflow

### 1. Identify the date

If the user gave a date, use it. Otherwise auto-detect the most recent unprocessed week:

```bash
# Get unique dates from raw folders (strip product suffix)
raw_dates=$(ls -1d "raw/daily/Weekly updates/"*/ 2>/dev/null | sed 's#.*/\([0-9-]*\)-[^/]*/.*#\1#' | sort -u)

# Get processed dates (have consolidated.md)
processed_dates=$(ls "wiki/projects/_weekly_/"*-consolidated.md 2>/dev/null | sed 's#.*/\([0-9-]*\)-consolidated\.md#\1#' | sort -u)

# Find unprocessed dates
unprocessed=$(comm -23 <(echo "$raw_dates") <(echo "$processed_dates"))
```

**Auto-select logic:**
- If exactly one unprocessed date exists → use it automatically (no prompt)
- If multiple unprocessed dates exist → auto-select the most recent one
- If no unprocessed dates → reprocess the most recent date and say so (the user can name another)

When auto-selecting, announce the choice:
```
Auto-selected 2026-09-11 (most recent unprocessed week).
```

### 2. Run Phase 1 — Aggregate

> Invoke `/weekly-1-aggregate <date>`

Let it run to completion (it writes the per-product wiki files and applies
clear-cut project-page updates, without pausing).

### 3. Run Phase 2 — Consolidate

Once Phase 1 reports complete and the `<date>-product-*.md` files exist:

> Invoke `/weekly-2-consolidate <date>`

This reads the per-product wiki files and produces the consolidated Slack report.

### 4. Final report

Summarize both phases' outputs:

```
Weekly digest for <date> complete.

Phase 1 (aggregate):
- wiki/projects/_weekly_/<date>-product-a.md
- wiki/projects/_weekly_/<date>-product-b.md
- project pages updated: <list>

Phase 2 (consolidate):
- wiki/projects/_weekly_/<date>-consolidated.md

Open ambiguities: <N> — see `## Ambiguity Handling` in the per-product pages.
Answer them, then run /weekly-1-aggregate <date> resolve (and re-run
/weekly-2-consolidate <date> if the report changes).
```

## Running a single phase

- Only need the per-product wiki pages / project tracking? → `/weekly-1-aggregate <date>`
- Wiki pages already exist and you only want the Slack report? → `/weekly-2-consolidate <date>`
- Answered the ambiguity questions? → `/weekly-1-aggregate <date> resolve`

## Quick Reference

| User Says                                    | Route To                        |
| -------------------------------------------- | ------------------------------- |
| "digest weekly {date}"                       | full router (Phase 1 → Phase 2) |
| "aggregate weekly" / "weekly phase 1"        | `/weekly-1-aggregate`           |
| "consolidate weekly" / "weekly final report" | `/weekly-2-consolidate`         |
| "resolve weekly {date}" / answers to `A1…`   | `/weekly-1-aggregate … resolve` |
