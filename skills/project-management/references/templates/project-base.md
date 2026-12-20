# Template: Project Base (the one-big-base dashboard)

*Use for: the single `.base` file that gathers all projects from across the
vault into one dashboard. Pairs with `project-page.md` (the rows it lists).*

Script-rendered (raw text with `{{PLACEHOLDER}}` slots). Placeholders:
`{{BASE_NAME}}`, `{{NOTES_DIR}}`, `{{FILTER_EXTRA}}`.

```yaml
filters:
  and:
    - kind.contains("__project__")
    - '{{FILTER_EXTRA}}'
formula_enabled: true
properties:
  note:
    displayName: Project
  status:
    displayName: Status
  priority:
    displayName: Priority
  due-date:
    displayName: Due
  description:
    displayName: Description
views:
  - type: table
    name: All Projects
    order:
      - note.name
      - status
      - priority
      - due-date
      - description
    sort:
      - property: note.name
        direction: ASC
    limit: 100
    filters: {}
  - type: cards
    name: Project Board
    order:
      - note.name
      - status
      - priority
      - due-date
    filters: {}
  - type: table
    name: {{BASE_NAME}} Embed
    order:
      - note.name
      - status
      - due-date
    filters:
      and:
        - project.contains("__this-file__")
```

## Rules encoded here (do not restate in outputs)

- **No folder filter.** The base scopes the whole vault; membership is
  `kind` presence, so scattered notes still gather in one view.
- **Filter extra** defaults to `status.is-empty == false OR
  status != "completed"` so the archive (a duplicate base filtered
  `status = "completed"`) holds finished work.
- **`{{BASE_NAME}} Embed` view** is the per-project slice: embedded in each
  project note, it filters `project contains this file`.
