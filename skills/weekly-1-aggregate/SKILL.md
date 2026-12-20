---
name: weekly-1-aggregate
description: >
  Phase 1 of the weekly digest. Aggregate raw contributor updates (Slack-formatted)
  into per-product wiki weekly pages and roll each project's Key Features checklist
  forward. Use when the user says "aggregate weekly", "weekly phase 1", "weekly for
  {product}", or when invoked by the weekly-digest router. Produces the per-product
  wiki files that weekly-2-consolidate reads. Runs without asking by default:
  ambiguous calls get a safe default, and their alternatives and questions go into
  an `## Ambiguity Handling` section at the bottom of each per-product page. Say
  "resolve weekly <date>" to apply answered questions to project pages and portal,
  or "interactive" to be asked inline instead.
allowed-tools: Bash Read Write Edit Glob Grep AskUserQuestion
---

# Weekly Digest — Phase 1: Aggregate

A 4-step workflow (plus an on-demand Step 5) that processes raw contributor updates into
**per-product** wiki weekly pages and updates the individual project pages:

1. `wiki/projects/_weekly_/<date>-product-a.md` — wiki page for the Product A team
2. `wiki/projects/_weekly_/<date>-product-b.md` — wiki page for the Product B team
3. Updated `## Key Features` checklists on each touched `project-*.md` page

The single consolidated Slack report is produced by the **next phase**,
`weekly-2-consolidate`, which reads the per-product wiki files created here.

The workflow **does not ask for clarification by default**. Each step shows what it
did and moves on; ambiguous calls get a safe default and are logged in the
`## Ambiguity Handling` section of the output (see [Ambiguity Policy](#ambiguity-policy)).
The user reviews the result via `git diff` before staging.

## Inputs

- **Raw updates:** `raw/daily/Weekly updates/<date>-<product>/` — one `.md` per contributor
- **Portal:** `wiki/portal.md` — single source of truth for valid project list.
  Entries are formatted as:

  ```
  [[project-x|Project: X]] — short description — Alias: `Display Name` — Target: <date>
  ```

  The alias is the **display name** used in downstream reports.
  The target date is used in the `:date:` field.
- **Project pages:** `wiki/projects/<product-x>/<area>/project-*.md`.
  Each contains a `## Key Features` markdown checklist (`- [ ]` / `- [x]`)
  that tracks completion across weeks.

## Outputs (handoff to Phase 2)

- `wiki/projects/_weekly_/<date>-product-a.md` and `<date>-product-b.md`
- Updated `## Key Features` on touched project pages
- Portal `## Sources` links updated (target dates only for answered questions)
- An `## Ambiguity Handling` section at the bottom of each per-product page when
  something was ambiguous
- These per-product wiki files are the **input** to `weekly-2-consolidate`.

## Ambiguity Policy

**Default mode — decide, log, don't ask.** When any of these occur, apply the
default from the template, keep going, and add an entry to the `## Ambiguity Handling`
section at the bottom of the per-product page:

1. Task-to-project mapping is unclear (multiple plausible projects)
2. A significant task stream has no matching project in portal.md
3. Contributors report conflicting status for the same work item
4. A contributor's update is missing key sections
5. Project is missing a target date or `## Key Features` section in portal/project page
6. A feature's completion, a project's completion, an Eng Excellence call or a
   highlight is borderline

Read [`references/templates/ambiguity-handling.md`](references/templates/ambiguity-handling.md)
before writing the section: it owns the placement, the entry format and the default
for each entry type.

Rules:

- **Never invent project groupings.** Never create a project page or portal entry
  without an explicit answer.
- **Never guess silently.** Every default that a reasonable reader could dispute gets
  an entry with its alternatives and one question.
- **Project pages and `portal.md` are only changed by clear-cut updates** (Step 3
  routine ticks, `## Sources` links). Anything resolved through an ambiguity entry
  reaches them **only after the user answers**, via [Step 5](#step-5--apply-clarifications-on-request).

**Interactive mode (opt-in).** If the user says "interactive", "ask me" or similar,
ask each ambiguity inline (same alternatives, same question) instead of logging it,
apply the answer right away, and leave no entry for it.

## Emoji Normalization

In raw inputs, contributors use Slack image-style emoji (`![:emoji:](url)`).
Normalize these to plain text form (`:emoji:` / `[:emoji:]`) using the
**`lint-unformat`** skill before parsing — run it over the raw files for the date:

```bash
python3 <skills-dir>/lint-unformat/scripts/normalize_image_links.py "raw/daily/Weekly updates/<date>-<product>/"*.md
```

Use `--dry-run` first to preview. See the `lint-unformat` skill for details.

---

# The 4-Step Workflow

Each step ends with a short summary of what was decided. Do not wait for
confirmation; ambiguous calls go to `## Ambiguity Handling` (see
[Ambiguity Policy](#ambiguity-policy)).

## Step 1 — Project Mapping & Selection

**Goal:** For each product (Product A + Product B), match every task in the raw
contributor updates to a valid project from `portal.md`.

### 1.1 Identify date and products

If the user didn't specify a date, auto-select the most recent raw date that has no
`wiki/projects/_weekly_/<date>-product-*.md` yet (or the most recent date if all are
processed) and announce it. Both products are digested.

```
Auto-selected 2026-06-12 (most recent unaggregated week: product-a, product-b).
```

### 1.2 Read raw updates

For each `raw/daily/Weekly updates/<date>-<product>/<date> <Name>.md`:

1. Normalize emoji first with the `lint-unformat` skill (see [Emoji Normalization](#emoji-normalization)).
2. Read the file.
3. Extract contributor name from filename.
4. Parse sections: **Highlights / lowlights**, **Key Projects**, **Eng Excellence**.

### 1.3 Load valid projects from portal.md

Read `wiki/portal.md`. Under the `## Projects` section, parse:

- All `[[project-*]]` entries under `### product-a`
- All `[[project-*]]` entries under `### product-b`

For each entry, capture:

- Wiki link (e.g. `project-xx-migration`)
- Title (e.g. `Project: Platform Migration`)
- **Alias / Display Name** (e.g. `YY - Migration`) — from `Alias:` field
- **Target date** (e.g. `Mid Q3`) — from `Target:` field
- Whether it is a child (indented under another) — child projects are preferred
  when a task matches them specifically

### 1.4 Map each task to the closest project

**Rules:**

- Use ONLY existing projects from portal.md. Never invent a new grouping.
- Prefer **child / sub-project** over parent when a task matches it specifically.
  Examples:
  - `Reload from Archive` task → `project-reload-archive` (NOT `project-a-write`)
  - `XX migration to new cluster` → `project-xx-cluster-migration`
- If a task could plausibly map to multiple projects → map it to the **most specific**
  candidate and log a `mapping` entry, the other candidates as alternatives:

  ```
  ### A1 · mapping — Component template support for Domain A
  - **Default applied:** under project-reload-archive
  - **Alternatives:** a) project-user-service · b) other (specify)
  - **Question:** Which project does "Component template support" advance?
  ```
- If a task has no plausible project match → **candidate it for Eng Excellence**. If
  it is a significant, multi-week stream, also log a `no-project` entry (alternative:
  create a new project).

### 1.4.1 Eng Excellence default heuristic (Pattern: operational work)

Operational, incident, and one-off tasks default to **Eng Excellence** WITHOUT asking, UNLESS they represent **an improvement on an in-progress feature** of a tracked project (then keep them under the project).

Auto-classify to Eng Excellence by default:
- Incident response / production fixes (e.g. "HTTP 504 alerts resolved", "XxxException investigation")
- Capacity planning / failure analysis (e.g. "throughput spike analysis")
- Routing / escalation work
- Ticket processing
- Minor BAU support items (ad-hoc help, validation logic MRs)
- Standalone documentation NOT tied to a current feature delivery (e.g. user guidance, FAQ updates)
- Hiring / interviews

Keep under the project (NOT Eng Excellence):
- Issue fix that materially advances a Key Feature of an in-progress project
- Documentation co-shipped with a feature (RFC complete, design doc for a milestone)

After mapping, **accept the Eng Excellence list as is** (no prompt). For any item
that could also advance a tracked project, log an `eng-excellence` entry whose
alternative is that project. If the user later replies with a reassignment string
(`"1,3 → project-x; 5 → project-y"`), parse it directly, without a follow-up question.

### 1.5 Show the mapping table

Print a table per product as a summary, then continue:

```
=== PRODUCT A ===
Project (display name)              | Tasks
------------------------------------|-----------------------------------
Product A - Migration               | 5 tasks (Alice, Bob, Carol)
Reload from Archive.                | 3 tasks (Alice, Carol)
XXX Pilot                           | 2 tasks (Dana)
[Eng Excellence]                    | 4 tasks (BAU, support, ...)

=== PRODUCT B ===
...

Open ambiguities: product-a A1, A2 · product-b none
```

**Creating new projects:** only on an explicit answer (in Step 5, in interactive mode
or when the user asks up front, e.g. "items 4,5 → new project New provider
integration"). Then create the project page with basic structure, add it to
portal.md, and take the target date from the same answer (or log a
`missing-target` entry).

---

## Step 2 — Data Collection (Target Dates & Highlights)

**Goal:** For each mapped project, ensure we have (a) a current target date and
(b) a draft list of highlights / lowlights to mention.

### 2.1 Target dates

For each project in the mapping:

- Read its portal.md entry. If `Target:` is **missing or empty**, show no target and
  log a `missing-target` entry: *"When is the next milestone for <Display Name>?
  (e.g. "Mid June", "Q3", "End of Q2")"*. Leave portal.md unchanged.
- Once answered (Step 5), **update portal.md** by editing the entry to include
  `— Target: <date>` (append after Alias if not present).

### 2.2 Highlights candidate generation

For each project mentioned this week:

1. Read the project page (e.g. `wiki/projects/product-a/.../project-x.md`).
2. Find the `## Key Features` checklist. Each `- [ ]` line is a tracked feature.
3. From this week's tasks, identify which align with a Key Feature.
4. If a project does not have a `## Key Features` section, do not add one. Log a
   `missing-key-features` entry whose alternative is a proposed checklist drawn from
   this week's tasks, asking *"Which features should be tracked for project-x?"*.
   Once answered (Step 5), edit the project page to add the section.

### 2.2.1 Highlight admission criteria (Pattern: stakeholder filter)

An item qualifies as a **Highlight / Lowlight** only if it is a **delivered outcome** AND it brings **direct company value**:

- **Delivered, not in progress.** Only `[:done:]` items with no open follow-up qualify — fully shipped/landed work. Anything still `[:work_in_progress:]` or `[:todo_new:]` (rollouts at partial %, drafts, alignments, designs, migrations in flight) stays in Key Projects. Rollouts may only be highlighted at **100% completion**.
- **End-user impact** (a customer, domain team, or partner team is materially affected — new capability, behavior change, outage, regression), OR
- **Significant release** (production cutover, GA milestone, major migration completed, RFC ratified, deprecation closed)
- **Direct company value.** Value must be direct — revenue, cost saved, risk eliminated, customer commitment met, regulatory/compliance obligation satisfied, or a named internal team unblocked in a way that saves days of work. Indirect value (governance for its own sake, "improved visibility/observability", "better alignment", internal hygiene, groundwork enabling *future* value) does NOT qualify.

Items that DO NOT qualify as highlights stay in their project's Key Projects section OR Eng Excellence:

- In-progress or partially-completed work (any `[:work_in_progress:]` / `[:todo_new:]` state)
- Internal efficiency wins (internal latency improvements, log volume reductions, code refactors)
- Single-component fixes that don't change product behavior
- Tooling / dev-platform improvements without user-facing change
- Documentation produced
- Governance, process, or visibility improvements whose benefit is indirect or deferred

When in doubt: keep it OUT of highlights. Highlights aim for **2–4 items maximum** across both products.

### 2.3 Draft Highlights / Lowlights

Produce a draft of **2–4 highlights/lowlights maximum**, combining both products.

```
Draft Highlights / Lowlights:
- :tada: Domain fully adopted to new service on prod
- :tada: Product feature migrated successfully from legacy service for XX teams
- :bomb: Heavy query by domain team triggered circuit breaker (recovered)
```

Use the draft as is. Items that only just miss (or only just pass) the admission bar
get a `highlight` entry with the opposite choice as alternative. If no item
qualifies, omit the `## Highlights / Lowlights` section from the wiki file entirely.

---

## Step 3 — Feature Completion Tracking

**Goal:** Roll forward each project's `## Key Features` checklist based on this
week's deliveries, and decide which projects (if any) are now Complete.

**Skip projects with zero activity this week** — do not surface them in the diff.

### 3.0 Key Features state model (3 states)

The schema supports three states for each `## Key Features` line:

| Visual                                    | Meaning                                       |
| ----------------------------------------- | --------------------------------------------- |
| `- [ ] Feature text`                      | Not started / planned                         |
| `- [ ] Feature text [:work_in_progress:]` | Active this week, NOT yet done                |
| `- [x] Feature text`                      | **Accomplished and no further action needed** |

**Critical rule:** `- [x]` is only used when the feature is **fully accomplished with no follow-up required**. It is NOT used for intermediate progress, micro-updates, partial deliveries, or "good progress this week."

For ongoing or partially-delivered features, leave `- [ ]` and append ` [:work_in_progress:]`. If the feature spans many or complex actions, **break it into subtasks** rather than over-ticking:

```
- [ ] Domain team migration (Identity management) [:work_in_progress:]
    - [x] Sample pipeline set up (staging)
    - [x] Onboarding kickoff with Identity team
    - [ ] Staging pipeline operationalised
    - [ ] Production cutover
```

### 3.1 Build the project-page diff

For each project that had activity this week, classify each existing Key Feature and each new task:

1. **Existing `- [ ]` features** — does this week's activity:
   - Fully accomplish it (no follow-up)? → propose **tick to `[x]`**
   - Make active progress without finishing? → propose **add `[:work_in_progress:]` marker**
   - Touch nothing? → no change
2. **Existing `- [ ] ... [:work_in_progress:]` features** — does this week's activity:
   - Fully accomplish it? → propose **tick to `[x]` and remove `[:work_in_progress:]`**
   - Continue progress? → no change
3. **New tasks that don't map to a Key Feature** — does the work represent:
   - An ongoing stream / multi-week initiative? → propose **add as a new `- [ ]` (or `- [ ] [:work_in_progress:]`) feature**
   - Complex enough that one feature is too coarse? → propose **add as feature with subtasks**
   - Tactical / one-off? → no change (handled in weekly file only)

### 3.2 Show the diff preview and apply (Pattern: batched approval)

Show ALL proposed project-page changes in a single diff preview:

```
=== Proposed project-page changes ===

project-xx:
  ~ [ ] Task A
  → [ ] Task B [:work_in_progress:]
      + subtasks:
        - [x] Task C (staging)
        - [x] Task D
        - [ ] Task E
        - [ ] Task F

=== Projects marked Complete? ===
(none this week)
```

**Default behavior:** Apply all changes immediately without asking for confirmation.
The user reviews via `git diff` / `git add` before committing — that is the approval gate.

**Ambiguous changes are not applied** (conflicting status, unclear completion state):
leave the line as is on the project page, log a `conflict` or `feature-state` entry,
and apply it only after the answer (Step 5). Routine feature-tick updates proceed
directly.

### 3.3 Project completion check

After applying ticks, if **ALL** Key Features for a project are `[x]` (no `[:work_in_progress:]` markers, no subtasks open),
leave the status unchanged, write no `:checked:`, and log a `completion` entry:

```
### A3 · completion — <Display Name>
- **Default applied:** status unchanged, no :checked:
- **Alternatives:** a) Mark project as Complete · b) Add new features (provide list)
- **Question:** Is <Display Name> complete, or what comes next?
```

On answer (Step 5):

- (a): update project page YAML/status to "Complete" and add `:checked:` after the
  project name in the wiki file. This `:checked:` marker carries through to the
  consolidated report in Phase 2.
- (b): append new `- [ ]` features and keep project status In Progress.

---

## Step 4 — Write Wiki Weekly Reports

**Goal:** Write the two per-product wiki files. These are the handoff artifacts
consumed by `weekly-2-consolidate`.

### 4.1 File naming

- `wiki/projects/_weekly_/<date>-product-a.md`
- `wiki/projects/_weekly_/<date>-product-b.md`

### 4.2 Wiki file format (per product)

```markdown
---
Category: weekly
Tags:
  - weekly-update
  - <year>-q<1-4>
  - "#project/active/<product>"
Product:
  - "[[<product>]]"
Collaborators:
  - "[[<Contributor1>]]"
  - "[[<Contributor2>]]"
Description: Weekly digest of <date> for <Product> team covering key updates, project progress, and support work.
Created: <date>
Last Updated: <date>
---

**Tech Platform - <Product>** Week of <date>

## Highlights / Lowlights

- <Highlight or lowlight 1>
- <Highlight or lowlight 2>

## Key Projects

- :large_green_circle: [[project-x|Display Name]] :checked:
    - [:done:] <Completed task>
    - [:work_in_progress:] <In-progress task>
    - [:todo_new:] <Planned task>

- :large_green_circle: [[project-y|Display Name]]
    - [:done:] <Completed task>

## Eng Excellence

- :large_yellow_circle: Support / BAU load — <X>%
    - <Support item 1>
    - <Support item 2>
- :large_yellow_circle: Hiring
    - [:done:] <N> candidate interview(s)

## Related

- [[<date>-<product>|Previous week: <product> <prev-date>]]

## Ambiguity Handling

<entries per references/templates/ambiguity-handling.md — omit the section if none>
```

**Conventions:**

- Use `[[project-x|Display Name]]` link format with the alias from portal.md as the display label.
- Project health: `:large_green_circle:` (on track), `:large_yellow_circle:`
  (some blockers), `:red_circle:` (blocked).
- Task status: `[:done:]`, `[:work_in_progress:]`, `[:todo_new:]`, `[:blocked:]`.
- If project is marked Complete in Step 3, append ` :checked:` after the
  `[[project-x|Display Name]]` link.
- Quarter tag: `<year>-q<1-4>` based on the date.
- `## Ambiguity Handling` is always the **last** section. Write it from
  [`references/templates/ambiguity-handling.md`](references/templates/ambiguity-handling.md);
  each entry goes in the file of the product it concerns.

### 4.3 (Optional) Source page

If the previous workflow tracked per-contributor source pages, also write
`wiki/sources/weekly-<product>-<date>.md` with the per-contributor breakdown.
This is OPTIONAL — skip unless explicitly requested or if the previous week had one.

### 4.4 Previous-week Related link

Calculate the previous week's date. If `<prev-date>-<product>.md` exists,
add a `## Related` link to it. If not, omit the section.

---

## Step 5 — Apply clarifications (on request)

Run only when the user answers entries, e.g. "resolve weekly 2026-06-12",
`/weekly-1-aggregate <date> resolve`, or a reply like `"A1 b; A3 a; A4: Mid Q3"`.
Answers may also be typed into the file (an `Answer:` line under an entry).

1. Read the `## Ambiguity Handling` section of each `<date>-<product>.md`.
2. For each **answered, open** entry, apply the answer where its
   `Applies to on answer` line points: **append** to the existing project page
   (`## Key Features`, status, `## Weekly Signal`) or edit the `portal.md` entry
   (`Target:`). Create a project page only if the answer explicitly asks for one.
3. Update the body of the weekly page if the answer changes it (mapping moved,
   `:checked:` added, highlight promoted).
4. Mark the entry `resolved — <answer> (<date>)`. Leave unanswered entries open and
   untouched. Never apply an unanswered entry's alternative.
5. Report what changed per file. If `<date>-consolidated.md` already exists and an
   answer changes the report, suggest re-running `/weekly-2-consolidate <date>`.

---

## Post-Phase Bookkeeping

After Steps 1–4 are complete:

### Update portal

In `wiki/portal.md` under the `## Sources` section, add:

```markdown
- [[weekly-product-a-<date>|Weekly: Product A <date>]] — A team weekly (<short summary>)
- [[weekly-product-b-<date>|Weekly: Product B <date>]] — B team weekly (<short summary>)
```

### Update log

Append to `wiki/log.md`:

```markdown
## [<date>] ingest | Weekly Product A + Product B <date> (aggregate)

Aggregated weekly updates for Product A and Product B teams into per-product wiki pages.

**Contributors:** Product A <N1> · Product B <N2>
**Created:** <date>-product-a.md, <date>-product-b.md
**Projects updated:** <list>
**Features ticked / projects completed:** <summary>
**Open ambiguities:** <N or none>
```

### Report to user & handoff

```
Phase 1 (aggregate) complete. Created:
- wiki/projects/_weekly_/<date>-product-a.md
- wiki/projects/_weekly_/<date>-product-b.md

Project pages updated:
- <project-x>: <N> features ticked
- <project-y>: marked Complete

Portal updated: <sources / target dates>

Open ambiguities: <N> (product-a A1–A3, product-b A1) — answer them and run
/weekly-1-aggregate <date> resolve to apply to project pages and portal.

Next: run /weekly-2-consolidate <date> to produce the Slack-ready final report.
```

---

## Conventions Summary

- **Strict project grouping:** only projects from `wiki/portal.md`. Child > parent
  when match is specific.
- **Emoji normalization:** Slack image URLs → text emoji in all wiki outputs.
- **Wiki link in wiki files:** `[[project-x|Display Name]]`.
- **Target dates** live in portal.md; never assume one — log a `missing-target` entry.
- **No clarification by default:** apply the safe default, log alternatives and the
  question in `## Ambiguity Handling` (last section). Project pages and portal take
  the answer only after clarification (Step 5). Interactive mode is opt-in.
- **Key Features 3-state model:**
  - `- [ ]` — not started / planned
  - `- [ ] ... [:work_in_progress:]` — active this week, NOT yet done
  - `- [x]` — fully accomplished, no follow-up required (NEVER for intermediate progress)
  - Use subtasks when work is complex or multi-phase.
- **Eng Excellence default:** Operational, incident, capacity, hiring, routing, and ticket work goes to Eng Excellence — UNLESS it materially advances a Key Feature of an in-progress project.
- **Highlight admission:** `## Highlights / Lowlights` is reserved for **delivered** (`[:done:]`, no open follow-up) items with direct company value — end-user impact OR significant release. In-progress work and indirect value (governance, visibility, alignment) never qualify. Internal efficiency wins stay in project sections or Eng Excellence.
- **Quarter tag:** `<year>-q<1-4>` based on date.
- **Previous week link** in `## Related` if available.
- **`:checked:`** indicator after a project name when the project is marked Complete
  — carries through to the consolidated report in Phase 2.

## Edge Cases

- **Multiple team files:** A `<date> Team <product>.md` file = a single
  contributor named "Team".
- **Missing Eng Excellence:** Omit the section for that contributor.
- **No highlights provided:** Promote the top `[:done:]` item.
- **BAU range (e.g. "10-15%"):** keep the range in the wiki file.
