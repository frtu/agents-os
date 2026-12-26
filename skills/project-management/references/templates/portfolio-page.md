# Template: Portfolio Page

*Use for: the tracker section of a workspace's `README.md`. The workspace is the Portfolio, so its README is the Portfolio page. Views come from `embed-base.md`.*

Script-filled: the script adds this section to an existing page and refreshes
only what sits between the two markers. The rest of the page is never touched.

## Section (fenced)

```markdown
## Portfolio tracker

<!-- project-management:tracker:start -->
### Needs attention

![[{base-name} embed.base#Portfolio Attention]]

### Projects

![[{base-name} embed.base#Portfolio Projects]]

### Epics

![[{base-name} embed.base#Portfolio Epics]]

### Stories & Bugs

![[{base-name} embed.base#Portfolio Stories]]

<!-- project-management:tracker:end -->
```

## Placement

Before `## Product area`, else before `## Projects` or `## Dependencies`, else at
the end. The heading is not `## Projects`, because `/second-brain` owns that
section of a workspace README and rewrites it.
