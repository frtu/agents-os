# Template: Task Page

*Use for: one unit of planned work inside a Story or Bug. Pairs with `story-page.md` (parent). Terms: [`../dictionary.md`](../dictionary.md).*

Agent-filled: the script renders the frontmatter and the skeleton; the agent
fills the `[bracketed]` parts.

## Frontmatter

Same properties as [`project-page.md`](./project-page.md), which owns them, with:

| Property | Value |
| --- | --- |
| `Kind` | `12-Task` |
| `Parent` | the story or bug |
| `Project` | the project |

## Body skeleton (fenced)

```markdown
# {Page Name}

## What

[What should be accomplished. Never how: execution choices come later.]

## Acceptance criteria

- [ ] [Condition that proves it is complete; delete the section when obvious]

## Dependencies

- [[{prerequisite task}]]: [what is needed from it]

## Links

- [Ticket, document or evidence]
```

## Style & format

- One task, one result. Two results: two tasks.
- Delete `Dependencies` when there are none.

## One-minute self-review

- [ ] States what, not how
- [ ] `Parent` is a story or a bug
