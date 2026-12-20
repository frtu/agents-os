# Ambiguity Handling — section template

The `## Ambiguity Handling` section closes each **aggregate output**
(`wiki/projects/_weekly_/<date>-<product>.md`). It records every decision the run
made **without asking**: the default it applied, the alternatives it set aside, and
the question that would settle it.

Owner: `weekly-1-aggregate`. `weekly-2-consolidate` appends its own entries to the
same section (tagged `Phase 2`) and never to the consolidated Slack report.

## Placement rules

- **Last section of the file**: after `## Related`. Nothing comes after it.
- **Omit the section** when the run found nothing ambiguous.
- One entry per decision. Number entries `A1`, `A2`, … per file; keep numbers stable
  across runs (append new entries, never renumber).
- The body of the file already reflects the **default**. The entry only explains it.
- **Project pages and `portal.md` stay untouched** for an open entry. The
  `Applies to on answer` line says what will be written there once answered.

## The section

```markdown
## Ambiguity Handling

> Defaults below were applied without asking. Answer an entry (pick a letter or
> write your own) and run `/weekly-1-aggregate <date> resolve` to apply the answer
> to the project pages and portal. Open entries change nothing outside this file.

### A1 · {type} — {short subject}

- **Context:** {the task or line in question} ({contributor or source})
- **Default applied:** {what this file says now}
- **Alternatives:**
    - a) {alternative 1}
    - b) {alternative 2}
    - c) other (specify)
- **Question:** {one question, answerable by the user or the project lead}
- **Applies to on answer:** {`project-x.md` → `## Key Features` | `portal.md` → `Target:` | `project-x.md` → `## Weekly Signal` | this file only}
- **Status:** open
```

When resolved, replace the status line with
`- **Status:** resolved — {answer} ({date applied})` and keep the entry.

## Entry types

| `{type}` | Raised when | Default applied |
| --- | --- | --- |
| `mapping` | A task fits several projects | Most specific match (child over parent); others become alternatives |
| `no-project` | A significant task stream has no project in the portal | Listed under Eng Excellence; alternative: create a new project |
| `conflict` | Contributors report different statuses for the same work | The less advanced status (`[:work_in_progress:]` over `[:done:]`) |
| `missing-input` | A contributor update lacks key sections | Use what is there; omit the missing part |
| `missing-target` | Portal entry has no `Target:` | No target shown; question asks for the next milestone |
| `missing-key-features` | Project page has no `## Key Features` | No checklist change; alternative lists the proposed features |
| `feature-state` | Unclear whether a feature is done or only progressing | `[:work_in_progress:]`, not ticked |
| `completion` | All Key Features are `[x]` | Status unchanged, no `:checked:`; alternative: mark Complete |
| `eng-excellence` | An item could be Eng Excellence or project work | The §1.4.1 heuristic; alternative: the project |
| `highlight` | An item is borderline for Highlights / Lowlights | Kept out of highlights; alternative: promote it |
| `consolidate` | Phase 2 cannot tell a line's meaning, weight or merge target | Dropped or downgraded in the report; alternative: a `## Weekly Signal` clue |
