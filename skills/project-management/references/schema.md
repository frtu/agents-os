# Schema — project management properties

The default note schema the scripts render. Grounded in the ingested Bases
workflow; change here (and in the templates) to adapt, keeping the base's
columns in sync.

## Work-item kinds

`project`, `epic`, `story`, `task`, `idea`, `bug` — each kind is a note
template; the dashboard base filters `kind = project` in the projects view
and other kinds get their own views.

## Properties

| Property | Type | Values / purpose | Used by |
| --- | --- | --- | --- |
| `kind` | list | work-item kind (above); presence = dashboard membership | base filters, New-button dropdowns |
| `status` | list | backlog, unstarted, in progress, completed (+ domain stages, e.g. drafting) | views, archive filter |
| `priority` | list | high, medium, low | views, sort |
| `due-date` | date | ISO date; feeds days-remaining formula columns | formulas |
| `parent` | link | enclosing epic/story | per-project roll-ups |
| `project` | link | owning project (self-reference on the project note) | embedded per-project views |
| `tags`, `description`, `cover`, `topics` | text/list | metadata; `cover` feeds card views | display |

## List types give dropdowns

`kind`, `status`, `priority` must be list-typed in frontmatter (seeded values
become New-button suggestions). A property added from inside a base is a
formula only — define types in the note template first.

## Known limitations to respect

- Embedded views revert to the default view on reopen unless the
  `base#view` anchor form is used.
- The New button cannot yet auto-pair a template by kind — pair manually or
  via a templater plugin.
