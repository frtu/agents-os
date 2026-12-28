# Template: Portfolio Page

*Use for: the page of a workspace. The workspace is the Portfolio, so its page is the Portfolio
page, and the `Parent` of every project in it (`project-page.md`). Views come from `embed-base.md`.*

The script fills the tracker section only: it adds the section to an existing page and refreshes
what sits between the two markers. Name, header and the other sections are agent-filled.

## Rules

| Part | Rule | Example (workspace folder `garden-care`) |
| --- | --- | --- |
| File | `workspace-{slug}.md` at the root of the workspace folder; `{slug}` is the folder name in kebab-case | `garden-care/workspace-garden-care.md` |
| Title | `# Workspace {Name}`: the same words, capitalised, with spaces | `# Workspace Garden Care` |
| Header | The frontmatter below, always complete. No `Kind`: a workspace is not a work item | `Category: workspace` |

The prefix keeps the name unique in the vault: a wiki page about the same subject is often
called `{slug}` already, and links go by name. One such page per workspace: the script
finds it by its name and `Category`, and links new projects to it.

## Frontmatter

```yaml
---
Category: workspace      # how the script and the workspace list find the page
Group: group-name        # one virtual group of workspaces, e.g. people, infra, domain
Description: Short description - what the workspace covers   # one line, no colon followed by a space
---
```

## Section (fenced)

```markdown
## Portfolio tracker

<!-- project-management:tracker:start -->
### Needs attention

![[{base-name} embed.base#Portfolio Attention]]

### Projects

![[{base-name} embed.base#Embedded Projects]]

### Epics

![[{base-name} embed.base#Portfolio Epics]]

### Stories & Bugs

![[{base-name} embed.base#Portfolio Stories]]

<!-- project-management:tracker:end -->
```

`Embedded Projects` lists the projects whose `Parent` links to this page. Epics and stories
have their epic or project as parent, so their views go by folder instead.

## Page outline

1. Title, then a quote block: what the knowledge base covers, and the system it serves
2. `## Scope`: what the workspace owns
3. `## Layout`: its folders
4. `## Product area`: the product folders, with what each covers
5. `## Portfolio tracker`: the section above
6. `## Dependencies`: workspaces it reads

## Placement

After `## Product area`: before `## Projects`, else before `## Dependencies`, else at
the end. The heading is not `## Projects`, because `/second-brain` owns that
section of a workspace page and rewrites it.
