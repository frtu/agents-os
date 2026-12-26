# Schema — project management properties

The default note schema the scripts render. Grounded in the ingested Bases
workflow; change here (and in the templates) to adapt, keeping the base's
columns in sync.

## Work-item kinds

`project`, `epic`, `story`, `task`, `idea`, `bug` — each kind is a note
template; the dashboard base filters `Kind = project` in the projects view
and other kinds get their own views.

## Properties

| Property | Type | Values / purpose | Used by |
| --- | --- | --- | --- |
| `Kind` | list | work-item kind (above); presence = dashboard membership | base filters, New-button dropdowns |
| `Status` | list | backlog, unstarted, in progress, completed (+ domain stages, e.g. drafting) | views, archive filter |
| `Priority` | list | high, medium, low | views, sort |
| `Due-date` | date | ISO date; feeds days-remaining formula columns | formulas |
| `Parent` | link | enclosing epic/story | per-project roll-ups |
| `Project` | link | owning project (self-reference on the project note) | embedded per-project views |
| `Tags`, `Description`, `cover`, `topics` | text/list | metadata; `cover` feeds card views | display |

## List types give dropdowns

`Kind`, `Status`, `Priority` must be list-typed in frontmatter (seeded values
become New-button suggestions). A property added from inside a base is a
formula only — define types in the note template first.

## Known limitations to respect

- Embedded views revert to the default view on reopen unless the
  `base#view` anchor form is used.
- The New button cannot yet auto-pair a template by kind — pair manually or
  via a templater plugin.
