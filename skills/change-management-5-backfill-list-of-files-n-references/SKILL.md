---
name: change-management-5-backfill-list-of-files-n-references
description: >
  Backfill one git commit for a list of modified files — typically one wiki/log.md
  section's worth of work that was completed but never committed. Orchestrates the
  sibling change-management skills: resolves the provenance of each file (its
  sources/ page, and the raw/ documents referenced from there and from portal.md),
  stages by explicit path following change-management-1-stage's rules, builds the
  commit message following change-management-9-log's format, and then commits —
  this skill exists to commit, which is what distinguishes it from -1-stage/-9-log
  (both stop before the commit). Use when the user says "backfill commit",
  "commit the files in this log section", "one commit for this list of files",
  "commit these and their sources", or as the per-section worker invoked by
  /change-management-6-backfill-all-log-md. For work still in progress, use
  /change-management-1-stage instead.
allowed-tools: Bash Read Glob Grep Skill
version: 0.1.0
---

# Change Management: Backfill commit for a list of files (n references)

Turn a list of modified files into **exactly one git commit** that also carries the files'
provenance: the `wiki/sources/` pages that produced them and the `raw/` documents those sources
reference. Built for backfill: the work is already done and logged in `wiki/log.md`, but no
commit captured it.

**This skill commits.** Invoking it is the explicit commit request (normal in-progress work
belongs to `/change-management-1-stage` → `/change-management-9-log`, which stop at the commit
boundary).

## Files: load when needed

| File | Load when |
| --- | --- |
| `/change-management-1-stage` → its `SKILL.md` | Step 3. It owns the staging rules (explicit paths, never `git add .`, gitignore `-f` gotcha) — this skill reuses them, not copies them |
| `/change-management-9-log` → its `SKILL.md` | Step 4. It owns the commit-message format and the change-context block — this skill reuses them |
| `<skills-dir>/change-management-5-backfill-list-of-files-n-references/references/usage.md` | Script I/O contract: commands, JSON keys, exit codes, statuses |
| `references/cases/README.md` | When the input shape matches a recorded case |

Scripts (Python 3 stdlib) live in `scripts/`; run tests with
`python3 -m unittest discover -p 'test_*.py'` from `scripts/`.

## Input Parameters

| Parameter | Description | Default |
| --- | --- | --- |
| `files` | The list of modified/new files (comma- or space-separated paths) | — |
| `log_section` | A `wiki/log.md` section reference: its index from `log_sections.py`, or `date + title` | — |
| `workspace` | Workspace root (a git repository) | `.` |
| `log` | Log file path (relative to `workspace`) | `wiki/log.md` |
| `vault` | If the log is only found under `{workspace}/vault/`, use `{workspace}/vault` as `workspace` for every script and git command (nothing is moved). Off: pass `--no-vault` to the scripts | on |
| `include_shared` | Also stage the shared accumulation files (`portal.md`, `log.md`, `tbd.md`, READMEs) | **false** when invoked by `-6` (its final commit owns them); ask when standalone |

Either `files` or `log_section` is required; both together is best (the section gives the commit
message, the list gives the files).

## Process

### 1. Resolve the input list

- Given `log_section`: run
  `python3 <skills-dir>/change-management-5-backfill-list-of-files-n-references/scripts/log_sections.py --workspace {workspace} --log {log} --status uncommitted --format json`
  and take the matching section. Seeds = the section's change-context `Created` / `Updated` /
  `Moved` / `Input` values. If the section has **no change-context block**, derive seeds from the
  section body (page names) and `git status`, and confirm the list with the user before staging.
- Given only `files`: use them as seeds; read the matching log section afterwards for the commit
  message.
- Seeds may be annotated (`{Dir/ (8)}`, counts, commentary). Expand what the script cannot
  (brace lists, commentary) by listing the directory and reading the section body.

### 2. Resolve provenance (sources → raw)

Run:

```bash
python3 <skills-dir>/change-management-5-backfill-list-of-files-n-references/scripts/resolve_files.py \
  --workspace {workspace} --log {log} --files <seed1,seed2,…> --format json
```

Read the JSON keys (`seeds_missing`, `source_pages`, `raw_referenced`, `raw_renamed`,
`raw_missing`, `raw_untracked_unreferenced`, `portal_missing` — statuses in `references/usage.md`).

- **Trust but verify:** open one `source_pages` hit and confirm it really produced the seeds
  (`Pages Produced` section) before staging on its word.
- `raw_renamed` guesses (case/name variants of a referenced raw path) **need user confirmation**
  before staging.
- `portal_missing`: report; a backfill commit does not fix the portal (that is the final
  wiki commit's job when driven by `-6`).

### 3. Stage (rules from -1-stage)

Stage by explicit path, never `git add .` / `-A`:

- the seed files that exist (`seeds_missing` → stop and ask; do not guess);
- `raw_referenced` (plus user-confirmed `raw_renamed`);
- shared files only when `include_shared`.

Follow -1-stage's gitignore gotcha (`git check-ignore -v`, then `git add -f` for deliberately
staged paths). Verify with `git status --short`: staged set matches the resolved lists; unstage
anything unexpected.

**Raw files not referenced by any source are NOT staged.** An untracked `raw/` document that no
source page cites stays uncommitted — it has not been ingested yet. Report it, never stage it.

### 4. Commit message (format from -9-log)

Build the message following -9-log's format — `{type}: {subject}` (type mapping: ingest → feat,
refactor → refactor, else fix/chore), blank line, then the structured block
(`{operation}: {subject}` / `Trigger:` / `Input:` / `Created:` / `Updated:` / `Moved:`).
Use the log section's title and trigger when available. Write it to a temp file and
`git commit -F {file}` (avoids quoting pitfalls).

### 5. Verify and report

```bash
git log -1 --stat
git status --short
```

Report to the user:

```markdown
Committed {hash} — {type}: {subject} ({N} files: {c} created, {u} updated, {r} raw inputs)
- Source pages carried: {list or none}
- Raw inputs carried: {list or none}
- Left uncommitted: {unreferenced raw files, shared files not included, seeds_missing}
- Warnings: {portal_missing, unresolved seeds}
```

## Rules

- **One commit per invocation.** Never fold two sections into one commit here; the uber loop
  (`-6`) owns the loop and the final shared-files commit.
- **Never stage unreferenced `raw/` files** — ingestion, not backfill, decides when they are
  committed.
- **Never edit `wiki/log.md`** here: the section already exists; this skill only reads it.
  (If the section lacks a change-context block, note it to the user; fixing log.md is the
  human's or `-9-log`'s call, not a silent edit.)
- **Confirm before staging anything ambiguous** (rename guesses, seeds missing on disk,
  unexplained staged files).

## Edge Cases

- **Nothing to commit** (seeds all already committed): report "already committed" with the
  matching commit hash, exit 0.
- **Commit fails** (hooks, identity): surface the error, leave the staged set intact for the
  user.
- **Seeds missing on disk:** stop, report, ask — do not stage a partial set silently.
- **Log file untracked or absent:** report and work from `files` only.

## Chaining

- Invoked per section by `/change-management-6-backfill-all-log-md` (which then makes the final
  shared-files commit itself).
- Standalone: run once for one section/file list; if more sections need backfilling, the user
  can invoke `-6` instead.
