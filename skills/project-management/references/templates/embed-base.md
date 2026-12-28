# Template: Embed Base (trackers that follow the page they sit in)

*Use for: the single `.base` file whose views are embedded in other pages. Every
view filters on `this.file`, the page holding the embed, so one file serves all
of them. Pairs with `project-base.md` (the standalone dashboard).*

Script-rendered as is, no placeholders. The file is named `{base-name} embed.base`.
Opened on its own it is empty: that is expected.

```yaml
filters:
  and:
    - "!Kind.isEmpty()"
    - file.path != this.file.path
    - Deleted != true
properties:
  note.Due-date:
    displayName: Due
views:
  - type: table
    name: Embedded Projects
    filters:
      and:
        - or:
            - Parent == this.file
            - Project == this.file
            - Product.contains(this.file)
        - Kind.contains("project")
        - '!Status.contains("approved")'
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
    name: Embedded Epics
    filters:
      and:
        - or:
            - Parent == this.file
            - Project == this.file
            - Product.contains(this.file)
        - Kind.contains("epic")
        - '!Status.contains("approved")'
    order:
      - file.name
      - Status
      - Priority
      - Due-date
      - Project
      - Owner
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Embedded Stories
    filters:
      and:
        - or:
            - Parent == this.file
            - Project == this.file
            - Product.contains(this.file)
        - or:
            - Kind.contains("story")
            - Kind.contains("bug")
        - '!Status.contains("approved")'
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
    name: Embedded Tasks
    filters:
      and:
        - or:
            - Parent == this.file
            - Project == this.file
            - Product.contains(this.file)
        - Kind.contains("task")
        - '!Status.contains("approved")'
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
    name: Portfolio Projects
    filters:
      and:
        - file.inFolder(this.file.folder)
        - Kind.contains("project")
        - '!Status.contains("approved")'
    order:
      - file.name
      - Status
      - Priority
      - Due-date
      - Product
      - Owner
      - Description
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Portfolio Epics
    filters:
      and:
        - file.inFolder(this.file.folder)
        - Kind.contains("epic")
        - '!Status.contains("approved")'
    groupBy:
      property: Project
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
    name: Portfolio Stories
    filters:
      and:
        - file.inFolder(this.file.folder)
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
      - Kind
      - Parent
      - Owner
    sort:
      - property: Due-date
        direction: ASC
      - property: file.name
        direction: ASC
  - type: table
    name: Portfolio Attention
    filters:
      and:
        - file.inFolder(this.file.folder)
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
```

## Which view goes where

| Page | Views to embed |
| --- | --- |
| Portfolio (workspace `README.md`) | `Portfolio Attention`, `Portfolio Projects`, `Portfolio Epics`, `Portfolio Stories` |
| Product page | `Embedded Projects`, `Embedded Epics` |
| Project / Initiative | `Embedded Epics`, `Embedded Stories` |
| Epic | `Embedded Stories` |
| Story / Bug | `Embedded Tasks` |

Syntax: `![[{base-name} embed.base#{view name}]]`. Pages link to views by name:
rename a view here and in the page templates together.

## Filters

| Filter | Keeps |
| --- | --- |
| `Parent == this.file` | Direct children of the page |
| `Project == this.file` | Everything in the project, at any level |
| `Product.contains(this.file)` | Items whose `Product` lists the page. Set `Product` on epics too, or they do not show on a product page |
| `file.inFolder(this.file.folder)` | Everything in the page's folder and below: the portfolio |
| `Kind.contains("epic")` | One kind; several go under `or` |
| `!Status.contains("approved")` | Active work |
| `Deleted != true` | Everything except soft-deleted items; a page without the property is kept. On the whole file here, on each view of the dashboard |
| Blocked, or `note["Due-date"] < today()` | What needs attention |

`file.inFolder` is only for the portfolio, which *is* a folder. Everywhere else,
filter on properties so notes can live anywhere. A property with a hyphen or a
space needs the `note["..."]` form in a filter.
