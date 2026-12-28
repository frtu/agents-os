# Template: Project Base (the one-big-base dashboard)

*Use for: the single `.base` file that gathers all work items from across the
vault into one dashboard. Pairs with `embed-base.md` (the views embedded in
pages) and the page templates (the rows it lists).*

Script-rendered. `Kind` and `Status` filters hold codes, replaced by the labels of
`config/labels.json`. The file name comes from `--base-name`.

```yaml
filters:
  and:
    - "!Kind.isEmpty()"
properties:
  note.Due-date:
    displayName: Due
views:
  - type: table
    name: All Projects
    filters:
      and:
        - Deleted != true
        - Kind.contains("project")
        - '!Status.contains("approved")'
    groupBy:
      property: Product
      direction: ASC
    order:
      - file.name
      - Status
      - Priority
      - Due-date
      - Owner
      - Description
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Epics
    filters:
      and:
        - Deleted != true
        - Kind.contains("epic")
        - '!Status.contains("approved")'
    groupBy:
      property: Parent
      direction: ASC
    order:
      - file.name
      - Status
      - Priority
      - Due-date
      - Owner
      - Description
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Stories & Bugs
    filters:
      and:
        - Deleted != true
        - or:
            - Kind.contains("story")
            - Kind.contains("bug")
        - '!Status.contains("approved")'
    groupBy:
      property: Project
      direction: ASC
    order:
      - file.name
      - Status
      - Priority
      - Due-date
      - Sprint
      - Kind
      - Parent
      - Owner
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Tasks
    filters:
      and:
        - Deleted != true
        - Kind.contains("task")
        - '!Status.contains("approved")'
    groupBy:
      property: Project
      direction: ASC
    order:
      - file.name
      - Status
      - Priority
      - Due-date
      - Parent
      - Owner
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Ideas
    filters:
      and:
        - Deleted != true
        - Kind.contains("idea")
        - '!Status.contains("approved")'
    order:
      - file.name
      - Product
      - Description
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Attention
    filters:
      and:
        - Deleted != true
        - '!Status.contains("approved")'
        - or:
            - Status.contains("blocked")
            - and:
                - '!note["Due-date"].isEmpty()'
                - note["Due-date"] < today()
    order:
      - file.name
      - Status
      - Priority
      - Due-date
      - Kind
      - Project
      - Owner
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: cards
    name: Project Board
    filters:
      and:
        - Deleted != true
        - Kind.contains("project")
        - '!Status.contains("approved")'
    groupBy:
      property: Status
      direction: ASC
    order:
      - file.name
      - Status
      - Priority
      - Due-date
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Archive
    filters:
      and:
        - Deleted != true
        - Status.contains("approved")
    order:
      - file.name
      - Kind
      - Parent
      - Description
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Deleted
    filters:
      and:
        - Deleted == true
    order:
      - file.name
      - Kind
      - Status
      - Parent
      - Last Updated
    sort:
      - property: Last Updated
        direction: DESC
      - property: file.name
        direction: ASC
```

## Rules encoded here (do not restate in outputs)

- **No folder filter.** The base scopes the whole vault; membership is
  `Kind` presence, so scattered notes still gather in one view.
- **Completed work** leaves the active views and shows in `Archive`.
- **Soft-deleted items** (`Deleted: true`) leave every view and show only in
  `Deleted`. A page without the property is not deleted: test `!= true`, never
  `== false`.
- **Nothing here depends on `this.file`.** Page-dependent views belong to
  `embed-base.md`, whose filter table also explains the filters used here.
