# Template: Product Page

*Use for: the tracker section of a product (product line) page. Lists items whose `Product` links to that page. Views come from `embed-base.md`.*

Script-filled: the script adds this section to an existing page and refreshes
only what sits between the two markers. The rest of the page is never touched.

## Section (fenced)

```markdown
## Product tracker

<!-- project-management:tracker:start -->
### Projects

![[{base-name} embed.base#Embedded Projects]]

### Epics

![[{base-name} embed.base#Embedded Epics]]

<!-- project-management:tracker:end -->
```

## Placement

Before the first `##` heading of the page, else at the end.
