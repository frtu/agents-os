#!/usr/bin/env python3
"""
recon — orchestrator: reconcile moves done outside git into `git mv` renames.

Pairs every unstaged deletion (` D old/x.md`) with an untracked file of the same
basename (`?? new/x.md`), checks the content, and replays the move with `git mv`
so `git status` shows `R  old/x.md -> new/x.md` (history preserved). Never commits.

    python3 recon.py [--repo PATH] [--dry-run] [--include-modified] [--json]

Per deleted file, one status:
  moved               identical content, git mv done
  would-move          identical content, --dry-run (nothing changed)
  moved-modified      same name, content differs, --include-modified given, git mv done
  would-move-modified same as above under --dry-run
  modified            same name, content differs; left alone (pass --include-modified)
  ambiguous           several candidates (none uniquely identical), or one candidate
                      claimed by several deletions; left alone — the user picks
  no-match            no untracked file with that name: a real deletion
  staged-deletion     already `git rm`-ed (index lost it); left alone
  error               the replay failed; file restored to the new path

Untracked files that no deletion claimed are listed as `unmatched-untracked` (new files).

Exit code: 0 = done (any statuses), 1 = at least one `error`, 2 = bad arguments / not a git repo.
"""

from __future__ import annotations

import argparse
import json
import sys

import recon_lib as lib


# --------------------------------------------------------------------------- #
# Planning
# --------------------------------------------------------------------------- #

def plan(repo: str, include_modified: bool) -> tuple[list[dict], list[str], list[str]]:
    """Return (items, staged_deletions, unmatched_untracked). Read-only."""
    deleted, staged = lib.list_deletions(repo)
    untracked = lib.list_untracked(repo)
    matches = lib.match_by_name(deleted, untracked)

    items: list[dict] = []
    for old, cands in matches.items():
        item = {"old": old, "new": None, "candidates": cands, "identical": None, "status": "no-match"}
        if not cands:
            items.append(item)
            continue
        identical = [c for c in cands if lib.same_content(repo, old, c)]
        if len(cands) == 1:
            item["new"], item["identical"] = cands[0], bool(identical)
        elif len(identical) == 1:
            item["new"], item["identical"] = identical[0], True
        else:
            item["status"] = "ambiguous"
            items.append(item)
            continue
        if item["identical"]:
            item["status"] = "move"
        else:
            item["status"] = "move-modified" if include_modified else "modified"
        items.append(item)

    # A candidate claimed by more than one deletion is ambiguous for all of them.
    claims: dict[str, int] = {}
    for it in items:
        if it["new"]:
            claims[it["new"]] = claims.get(it["new"], 0) + 1
    for it in items:
        if it["new"] and claims[it["new"]] > 1:
            it["status"], it["new"] = "ambiguous", None

    claimed = {it["new"] for it in items if it["new"] and it["status"].startswith("move")}
    unmatched = [u for u in untracked if u not in claimed]
    return items, staged, unmatched


# --------------------------------------------------------------------------- #
# Execution
# --------------------------------------------------------------------------- #

def execute(repo: str, items: list[dict], dry_run: bool) -> None:
    for it in items:
        if it["status"] not in ("move", "move-modified"):
            continue
        suffix = "-modified" if it["status"] == "move-modified" else ""
        if dry_run:
            it["status"] = f"would-move{suffix}"
            continue
        try:
            lib.replay_move(repo, it["old"], it["new"])
            it["status"] = f"moved{suffix}"
        except (lib.GitError, OSError) as exc:
            it["status"], it["error"] = "error", str(exc)


def render_text(items: list[dict], staged: list[str], unmatched: list[str]) -> str:
    lines = []
    for it in items:
        if it["new"]:
            lines.append(f"{it['status']:<20} {it['old']} -> {it['new']}")
        elif it["status"] == "ambiguous":
            lines.append(f"{'ambiguous':<20} {it['old']}  candidates: {', '.join(it['candidates'])}")
        else:
            lines.append(f"{it['status']:<20} {it['old']}")
        if it.get("error"):
            lines.append(f"{'':<20}   {it['error']}")
    lines += [f"{'staged-deletion':<20} {p}" for p in staged]
    lines += [f"{'unmatched-untracked':<20} {p}" for p in unmatched]
    return "\n".join(lines) if lines else "nothing to reconcile"


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", default=".", help="path inside the git repository (default: cwd)")
    p.add_argument("--dry-run", action="store_true", help="report the plan, change nothing")
    p.add_argument("--include-modified", action="store_true",
                   help="also git mv same-name pairs whose content differs (rename + modification)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        repo = lib.repo_root(args.repo)
    except lib.GitError as exc:
        print(f"not a git repository: {exc}", file=sys.stderr)
        return 2
    items, staged, unmatched = plan(repo, args.include_modified)
    execute(repo, items, args.dry_run)
    if args.json:
        print(json.dumps({"repo": repo, "dry_run": args.dry_run, "items": items,
                          "staged_deletions": staged, "unmatched_untracked": unmatched}, indent=2))
    else:
        print(render_text(items, staged, unmatched))
    return 1 if any(it["status"] == "error" for it in items) else 0


if __name__ == "__main__":
    sys.exit(main())
