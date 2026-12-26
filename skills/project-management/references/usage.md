# Usage — project-management

`--help` on the entry point is the complete reference; this page adds the
output contract, statuses and the agent view.

## Quick start

```bash
scripts/project-management.sh "Plan a Garden"                 # page + dashboard base
scripts/project-management.sh "Plan a Garden" "Paint a Fence"
scripts/project-management.sh "Plan a Garden" --dry-run       # paths + statuses only
scripts/project-management.sh --test                          # unit tests (offline)
python3 evals/run_evals.py                                    # evals (offline)
```

Requires `python3` (stdlib only). No venv, no third-party packages.

## Options

| Option | Default | Effect |
| --- | --- | --- |
| `names...` | required | One project page per name |
| `--vault DIR` | `.` | Vault root (the folder holding `.obsidian/`) |
| `--notes-dir DIR` | `vault/wiki/projects` if it exists, else `projects` | Where pages and the base file are written (vault-relative) |
| `--base-name NAME` | `project management` | Dashboard file name (`{name}.base`) |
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
    "properties": ["Description", "Due-date", "Kind", "Parent", "Priority", "Project", "Status", "Tags"]},
   {"name": "vault-scan", "status": "ok", "kind_notes": 2, "detail": "Paint a Fence.md, Plan a Garden.md"}]}
```

Status vocabulary: `written`, `skipped-exists`, `base-written`, `base-exists`,
`dry-run`, `base-dry-run`, `ok` (vault-scan), `error` (with `detail`).
Exit codes: `0` all fine, `1` some item failed, `2` bad arguments.

## Machine contract (do not rename)

Frontmatter properties: `Kind`, `Status`, `Priority`, `Tags`, `Description`,
`Due-date`, `Parent`, `Project` — the base's filters, formulas and dropdowns
read these. Changing the schema is a compute change: edit `pm_lib.SCHEMA`
and the templates together, run tests.

Base filter rules the validator enforces: a `Kind` filter (property presence,
not folders), no folder scoping, and a per-project `Project.contains` embed view.
