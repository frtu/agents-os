# second-brain — script usage

Entry point: `<skills-dir>/second-brain/scripts/second-brain.sh` (stdlib Python, no setup).

## Quick start

```bash
# Refresh every workspace under the current folder, preview first
second-brain.sh refresh-readmes --root . --dry-run
second-brain.sh refresh-readmes --root . --intros /tmp/intros.json

# One workspace
second-brain.sh refresh-readmes --workspace ./garden-club

# New workspace
second-brain.sh scaffold-workspace --root . --name garden-club --theme "community gardening"

# Tests
second-brain.sh --test
```

## `refresh-readmes`

| Option | Meaning |
| --- | --- |
| `--workspace DIR` | Workspace to refresh (repeatable). `DIR/vault/wiki` or a bare vault `DIR/wiki` |
| `--root DIR` | Refresh every child folder of `DIR` that holds a wiki |
| `--intros FILE` | Titles and intros for folder READMEs (below) |
| `--dry-run` | Report, write nothing |
| `--json` | `{"dry_run": bool, "results": [{"workspace", "path", "status", ["key"], ["error"]}]}` |

### Intros JSON

```json
{
  "garden-club/product/entities": {"title": "Entities", "intro": "The **things** the club tracks: plots, seed packets."},
  "projects/initiative-dark-mode": {"title": "Dark Mode", "intro": "Switching the club site to a **dark theme**."}
}
```

Key = `{workspace}/{product|projects}/{folder}`; the `{workspace}/` prefix may be dropped when one workspace is refreshed. The `key` field of a `needs-intro` result is the short form.

### Statuses

| Item | Statuses |
| --- | --- |
| Folder README | `written` · `refreshed` · `up-to-date` · `skipped-exists` (hand-written, never touched) · `skipped-empty` · `needs-intro` (extra row: the default intro was used) |
| Workspace README | `sections-updated` · `up-to-date` · `missing-readme` |
| Docs file (`wiki-schema*.md`, `wiki-architecture*.md`) | `block-updated` · `up-to-date` |
| Any | `error` |

Exit codes: `0` ok · `1` an `error` or `missing-readme` · `2` bad arguments or no workspace found.

### Ownership rules

- A folder README is regenerated only when it starts with the `second-brain:readme generated` HTML comment; the refresh keeps its H1 title and intro (text before the `Part of the **…**` line).
- The workspace README: only the `## Product area` and `## Projects` sections are rewritten.
- Docs files: only the text between `<!-- second-brain:readme-index:start -->` and `<!-- second-brain:readme-index:end -->` is rewritten; the block is appended when absent.
- Formats live in `references/templates/` and `config/readme-index.json`; edit those, not the scripts.

## `scaffold-workspace`

| Option | Meaning |
| --- | --- |
| `--root DIR` | Folder holding workspaces (created if missing) |
| `--name NAME` | kebab-case folder name |
| `--theme TEXT` | One-line theme, written into the extension docs |
| `--dry-run`, `--json` | As above; JSON: `{"workspace", "name", "dry_run", "items": [{"path", "kind", "status"}]}` |

Statuses: `created` · `would-create` · `exists` (non-empty folder; nothing written) · `error`. Exit codes: `0` ok · `1` exists or failed · `2` bad name.

It writes `bootstrap.sh`, `skills/`, `sessions/`, the vault (via `onboarding.sh`) and `vault/docs/` (base + extension files). It never writes `README.md` or agent configs: the agent does (SKILL.md mode B).

## Agent contract

- Always dry-run `refresh-readmes` first; write intros for `needs-intro`, write READMEs for `missing-readme`, then run for real.
- Branch on `status` only, never on stdout text.
