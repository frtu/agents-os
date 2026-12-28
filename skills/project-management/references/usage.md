# Usage — project-management

`--help` on the entry point is the complete reference; this page adds the
output contract, statuses and the agent view.

## Quick start

```bash
scripts/project-management.sh "Plan a Garden"                 # initiative-* page + dashboard base
scripts/project-management.sh "Plan a Garden" "Paint a Fence"
scripts/project-management.sh "Plan a Garden" --dry-run       # paths + statuses only
scripts/project-management.sh "Plan a Garden" --product-line "Seeds"   # product-*/ placement
scripts/project-management.sh "Raised Beds" --kind epic --parent "Plan a Garden"
scripts/project-management.sh "Build the First Bed" --kind story --parent "Raised Beds"
scripts/project-management.sh "Buy Planks" --kind task --parent "Build the First Bed"
scripts/project-management.sh "Paint It" --kind task --parent "Build the First Bed" --owner "Alice"
scripts/project-management.sh --portfolio workspace-garden.md --product "wiki/Seeds.md"   # trackers only
scripts/project-management.sh "Raised Beds" --set "Status=3-In progress" --set Owner=Sam
scripts/project-management.sh "Raised Beds" --delete          # soft delete: Deleted: true
scripts/project-management.sh "Dig" --kind story --parent "Raised Beds" --with Status=idea --with Priority=P1
scripts/project-management.sh --convert --dry-run             # old labels and flat folder → current ones
scripts/project-management.sh --test                          # unit tests (offline)
python3 evals/run_evals.py                                    # evals (offline)
```

Requires `python3` (stdlib only). No venv, no third-party packages.

## Options

| Option | Default | Effect |
| --- | --- | --- |
| `names...` | none | One page per name. Required unless `--portfolio`, `--product` or `--convert` is given |
| `--portfolio PAGE` | none | Add or refresh the portfolio tracker in a workspace page, `workspace-{slug}.md` (vault-relative, repeatable). Another name or `Category` is reported in `detail` |
| `--product PAGE` | none | Add or refresh the product tracker in a product page (vault-relative, repeatable) |
| `--set KEY=VALUE` | none | Change a property of the named **existing** pages (repeatable; an empty value clears it): `Priority`, `Effort`, `Status`, `Due-date`, `Owner`, `Ref link`, `Doc link`, `Description`, `Sprint`, `Product` (one `--set` per product; replaces the list), `Title` (the heading; the file name stays). `Status` and `Priority` take a label, code or alias of `config/labels.json`. Also sets `Last Updated` |
| `--with KEY=VALUE` | none | Same keys, on the **new** pages of the run, except `Owner`, `Product` and `Title`, which have their own options |
| `--title TEXT` | the name | Heading of the new page when it differs from its name, e.g. two items with the same title. One page only |
| `--convert` | off | Bring the existing pages of the notes folder to the current labels, move the ones lying directly in it to their epic's or initiative's folder, and update the filters of its bases. File names do not change, so links by name hold; links by path do not. A project without a `Parent` gets its workspace page. Values it does not know are kept and reported |
| `--delete` | off | Soft-delete the named existing pages: `Deleted: true`, the file stays. Undo by removing the property |
| `--kind KIND` | `project` | `project` (or `initiative`), `epic`, `story`, `bug`, `task`. With `--set` / `--delete`: optional, only match pages of that kind |
| `--parent NAME` | none | Parent note; required for every kind except `project`, whose parent is a workspace page: by default the one found above the notes folder. For the other kinds, `Project` is filled from it. The prefixed stem (`epic-raised-beds`) or the plain name (`Raised Beds`) |
| `--product-line LINE` | the parent's | Product line of the new pages, written to `Product` and `Tags` (repeatable). A project also goes to `product-{line}/` instead of `initiative-*/` |
| `--owner NAME` | none | Accountable person or team, written to `Owner` of every new page in the run. On existing pages use `--set Owner=NAME` |
| `--vault DIR` | `.` | Vault root (the folder holding `.obsidian/`) |
| `--notes-dir DIR` | `vault/wiki/projects` if it exists, else `projects` | Where pages and the base file are written (vault-relative) |
| `--base-name NAME` | `project management` | Dashboard file name (`{name}.base`); the embed base is `{name} embed.base` |
| `-n/--dry-run` | off | Report statuses and paths, write nothing |
| `-f/--force` | off | Rewrite existing pages/base |
| `--json` | off | JSON report on stdout |
| `-q/--quiet` | off | Statuses only |

## Workspace links

The `Parent` of a project is its workspace page: `"[[workspace-garden|Workspace Garden]]"`.
The `Embedded Projects` view of that page lists the projects linking to it.

- Page searched: `workspace-*.md` with `Category: workspace`, going up from the notes folder to the
  repository root, or to the folder holding the vault. The nearest one wins; two in one folder: none.
- `--parent garden` or `--parent workspace-garden` names a page elsewhere in the vault; not found is an `error`.
- Existing projects: `--convert` fills an empty `Parent`, and never changes one that is set.
  Run it before refreshing a tracker from before 0.12.0: that one listed projects by folder
  (`Portfolio Projects`, still in older embed bases), the current one by `Parent`.

## Owner links

With `--owner` and `--set Owner=`, a name that has a member page becomes a link to it:
`Alice Martin` → `"[[alice-martin|Alice Martin]]"`. The page comes from the wiki, the label is
the name you gave.

- Pages searched: the nearest `people/members/` going up from the note's folder
  (`wiki/projects/` → `wiki/people/members/`), within the same repository or vault.
- Best match first, ignoring case and accents: page name, an entry of its `Aliases`, then a
  scoped page `{name}-ref-{topic}`.
- No match, or several at the same level: the plain name. A link you pass is kept as is.
- Existing pages keep their plain name until `Owner` is set again.

## Product links

`Product` holds one entry per product line. A name becomes `[[page|Name]]` when the repository
or vault around the notes has exactly one page named `Name` or `Product - Name` that is not a
work item; otherwise it stays plain text. The product tracker (`--product`) lists the notes that
link to its page, so create the product page first. `Tags` are set on create only.

## Output contract (`--json`)

```json
{"summary": {},
 "results": [
   {"name": "project management", "status": "base-written", "path": "wiki/projects/project management.base"},
   {"name": "initiative-plan-a-garden", "status": "written", "path": "wiki/projects/initiative-plan-a-garden/initiative-plan-a-garden.md",
    "properties": ["Category", "Collaborators", "Created", "Description", "Doc link", "Domain", "Due-date", "Effort", "Kind", "Last Updated", "Owner", "Parent", "Priority", "Product", "Project", "Ref link", "Source links", "Status", "Tags"]},
   {"name": "vault-scan", "status": "ok", "kind_notes": 2, "detail": "initiative-paint-a-fence.md, initiative-plan-a-garden.md"}]}
```

Status vocabulary: `written`, `skipped-exists`, `base-written`, `base-exists`,
`tracker-written`, `tracker-updated`, `tracker-ok`, `tracker-skipped`, `tracker-dry-run`,
`modified`, `deleted`, `unchanged`, `converted`, `dry-run`, `base-dry-run`, `ok` (vault-scan), `error` (with `detail`).
A missing parent, or one of the wrong kind, gives `error` and writes nothing.
`--set` and `--delete` look for the page by name in the whole vault, report one
line per page and touch nothing else (no base file, no scan). None or several
pages with that name gives `error`. An invalid key or value is a bad argument.
Exit codes: `0` all fine, `1` some item failed, `2` bad arguments.

## Machine contract (do not rename)

Frontmatter properties: `Category`, `Kind`, `Tags`, `Product`, `Domain`,
`Parent`, `Priority`, `Effort`, `Status`, `Due-date`, `Sprint` (stories and bugs), `Owner`,
`Collaborators`, `Ref link`, `Doc link`, `Source links`, `Description`,
`Created`, `Last Updated`, `Project`, and `Deleted` (only on deleted pages). The base's filters, formulas and dropdowns
read these. Changing the schema is a compute change: edit `pm_lib.SCHEMA` (or
`pm_lib.KIND_PROPERTIES` for a property of some kinds only)
and the templates together, run tests.

Filter rules the validators enforce. Dashboard: a `Kind` filter (property
presence), no folder scoping, nothing depending on `this.file`. Embed base: a
`Kind` filter, and every view depending on `this.file`.

Every view also handles `Deleted`. A base file written before that flag existed is
not refreshed: add `- Deleted != true` under its top-level `filters: and:`, or
rewrite it with `--force` (this drops manual changes to the base, and rewrites
any page named in the same run).

Pages written before the embed base existed point at `{name}.base#Project Embed`.
That view is no longer in the template: keep it in an existing dashboard, or
re-point those pages.

## Names and placement

Notes are named `{prefix}-{slug}.md` and placed per the placement convention
(`references/dictionary.md`): initiatives and epics get their own subfolder,
leaves sit in the folder of their epic, else of their initiative. The `name` in the report is the stem
(`initiative-plan-a-garden`); `--set`/`--delete` and `--parent` accept the
plain name too and resolve it to the page wherever it sits. Pages from before
the convention keep working; only `--convert` moves them.

`Raised Beds (2nd try)` gives `epic-raised-beds-2nd-try.md`: special characters are dropped
from the name, never from the title. Links to a page show its title; `--set Title=…` updates
them, and `--convert` adds the label to older links.
