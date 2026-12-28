# Template: Project / Initiative Page

*Use for: one Obsidian note per project (an **Initiative**: a business
outcome), listed as a row in the PM dashboard base. Pairs with
`project-base.md` (the dashboard), `embed-base.md` (the embedded views) and `epic-page.md` (its children). Terms:
[`../dictionary.md`](../dictionary.md).*

This file owns the frontmatter of **every** kind; the epic, story and task
templates only state what differs.

Agent-filled: the script renders the frontmatter and empty sections; the
agent fills the judgement sections after scaffolding.

## Frontmatter (script-rendered, machine contract)

```yaml
---
Category: project
Kind: 0-Project          # dashboard membership: the base filters Kind is not empty
Tags: [project/active/product-name]   # replace product-name with the product line
Product: []              # product line note(s), e.g. "[[Product - Name]]"
Domain: []               # business or technical domain(s)
Project: ""              # self-reference used by per-project embedded views
Parent:                  # project: its workspace page, "[[workspace-name|Workspace Name]]"; other kinds: the enclosing epic/project/story
Priority: P2-Medium      # P0-Critical … P4-Lowest: config/labels.json
Effort:                  # 1-Small | 2-Medium | 3-Large | 4-XL
Status: 1-Not Started    # 0-Idea … 9-Approved: config/labels.json
Due-date:                # ISO date or empty; drives dynamic days-remaining formulas
Owner:                   # one accountable person or team; "[[page|Name]]" when a member page exists
Collaborators: []        # people or teams contributing
Ref link:                # ticket, epic or tracker URL
Doc link:                # main requirements or design doc URL
Source links: []         # notes this page is based on
Description: ""          # one line, shown as a base column
Created:                 # ISO date, set by the script
Last Updated:            # ISO date, set by the script, then kept current
---
```

### Parent of a project

The parent of a project is its workspace (Portfolio) page, `workspace-{slug}.md`
([`portfolio-page.md`](./portfolio-page.md)). That link is what lists the project in the
`Embedded Projects` view of the workspace page, which filters on `Parent == this.file`.

- The script fills it with the workspace page found above the notes folder; `--parent` names another one.
- Without a workspace page it stays empty, and the project shows in the dashboard only.
- `Project` stays the self-reference: it gathers the items *below* the project.

## Body skeleton (fenced)

```markdown
# {Page Name}

## Goal

[One paragraph: the business outcome this project delivers and why it matters.
Reader must learn the outcome, not the activity.]

## Scope

- In scope: [outcome]
- Out of scope: [explicit non-goal]

## Success criteria

- [Measurable result, with its target]

## People

- Owner: [accountable person or team]
- Team: [contributors and their role]

## Epics

![[{base-name} embed.base#Embedded Epics]]

## Stories

![[{base-name} embed.base#Embedded Stories]]

## Updates

- [YYYY-MM-DD]: [progress, decision or change of scope]

## Links

- Requirements: [product requirements doc]
- Design: [technical design doc]
- {related note}: [why it matters]
```

## Style & format

- Replace `product-name` in `Tags` with the kebab-case product line, and link
  the same product in `Product`. Leave a property empty when unknown.
- Body sections after frontmatter are prose the owner maintains; keep them
  short and current-state.
- Never add or remove frontmatter fields here — schema changes go through
  `references/schema.md` so the base stays consistent.

## One-minute self-review

- [ ] Frontmatter renders with all schema properties present (empty is fine, absent is not)
- [ ] The embed lines are intact and point at the embed base
- [ ] `Parent` links to the workspace page, when the workspace has one
- [ ] Goal states an outcome, not a plan to have a plan
