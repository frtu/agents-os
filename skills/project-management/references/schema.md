# Schema — project management properties

The default note schema the scripts render. Grounded in the ingested Bases
workflow; change here (and in the templates) to adapt, keeping the base's
columns in sync.

## Work-item kinds

`0-Project`, `10-Epic`, `11-Story`, `13-Bug`, `12-Task`, `1-Idea` (`config/labels.json`). Meaning, parent and template
of each: [`dictionary.md`](./dictionary.md). All kinds share the properties
below; each has its own dashboard view, except `idea`.

## Properties

| Property | Type | Values / purpose | Used by |
| --- | --- | --- | --- |
| `Kind` | list | work-item kind (above); presence = dashboard membership | base filters, New-button dropdowns |
| `Status` | list | `0-Idea` … `9-Approved` ([`dictionary.md`](./dictionary.md#status)); another stage is added in `config/labels.json` | views, archive filter |
| `Priority` | list | `P0-Critical`, `P1-High`, `P2-Medium`, `P3-Low`, `P4-Lowest` | views, sort |
| `Due-date` | date | ISO date; feeds days-remaining formula columns | formulas |
| `Parent` | link | enclosing project, epic, story or bug, labelled with its title: `[[epic-raised-beds\|Raised Beds]]`; for a project, its workspace page: `[[workspace-garden\|Workspace Garden]]` | per-project roll-ups, projects of a workspace |
| `Project` | link | owning project, labelled with its title (self-reference on the project note) | embedded per-project views |
| `Category` | text | page type: `project` | trackers filtering on category |
| `Tags` | list | `project/active/{product-name}`, plus free tags | tag pane, search |
| `Product` | list of links or text | product line(s) the item belongs to; `[[page\|Name]]` when a product page exists | grouping, product tracker, workspace filter in tools |
| `Domain` | list | business or technical domain(s) | grouping |
| `Effort` | text | 1-Small, 2-Medium, 3-Large, 4-XL | views, sort |
| `Owner` | text or link | accountable person or team; `[[page\|Name]]` when a member page exists | display |
| `Collaborators` | list | contributors | display |
| `Ref link`, `Doc link` | URL | ticket or tracker; main requirements or design doc | display |
| `Source links` | list of links | notes the page is based on | provenance |
| `Created`, `Last Updated` | date | ISO dates, set to today by the script | display, sort |
| `Description`, `cover`, `topics` | text/list | metadata; `cover` feeds card views | display |

### Soft delete

| Property | Type | Values / purpose | Used by |
| --- | --- | --- | --- |
| `Deleted` | checkbox | `true` = soft-deleted; absent = not deleted. Set by `--delete`, never rendered on a new page | every base view |

The file, its children and the links to it stay as they are. To restore a page,
remove the property.

### Optional: initiative properties

For a project that resolves a friction or problem, add these by hand; the
script does not render them.

| Property | Type | Values / purpose |
| --- | --- | --- |
| `Severity` | text | high, medium, low |
| `Affected` | list | personas or teams hurt by the problem |
| `Friction status` | text | open, foreseen, mitigated, resolved |
| `Layer` | text | architecture layer concerned |

## List types give dropdowns

`Kind`, `Status`, `Priority` must be list-typed in frontmatter (seeded values
become New-button suggestions). A property added from inside a base is a
formula only — define types in the note template first.

## Known limitations to respect

- Embedded views revert to the default view on reopen unless the
  `base#view` anchor form is used.
- The New button cannot yet auto-pair a template by kind — pair manually or
  via a templater plugin.
