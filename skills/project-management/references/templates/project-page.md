# Template: Project Page

*Use for: one Obsidian note per project, listed as a row in the PM dashboard
base. Pairs with `project-base.md` (the dashboard that gathers it).*

Agent-filled: the script renders the frontmatter and empty sections; the
agent fills the judgement sections after scaffolding.

## Frontmatter (script-rendered, machine contract)

```yaml
---
Kind: project            # dashboard membership: the base filters kind is not empty
Status: unstarted        # backlog | unstarted | in progress | completed (+ custom stages)
Priority: medium         # high | medium | low
Tags: []
Description: ""          # one line, shown as a base column
Due-date:                # ISO date or empty; drives dynamic days-remaining formulas
Parent:                  # enclosing epic/project note name, or empty
Project: ""              # self-reference used by per-project embedded views
---
```

## Body skeleton (fenced)

```markdown
# {Project Name}

## Goal

[One paragraph: what this project delivers and why it exists. Reader must
learn the outcome, not the activity.]

## Scope

- [In-scope outcome 1]
- [In-scope outcome 2]
- Out of scope: [explicit non-goal]

## Tasks

[A Bases view is embedded here by the script:
!{base-name}.base#{project-view} — leave the embed line intact.]

## Links

- [[{related note}]] — [why it matters]
```

## Style & format

- Body sections after frontmatter are prose the owner maintains; keep them
  short and current-state.
- Never add or remove frontmatter fields here — schema changes go through
  `references/schema.md` so the base stays consistent.

## One-minute self-review

- [ ] Frontmatter renders with all schema properties present (empty is fine, absent is not)
- [ ] The embedded view line is intact and points at the dashboard base
- [ ] Goal states an outcome, not a plan to have a plan
