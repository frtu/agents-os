#!/usr/bin/env python3
"""Parse a wiki/log.md into sections and map each to committed/uncommitted files.

Usage:
  python3 log_sections.py --workspace <workspace> [--log wiki/log.md]
                          [--status all|uncommitted|committed]
                          [--format table|json|sections] [--file <path>]

Section header convention:  ## [YYYY-MM-DD] operation | Title
A section's known files come from its change-context block (Created/Updated/Moved/Input
lines) plus [[wikilink]]s in the body that resolve to files under the repo.
A file is "committed" when it is tracked and identical to HEAD; untracked, staged, modified
or deleted files are uncommitted.

Statuses per file: committed | uncommitted | missing (neither on disk nor tracked: nothing to commit)
Exit codes: 0 ok, 2 log file or repo missing.
"""

import argparse
import json
import os
import re
import subprocess
import sys

from vault_layout import enter_vault, strip_vault

HEADER_RE = re.compile(r"^##\s*\[(\d{4}-\d{2}-\d{2})\]\s*([^|]+?)\s*(?:\|\s*(.+))?\s*$")
WIKILINK_RE = re.compile(r"\[\[([a-zA-Z0-9][a-zA-Z0-9 _./\-]*?)\]\]")
CTX_KEYS = ("Input", "Created", "Updated", "Moved", "Deleted")


def run_git(repo, *args):
    res = subprocess.run(["git", "-c", "core.quotepath=false", "-C", repo, *args], capture_output=True, text=True)
    return res.returncode, res.stdout, res.stderr


def git_ls_files(repo):
    """Tracked plus untracked (non-ignored) files: a new page is untracked until its backfill."""
    rc, out, _ = run_git(repo, "ls-files", "--cached", "--others", "--exclude-standard")
    return set(out.splitlines()) if rc == 0 else set()


def parse_change_context(body):
    """Extract the fenced change-context block's key: value lines."""
    m = re.search(r"\*\*Change context:\*\*\s*\n+```\n(.*?)```", body, re.S)
    if not m:
        return None
    ctx = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            k = k.strip()
            if k in CTX_KEYS:
                ctx[k] = v.strip()
    return ctx or None


def expand_paths(value, all_files):
    """Split a change-context value into repo-relative paths that exist in the repo.

    Handles comma-separated lists, parenthetical annotations ("raw/docs/Technology/{Search
    (8), ...}"), and human commentary: keep tokens containing a path separator or matching
    a known file stem; drop the rest.
    """
    if not value:
        return []
    value = re.sub(r"\{([^}]*)\}", lambda m: m.group(1), value)  # {A (8), B} → A (8), B
    out = []
    for token in re.split(r"[,;\n]| and ", value):
        tok = token.strip().strip("`'\"").rstrip(".")
        tok = re.sub(r"\s*\(\d+[^)]*\)\s*$", "", tok).strip()  # trailing "(8)" count
        if not tok:
            continue
        if "/" in tok and not tok.startswith(("http", "~/")):
            out.append(tok)
        else:
            # bare stem: match against known file basenames (strip .md both sides)
            stem = tok.lower().removesuffix(".md")
            cands = [f for f in all_files if os.path.basename(f).lower().removesuffix(".md") == stem]
            if len(cands) == 1:
                out.append(cands[0])
    return out


def parse_sections(log_path, all_files, in_vault=False):
    with open(log_path, encoding="utf-8") as fh:
        text = fh.read()
    sections = []
    cur = None
    for line in text.splitlines():
        m = HEADER_RE.match(line)
        if m:
            cur = {
                "date": m.group(1),
                "operation": (m.group(2) or "").strip(),
                "title": (m.group(3) or m.group(2) or "").strip(),
                "body": [],
            }
            sections.append(cur)
        elif cur is not None:
            cur["body"].append(line)
    for s in sections:
        body = "\n".join(s["body"])
        s["body"] = body
        ctx = parse_change_context(body)
        s["change_context"] = ctx
        seeds = []
        if ctx:
            for k in CTX_KEYS:
                paths = expand_paths(ctx.get(k, ""), all_files)
                seeds.extend(strip_vault(p) if in_vault else p for p in paths)
        # wikilinks in body resolving to wiki/ files
        for link in WIKILINK_RE.findall(body):
            slug = link.split("|")[0].strip()
            for cand in (f"wiki/concepts/{slug}.md",):
                pass  # resolved generically below against all_files + filesystem
            matches = [f for f in all_files if os.path.basename(f) == f"{slug}.md"]
            if len(matches) == 1:
                seeds.append(matches[0])
        seen, ordered = set(), []
        for p in seeds:
            if p not in seen:
                seen.add(p)
                ordered.append(p)
        s["files_known"] = ordered
        del s["body"]  # keep JSON lean; use --format sections for raw bodies
    return sections


def git_snapshot(repo):
    """(tracked, dirty) path sets relative to `repo`, read once instead of per file."""
    tracked = set(run_git(repo, "ls-files", "--cached", "-z")[1].split("\0")) - {""}
    rc, out, _ = run_git(repo, "diff", "HEAD", "--name-only", "--relative", "-z")
    # no HEAD yet: nothing is committed
    dirty = set(out.split("\0")) - {""} if rc == 0 else set(tracked)
    return tracked, dirty


def file_state(repo, path, snapshot):
    """committed | uncommitted | missing for one file or directory path."""
    tracked, dirty = snapshot
    path = os.path.normpath(path)

    def hit(paths):
        return path in paths or any(p.startswith(path + "/") for p in paths)

    if hit(dirty):
        return "uncommitted"  # modified, staged or deleted since HEAD
    if hit(tracked):
        return "committed"
    if path.startswith("..") or os.path.isabs(path):
        return "missing"  # outside this repo: nothing to commit here
    # untracked file, or a name in the log that matches nothing (moved, renamed, shortened)
    return "uncommitted" if os.path.lexists(os.path.join(repo, path)) else "missing"


def annotate(repo, sections):
    snapshot = git_snapshot(repo)
    for s in sections:
        files = {"committed": [], "uncommitted": [], "missing": []}
        for p in s["files_known"]:
            files[file_state(repo, p, snapshot)].append(p)
        committed, uncommitted = files["committed"], files["uncommitted"]
        s["files"] = files
        s["committed"] = not uncommitted and bool(committed)
        for k in ("files_known",):
            s.pop(k, None)
    return sections


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", default=".", help="workspace (git repository) root (default: cwd)")
    ap.add_argument("--repo", dest="workspace", default=argparse.SUPPRESS, help=argparse.SUPPRESS)  # old name
    ap.add_argument("--log", default="wiki/log.md", help="log file path relative to the workspace")
    ap.add_argument("--status", choices=("all", "uncommitted", "committed"), default="all")
    ap.add_argument("--format", choices=("table", "json", "sections"), default="table")
    ap.add_argument("--no-vault", action="store_true",
                    help="do not switch into <workspace>/vault when the log is only found there")
    a = ap.parse_args(argv)
    repo, a.log, in_vault = enter_vault(a.workspace, a.log, not a.no_vault)

    log_path = os.path.join(repo, a.log)
    if not os.path.isfile(log_path):
        print(f"log file not found: {log_path}", file=sys.stderr)
        return 2
    rc, _, _ = run_git(repo, "rev-parse", "--git-dir")
    if rc != 0:
        print(f"not a git repository: {repo}", file=sys.stderr)
        return 2

    all_files = git_ls_files(repo)
    sections = parse_sections(log_path, all_files, in_vault)
    annotate(repo, sections)

    if a.status == "uncommitted":
        shown = [s for s in sections if not s["committed"] and s["files"]["uncommitted"]]
    elif a.status == "committed":
        shown = [s for s in sections if s["committed"]]
    else:
        shown = sections

    if a.format == "json":
        print(json.dumps(shown, indent=2))
    elif a.format == "sections":
        for s in shown:
            print(f"\n{'='*70}\n[{s['date']}] {s['operation']} | {s['title']}\n{'='*70}")
            # body was dropped for lean JSON; re-read on demand is unnecessary for sections mode
    else:
        for i, s in enumerate(shown):
            n_c, n_u = len(s["files"]["committed"]), len(s["files"]["uncommitted"])
            flag = "committed" if s["committed"] else "UNCOMMITTED" if n_u else "no files"
            n_m = len(s["files"]["missing"])
            miss = f" (+{n_m} missing)" if n_m else ""
            print(f"{i:>3} · {s['date']} · {flag:<11} · files {n_c}/{n_c + n_u}{miss} · {s['operation']} | {s['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
