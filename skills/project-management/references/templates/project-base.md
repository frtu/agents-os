# Template: Project Base (the one-big-base dashboard)

*Use for: the single `.base` file that gathers all work items from across the
vault into one dashboard. Pairs with the page templates (the rows it lists).*

Script-rendered as is, no placeholders. The file name comes from `--base-name`.

```yaml
filters:
  and:
    - "!Kind.isEmpty()"
    - or:
        - Kind.contains("project")
        - Kind.contains("epic")
        - Kind.contains("story")
        - Kind.contains("bug")
        - Kind.contains("task")
        - Kind.contains("idea")
properties:
  note.Due-date:
    displayName: Due
views:
  - type: table
    name: All Projects
    filters:
      and:
        - Kind.contains("project")
        - '!Status.contains("completed")'
    order:
      - file.name
      - Status
      - Priority
      - Due-date
      - Product
      - Owner
      - Description
    sort:
      - property: file.name
        direction: ASC
  - type: table
    name: Epics
    filters:
      and:
        - Kind.contains("epic")
        - '!Status.contains("completed")'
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
      - property: file.name
        direction: ASC
  - type: table
    name: Stories & Bugs
    filters:
      and:
        - or:
            - Kind.contains("story")
            - Kind.contains("bug")
        - '!Status.contains("completed")'
    groupBy:
      property: Project
      direction: ASC
    order:
      - file.name
      - Status
      - Priority
      - Due-date
      - Kind
      - Parent
      - Owner
    sort:
      - property: file.name
        direction: ASC
  - type: table
    name: Tasks
    filters:
      and:
        - Kind.contains("task")
        - '!Status.contains("completed")'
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
      - property: file.name
        direction: ASC
  - type: cards
    name: Project Board
    filters:
      and:
        - Kind.contains("project")
        - '!Status.contains("completed")'
    groupBy:
      property: Status
      direction: ASC
    order:
      - file.name
      - Status
      - Priority
      - Due-date
  - type: table
    name: Archive
    filters:
      and:
        - Status.contains("completed")
    order:
      - file.name
      - Kind
      - Parent
      - Description
  - type: table
    name: Project Embed
    filters:
      and:
        - file.path != this.file.path
        - or:
            - Parent == this.file
            - Project == this.file
    order:
      - file.name
      - Kind
      - Status
      - Priority
      - Due-date
```

## Rules encoded here (do not restate in outputs)

- **No folder filter.** The base scopes the whole vault; membership is
  `Kind` presence, so scattered notes still gather in one view.
- **Completed work** leaves the active views and shows in `Archive`.
- **`Project Embed`** is the slice embedded in project, epic, story and bug
  pages: every item whose `Parent` or `Project` is the current note. Pages link
  to it by name, so rename it here and in `pm_lib.EMBED_VIEW` together.
