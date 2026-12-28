# Template: Story / Bug Page

*Use for: one business deliverable (Story), or one defect to correct (Bug, a Story with reproduction details). Pairs with `epic-page.md` or `project-page.md` (parent) and `task-page.md` (children). Terms: [`../dictionary.md`](../dictionary.md).*

Agent-filled: the script renders the frontmatter and the skeleton; the agent
fills the `[bracketed]` parts.

## Frontmatter

Same properties as [`project-page.md`](./project-page.md), which owns them, with:

| Property | Story | Bug |
| --- | --- | --- |
| `Kind` | `11-Story` | `13-Bug` |
| `Parent` | the epic, or the project when there is no epic | same |
| `Project` | the project | same |
| `Sprint` | the sprint it is planned in, by name (after `Due-date`); empty when none | same |

The block between the `bug-only` markers is rendered for a bug and removed for
a story.

## Body skeleton (fenced)

```markdown
# {Page Name}

## Deliverable

[The business deliverable, named as a result someone can receive.]

<!-- bug-only:start -->
## Defect

- Steps to reproduce: [numbered or one line]
- Expected: [what should happen]
- Actual: [what happens]
- Impact: [who is affected and how badly]

<!-- bug-only:end -->
## Acceptance criteria

- [ ] [Condition that proves it is complete]

## Tasks

![[{base-name} embed.base#Embedded Tasks]]

## Dependencies

- {other story or task}: [what is needed from it]

## Links

- [Requirement, design or evidence]
```

## Style & format

- Name a story after its deliverable, e.g. "Write the onboarding guide".
- Every acceptance criterion can be checked as true or false.
- Delete `Dependencies` when there are none.

## One-minute self-review

- [ ] The deliverable is a result, not an activity
- [ ] At least one acceptance criterion
- [ ] Bug: someone else could reproduce it from the page
- [ ] `Parent` is an epic or a project, never another story
