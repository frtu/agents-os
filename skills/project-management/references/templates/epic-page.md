# Template: Epic Page

*Use for: one planning container that groups the Stories contributing to one project (Initiative). Pairs with `project-page.md` (parent) and `story-page.md` (children). Terms: [`../dictionary.md`](../dictionary.md).*

Agent-filled: the script renders the frontmatter and the skeleton; the agent
fills the `[bracketed]` parts.

## Frontmatter

Same properties as [`project-page.md`](./project-page.md), which owns them, with:

| Property | Value |
| --- | --- |
| `Kind` | `10-Epic` |
| `Parent` | the project |
| `Project` | the project |

## Body skeleton (fenced)

```markdown
# {Page Name}

## Goal

[What this epic contributes to the project's outcome.]

## Scope

- In scope: [deliverable]
- Out of scope: [explicit non-goal]

## People

- Owner: [accountable person or team]
- Team: [contributors and their role]

## Stories

![[{base-name} embed.base#Embedded Stories]]

## Updates

- [YYYY-MM-DD]: [progress, decision or change of scope]

## Links

- Requirements: [product requirements doc]
- Design: [technical design doc]
```

## Style & format

- Size an epic for roughly one month. Longer: split it.
- Contributes to exactly one project.

## One-minute self-review

- [ ] The goal says how the epic serves its project
- [ ] The epic fits in about a month
- [ ] `Parent` is a project, and the embed line is intact
