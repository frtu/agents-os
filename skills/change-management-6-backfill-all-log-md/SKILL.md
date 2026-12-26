---
name: change-management-6-backfill-all-log-md
description: >
  Backfill-commits every uncommitted wiki/log.md section, oldest first. Finds the oldest
  uncommitted section, then loops over each section (old → new) calling
  /change-management-5-backfill-list-of-files-n-references — one commit per section, carrying
  that section's files plus the sources/raw references it cites. When all sections are done,
  makes one final commit of everything still untracked under wiki/ (portal.md, log.md, tbd.md,
  READMEs and the like). ANY raw/ file not referenced by an ingested source page is NOT
  committed — untracked raw means un-ingested. Use when the user says "backfill all commits
  from log.md", "commit each log section separately", "reconstruct the missing commits",
  or after recovering a session whose log.md ran ahead of its git history.
allowed-tools: Bash Read Glob Grep Skill
version: 0.1.0
---

# Change Management: Backfill all uncommitted log.md sections

Walk `wiki/log.md` backward through git history and turn every section whose work never landed
in a commit into **one commit per section, oldest first** — then one final commit for the shared
wiki files.

Output for a full run: N section commits + 1 final wiki commit, each with its provenance
(sources, raw inputs), and a report of everything deliberately left uncommitted.

## Files: load when needed

| File | Load when |
| --- | --- |
| `/change-management-5-backfill-list-of-files-n-references` → its `SKILL.md` | **Always.** It is the per-section worker this skill loops over — it owns provenance resolution, staging and the commit itself |
| `/change-management-9-log` → its `SKILL.md` | When a section has no change-context block and the message needs the log-entry format |
| `<skills-dir>/change-management-5-backfill-list-of-files-n-references/references/usage.md` | Script I/O contract for the two scripts below |

## Input Parameters

| Parameter | Description | Default |
| --- | --- | --- |
| `workspace` | Workspace root (a git repository) | `.` |
| `log` | Log file path (relative to `workspace`) | `wiki/log.md` |
| `vault` | If the log is only found under `{workspace}/vault/`, use `{workspace}/vault` as `workspace` for every script and git command (nothing is moved). Off: pass `--no-vault` to the scripts | on |
| `since` | Only sections newer than this git commit (hash) | last commit touching `log.md` |
| `dry_run` | List the section → files → commit plan without committing | off |

## Process

### 1. Snapshot the uncommitted sections

```bash
python3 <skills-dir>/change-management-5-backfill-list-of-files-n-references/scripts/log_sections.py \
  --workspace {workspace} --log {log} --status uncommitted --format json
```

This is the work queue, **oldest first** (log.md is chronological). Sanity-check before looping:

- A section listing `files.missing` names files that no longer exist: stop and ask if one is an
  input the section still needs.
- Every uncommitted section's files actually appear in `git status` (as modified, deleted or
  untracked). A section whose files are all committed is skipped as already done.
- Tell the user the plan in one block: `N sections → N+1 commits`, with each section's
  `date · operation | title · files n`. Then proceed — the invocation of this skill is the
  confirmation (it exists to commit).

In `dry_run`, print the plan and stop.

### 2. Loop: one `-5` call per section, oldest first

For each section in order, invoke
`/change-management-5-backfill-list-of-files-n-references` with:

- `log_section`: this section
- `files`: the section's change-context values plus the wiki files found in `git status`
- `include_shared`: **false** — shared accumulation files (portal.md, log.md, tbd.md, category
  READMEs, docs extensions) are excluded from section commits; the final step owns them.
  Exception: a section whose subject IS one of those shared files (e.g. "refactor: portal
  categories") stages it explicitly.

Between sections, verify the repo state advanced cleanly:

```bash
git log --oneline -1 && git status --short | wc -l
```

Stop the loop and ask the user when:

- a `-5` call reports `seeds_missing` or rename-guess ambiguity it could not resolve with you;
- a section's staged set would include files a *later* section modified (order matters:
  oldest first means later sections re-modifying an earlier file are fine — the earlier commit
  carries the earlier state);
- a hook or commit fails.

Resume semantics: after a fix, re-run step 1 — committed sections drop out of the queue — and
continue from the oldest remaining one.

### 3. Final commit: everything untracked under wiki/

When the queue is empty:

```bash
git status --short -- '{wiki dir}/'
```

- `include_shared` files staged here: `portal.md`, `log.md`, `tbd.md`, `**/README.md` under the
  wiki tree, `docs/wiki-*.md` extensions, and any `AGENTS.md` changes they accompany — plus
  every still-untracked `wiki/**` page (these are pages some section created but the list-based
  resolution missed).
- For each untracked raw/ file these wiki files reference (their `Source links` and body paths),
  stage it too — a source page committed without its raw input is a broken citation. Re-run
  `-5`'s `resolve_files.py` with the final file list to get `raw_referenced`.

**Hard rule: ANY raw/ file NOT referenced by a source page stays uncommitted.**
Untracked-and-unreferenced raw means *not yet ingested*; committing it would lie about the
vault's state. They are reported, never staged:

```bash
python3 <skills-dir>/change-management-5-backfill-list-of-files-n-references/scripts/resolve_files.py \
  --workspace {workspace} --files @/tmp/opencode/final-wiki-files.txt --log {log} --format table
```

- Commit message: `chore(wiki): portal, log, tbd + shared files for the backfilled sections`,
  body naming the sections just committed (`Input:` = the raw files staged in this final commit).

### 4. Final report

```markdown
Backfill complete — {S} section commits + 1 final wiki commit.
- {hash} {date} · {operation} | {title} · {n} files
- {hash} …
- {hash} chore(wiki): … · {n} files

Left uncommitted on purpose:
- raw/ not yet ingested: {list or none}
- other: {list or none}
```

## Rules

- **Oldest first, one commit per section.** Never reorder (later sections build on earlier
  pages), never merge two sections into one commit.
- **Raw/ needs a reference to be committed.** The only rule that overrides "stage what the
  section says" is this one: an unreferenced raw file stays out, even if a section's
  change-context names it — that means the ingest logged it but produced no source page; flag
  it to the user instead.
- **Shared wiki files wait for the final commit** unless they are the section's subject.
- **Never edit log.md.** Sections are already written; the loop only reads them.
- **Never commit a section whose staged set you cannot explain.** Every staged file maps to
  the section's change-context, its sources, or the final-commit rule.

## Edge Cases

- **No uncommitted sections:** report "log.md fully committed" and still check for stray
  untracked wiki/ files (offer the final commit).
- **Log entries with no change-context block:** derive the file list from `git status` +
  section-body wikilinks, confirm with the user, and proceed (the commit message falls back to
  the section header).
- **Duplicate commits already covering a section:** `log_sections.py --status committed`
  skips them; when partial, only the uncommitted remainder is staged.
- **Empty repo / no log.md** (neither at the root nor under `vault/`): report and stop.

## Chaining

- Downstream worker: `/change-management-5-backfill-list-of-files-n-references` (per section).
- After the run, `/second-brain-lint` is a reasonable health check; not automatic.
- This skill supersedes doing the walk by hand ("read log.md, commit per section, then the big
  commit") — when the user asks for that, run this skill.
