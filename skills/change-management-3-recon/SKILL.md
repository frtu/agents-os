---
name: change-management-3-recon
description: >
  Reconcile file moves done outside git (file manager, note editor, plain mv) into
  `git mv` renames. Pairs every unstaged deletion (` D old/x.md`) with an
  untracked file of the same name (`?? new/x.md`), checks the content is
  identical, and replays the move with `git mv` so git records `R old -> new`
  and keeps history. Use when the user says "recon the moved files", "find the
  deleted files that were moved", "the removed files have the same name
  elsewhere, git mv them", "reconcile deletions and untracked files", or
  `git status` shows deletions next to same-named untracked files. Differs
  from /change-management-2-refactor, which performs moves the user asks for:
  this skill discovers moves that already happened. Never commits.
allowed-tools: Bash(*change-management-3-recon/scripts/recon.py*) Bash Read
---

# Change Management: Recon (moves done outside git → git mv)

Turn "deleted here + untracked there, same name" into a recorded rename. The
work is deterministic, so a script does it. Don't read the sources to run the
skill: `--help` is enough.

## Input

| Parameter | Default | Meaning |
| --- | --- | --- |
| `repo` | current directory | any path inside the git repository |
| `include_modified` | off | also rename same-name pairs whose content changed |
| `dry_run` | off | report only |

## Process

1. **Plan (dry run).**

   ```bash
   python3 <skills-dir>/change-management-3-recon/scripts/recon.py --repo {repo} --dry-run
   ```

   If no item is `would-move`, `modified` or `ambiguous`, say there is nothing
   to reconcile and stop.

2. **Decide on what the script can't.** Map each status to an action:

   | Status | Action |
   | --- | --- |
   | `would-move` | Proceed. Identical content, so no question is needed |
   | `modified` | Same name but the content differs. Show the pair, and ask once (batched) whether to record them as renames with edits (`--include-modified`) |
   | `ambiguous` | List the candidates. Ask the user which one, then run `/change-management-2-refactor` with the chosen pair after restoring the old path (`mv new old`) |
   | `no-match` | A real deletion. Report it and leave it alone |
   | `staged-deletion` | Already `git rm`-ed. Report it. Unstaging it (`git restore --staged`) and re-running is the user's call |
   | `unmatched-untracked` | New files. Report the count. `/change-management-1-stage` owns staging them |

3. **Apply.** Run the same command without `--dry-run` (add `--include-modified` if the user agreed).
   Statuses become `moved` / `moved-modified`. If any item is `error` (exit
   1), report its message; the file has been put back at its new path.

4. **Verify.** Run `git status --short` and check that each moved pair shows
   `R  old -> new` and that no ` D` remains for them.

5. **Report.** List the renames as `old → new`, plus the held-back pairs and
   real deletions. Mention that the renames are staged but not committed.

## Rules

- **Content decides.** Identical bytes mean a move. Anything else needs the user's yes.
- **Never stage unrelated files.** The script only touches the paired paths;
  don't `git add` the rest.
- **Never commit.** Hand off to `/change-management-9-log` (or
  `/change-management-1-stage` first if other work belongs in the same commit).
- If wikilinks point to the old paths, updating them is `/change-management-2-refactor`'s
  step 3. Run its reference search on the moved names when the moved files are
  wiki pages. Raw sources are usually linked by name, so they rarely need it.

## Chaining

- Before: `/change-management-0-resume` (optional context).
- After: `/change-management-1-stage` → `/change-management-9-log`.
- Ambiguous pairs: `/change-management-2-refactor`.
