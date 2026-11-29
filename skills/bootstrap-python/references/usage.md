# bootstrap-python — usage

## Quick start (humans)

```bash
S=<skills-dir>/bootstrap-python/scripts
python3 $S/bootstrap_python.py ~/git/my-tool --description "Sync data nightly" --verify
python3 $S/bootstrap_python.py . --name my-tool --package auto --dry-run
python3 -m unittest discover -s $S -p 'test_*.py'      # tests
```

Standard library only, so no venv. `--verify` needs [uv](https://docs.astral.sh/uv/) on `PATH`.

## Options

| Option | Default | Meaning |
| --- | --- | --- |
| `target` | — | Project folder, created if missing |
| `--name` | target folder name | kebab-case project name (`my-tool`) |
| `--package` | `app` | Import package; `auto` = name with `_` (`my_tool`) |
| `--description` | `TODO: one-line description` | Goes into pyproject, README, AGENTS.md |
| `--docker-path` | empty | `DOCKER_PATH` in `.env.example`: compose folder `start.sh` starts/stops with the app |
| `--python` | `3.13` | `requires-python = ">=…"` and the plan template |
| `--date` | today | Date stamped into `specs/001-<name>/spec.md` |
| `--templates` | `references/templates/project` | Render another template tree |
| `-n/--dry-run`, `-f/--force`, `--verify`, `--json` | off | See `--help` |

## Templates (`references/templates/project/`)

The tree mirrors the output. Placeholders in file contents (full variable sheet, rules and
questions: [`variables.md`](variables.md)):

| Placeholder | Value |
| --- | --- |
| `{{PROJECT_NAME}}` | `--name` |
| `{{PACKAGE}}` | `--package` |
| `{{TITLE}}` | Title-cased name (`my-tool` → `My Tool`) |
| `{{DESCRIPTION}}` | `--description` |
| `{{PYTHON_VERSION}}` | `--python` |
| `{{DATE}}` | `--date` |
| `{{DOCKER_PATH}}` | `--docker-path` |

Path rules: a `dot-` prefix becomes `.` (`dot-gitignore` → `.gitignore`, so the template doesn't
act as a live `.gitignore` inside the skills repo), `__PACKAGE__` becomes the package and
`__PROJECT__` the project name. A template with the execute bit (`start.sh`) is written `0755`;
every other file `0644`. An unknown `{{NAME}}` stops the run before anything is written.
Other brackets (`[FEATURE NAME]`, `YYYY-MM-DD`) are left as-is for the user to fill.

## Agent contract

`--json` prints only:

```json
{"target": "/abs/path", "values": {"PROJECT_NAME": "…", "…": "…"},
 "summary": {"written": 19},
 "results": [{"path": "pyproject.toml", "status": "written"}],
 "verify": {"ok": true, "step": "test", "output": ["2 passed in 0.01s"]}}
```

`verify` is present only with `--verify` (and not with `--dry-run`).

| Status | Meaning |
| --- | --- |
| `written` | New file created |
| `would-write` | `--dry-run`: would be created, or overwritten with `--force` |
| `skipped-identical` | Exists with the same content (re-runs are no-ops) |
| `skipped-exists` | Exists with different content and was left untouched |
| `overwritten` | Replaced because of `--force` |

Exit codes: `0` OK · `1` a `skipped-exists`, or `--verify` failed · `2` bad arguments or template.
