# Usage — project-management

`--help` on the entry point is the complete reference; this page adds the
output contract, statuses and the agent view.

## Quick start

```bash
scripts/project-management.sh "Plan a Garden"                 # page + dashboard base
scripts/project-management.sh "Plan a Garden" "Paint a Fence"
scripts/project-management.sh "Plan a Garden" --dry-run       # paths + statuses only
scripts/project-management.sh "Raised Beds" --kind epic --parent "Plan a Garden"
scripts/project-management.sh "Build the First Bed" --kind story --parent "Raised Beds"
scripts/project-management.sh "Buy Planks" --kind task --parent "Build the First Bed"
scripts/project-management.sh --portfolio README.md --product "wiki/Seeds.md"   # trackers only
scripts/project-management.sh --test                          # unit tests (offline)
python3 evals/run_evals.py                                    # evals (offline)
```

Requires `python3` (stdlib only). No venv, no third-party packages.

## Options

| Option | Default | Effect |
| --- | --- | --- |
| `names...` | none | One page per name. Required unless `--portfolio` or `--product` is given |
| `--portfolio README` | none | Add or refresh the portfolio tracker in a workspace README (vault-relative, repeatable) |
| `--product PAGE` | none | Add or refresh the product tracker in a product page (vault-relative, repeatable) |
| `--kind KIND` | `project` | `project` (or `initiative`), `epic`, `story`, `bug`, `task` |
| `--parent NAME` | none | Parent note, looked up by name in the whole vault. Required for every kind except `project`; `Project` is filled from it |
| `--vault DIR` | `.` | Vault root (the folder holding `.obsidian/`) |
| `--notes-dir DIR` | `vault/wiki/projects` if it exists, else `projects` | Where pages and the base file are written (vault-relative) |
| `--base-name NAME` | `project management` | Dashboard file name (`{name}.base`); the embed base is `{name} embed.base` |
| `-n/--dry-run` | off | Report statuses and paths, write nothing |
| `-f/--force` | off | Rewrite existing pages/base |
| `--json` | off | JSON report on stdout |
| `-q/--quiet` | off | Statuses only |

## Output contract (`--json`)

```json
{"summary": {},
 "results": [
   {"name": "project management", "status": "base-written", "path": "wiki/projects/project management.base"},
   {"name": "Plan a Garden", "status": "written", "path": "wiki/projects/Plan a Garden.md",
    "properties": ["Category", "Collaborators", "Created", "Description", "Doc link", "Domain", "Due-date", "Effort", "Kind", "Last Updated", "Owner", "Parent", "Priority", "Product", "Project", "Ref link", "Source links", "Status", "Tags"]},
   {"name": "vault-scan", "status": "ok", "kind_notes": 2, "detail": "Paint a Fence.md, Plan a Garden.md"}]}
```

Status vocabulary: `written`, `skipped-exists`, `base-written`, `base-exists`,
`tracker-written`, `tracker-updated`, `tracker-ok`, `tracker-skipped`, `tracker-dry-run`,
`dry-run`, `base-dry-run`, `ok` (vault-scan), `error` (with `detail`).
A missing parent, or one of the wrong kind, gives `error` and writes nothing.
Exit codes: `0` all fine, `1` some item failed, `2` bad arguments.

## Machine contract (do not rename)

Frontmatter properties: `Category`, `Kind`, `Tags`, `Product`, `Domain`,
`Parent`, `Priority`, `Effort`, `Status`, `Due-date`, `Owner`,
`Collaborators`, `Ref link`, `Doc link`, `Source links`, `Description`,
`Created`, `Last Updated`, `Project`. The base's filters, formulas and dropdowns
read these. Changing the schema is a compute change: edit `pm_lib.SCHEMA`
and the templates together, run tests.

Filter rules the validators enforce. Dashboard: a `Kind` filter (property
presence), no folder scoping, nothing depending on `this.file`. Embed base: a
`Kind` filter, and every view depending on `this.file`.

Pages written before the embed base existed point at `{name}.base#Project Embed`.
That view is no longer in the template: keep it in an existing dashboard, or
re-point those pages.
