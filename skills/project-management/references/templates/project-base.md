# Template: Project Base (the one-big-base dashboard)

*Use for: the single `.base` file that gathers all projects from across the
vault into one dashboard. Pairs with `project-page.md` (the rows it lists).*

Script-rendered (raw text with `{{PLACEHOLDER}}` slots). Placeholders:
`{{BASE_NAME}}`, `{{NOTES_DIR}}`, `{{FILTER_EXTRA}}`.

```yaml
filters:
  and:
    - Kind.contains("__project__")
    - '{{FILTER_EXTRA}}'
formula_enabled: true
properties:
  note:
    displayName: Project
  Status:
    displayName: Status
  Priority:
    displayName: Priority
  Due-date:
    displayName: Due
  Description:
    displayName: Description
views:
  - type: table
    name: All Projects
    order:
      - note.name
      - Status
      - Priority
      - Due-date
      - Description
    sort:
      - property: note.name
        direction: ASC
    limit: 100
    filters: {}
  - type: cards
    name: Project Board
    order:
      - note.name
      - Status
      - Priority
      - Due-date
    filters: {}
  - type: table
    name: {{BASE_NAME}} Embed
    order:
      - note.name
      - Status
      - Due-date
    filters:
      and:
        - Project.contains("__this-file__")
```

## Rules encoded here (do not restate in outputs)

- **No folder filter.** The base scopes the whole vault; membership is
  `Kind` presence, so scattered notes still gather in one view.
- **Filter extra** defaults to `Status.is-empty == false OR
  Status != "completed"` so the archive (a duplicate base filtered
  `Status = "completed"`) holds finished work.
- **`{{BASE_NAME}} Embed` view** is the per-project slice: embedded in each
  project note, it filters `Project contains this file`.
