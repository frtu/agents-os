# Usage — backfill scripts

Both scripts are Python 3 stdlib, non-interactive, safe by default (read-only unless the command
is explicitly a write). Run them from anywhere; they resolve the workspace from
`--workspace` (default `.`; the old name `--repo` still works).

**Vault layout.** When `wiki/log.md` is not at the repo root but `<workspace>/vault/wiki/log.md` exists,
both scripts switch into `<workspace>/vault` and continue (a notice goes to stderr; no file is moved).
Output paths are then relative to `vault/`, so run the matching git commands with
`git -C <workspace>/vault`. Pass `--no-vault` to turn this off. A log at the repo root always wins.

## `log_sections.py` — list log.md sections and their uncommitted files

```bash
python3 <skills-dir>/change-management-5-backfill-list-of-files-n-references/scripts/log_sections.py \
  --workspace /path/to/workspace [--log wiki/log.md] [--status all|uncommitted|committed] [--format json|table|sections] [--no-vault]
```

- `--format table` (default): one line per section — `index · date · committed|UNCOMMITTED · files n/m · title`.
  `n/m` = committed-files / total-known-files for that section.
- `--format json`: array of sections, each with `index`, `date`, `title`, `header`, `body`,
  `committed` (bool), `files` (`{committed: [...], uncommitted: [...], missing: [...]}`;
  `missing` = named in the log but neither on disk nor tracked: check these before committing an
  uncommitted section, they may be lost inputs), `change_context`
  (parsed block or `null`), `seed_names` (Created/Updated/Moved/Input values, expanded).
- `--format sections`: raw markdown of each section (for reading the body).
- `--status uncommitted` filters to sections with at least one not-yet-committed file.
- Exit codes: `0` ok, `2` log file missing.

Section detection: `## [YYYY-MM-DD] operation | Title` headers (log.md convention). A section's
known files come from (a) its parsed change-context block (`Created/Updated/Moved/Input:` lines)
and (b) `[[wikilink]]`s in the body that resolve to tracked or untracked (non-ignored) files.
Committed = tracked and identical to `HEAD` (one git snapshot per run, not one call per file).

## `resolve_files.py` — provenance of a file list (sources, raw, portal)

```bash
python3 <skills-dir>/change-management-5-backfill-list-of-files-n-references/scripts/resolve_files.py \
  --workspace /path/to/workspace --files <f1.md,f2.md,…|@list.txt> [--log wiki/log.md] [--format json|table] [--no-vault]
```

Given seed files it reports, per key:

| Key | Meaning | Follow-up |
| --- | --- | --- |
| `seeds` | Seeds that exist on disk | stage these |
| `seeds_missing` | Seeds not found on disk | **stop and ask**; do not guess |
| `seeds_committed` | Seeds whose latest state is already committed | report as "already committed" |
| `source_pages` | `wiki/sources/source-*.md` that reference a seed in frontmatter `Source links` or body, or whose `Pages Produced` names it (as a wikilink slug) | stage alongside |
| `raw_referenced` | `raw/` files referenced by those source pages (frontmatter `Source links` + body paths/links); untracked raw files included — that is the point | stage these |
| `raw_renamed` | raw path referenced but not found, with a best-effort same-directory name match (case/spacing/punctuation variant) | **confirm with the user** before staging |
| `raw_missing` | referenced raw path not found, no plausible variant | report; do not stage |
| `raw_untracked_unreferenced` | untracked `raw/` files NOT referenced by any source for these seeds | **never stage**; report only |
| `portal_missing` | seeds (new pages) absent from `wiki/portal.md` | report; portal belongs to the final wiki commit |

- `--format table`: human-readable grouped listing. `--format json`: the machine contract above.
- Frontmatter parsing: tolerant — `Source links:` block ends at the first non-list line; accepts
  `- raw/...`, `- [[clipping-…]]` and `"- [[…]]"` quoted forms. Body references: `raw/…` paths
  (backtick-quoted or bare) and `[[slug]]` wikilinks resolving to files in the repo.
- Exit codes: `0` ok (including warnings), `2` bad arguments or repo/log missing.

## Agent contract

- Both scripts print results to stdout, progress/warnings to stderr, and never prompt.
- Statuses are fixed: `committed`, `uncommitted`, `missing`, `renamed-guess`, `unreferenced`.
- Branch your run on the JSON keys, not on parsing the table output.
- Tests: `python3 -m unittest discover -s <skills-dir>/change-management-5-backfill-list-of-files-n-references/scripts -p 'test_*.py'`.
