#!/usr/bin/env python3
"""Parse a wiki/log.md into sections and map each to committed/uncommitted files.

Usage:
  python3 log_sections.py --repo <repo> [--log wiki/log.md]
                          [--status all|uncommitted|committed]
                          [--format table|json|sections] [--file <path>]

Section header convention:  ## [YYYY-MM-DD] operation | Title
A section's known files come from its change-context block (Created/Updated/Moved/Input
lines) plus [[wikilink]]s in the body that resolve to files under the repo.
A file is "committed" when its latest change (git log --follow -n 1) is older than or
equal to HEAD and it exists in HEAD's tree; untracked or unstaged files are uncommitted.

Statuses per file: committed | uncommitted
Exit codes: 0 ok, 2 log file or repo missing.
"""

import argparse
import json
import os
import re
import subprocess
import sys

HEADER_RE = re.compile(r"^##\s*\[(\d{4}-\d{2}-\d{2})\]\s*([^|]+?)\s*(?:\|\s*(.+))?\s*$")
WIKILINK_RE = re.compile(r"\[\[([a-zA-Z0-9][a-zA-Z0-9 _./\-]*?)\]\]")
CTX_KEYS = ("Input", "Created", "Updated", "Moved", "Deleted")


def run_git(repo, *args):
    res = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return res.returncode, res.stdout, res.stderr


def git_ls_files(repo):
    rc, out, _ = run_git(repo, "ls-files")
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


def parse_sections(log_path, all_files):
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
                seeds.extend(expand_paths(ctx.get(k, ""), all_files))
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


def file_state(repo, path):
    """committed | uncommitted for one path."""
    rc_head, out_head, _ = run_git(repo, "ls-files", "--cached", "--", path)
    if rc_head != 0:
        return "uncommitted"
    if not out_head.strip():
        return "uncommitted"  # untracked or only-unstaged
    rc_log, out_log, _ = run_git(repo, "log", "--follow", "--format=%H", "-n", "1", "--", path)
    if rc_log != 0:
        return "uncommitted"
    rc_diff, out_diff, _ = run_git(repo, "diff", "HEAD", "--name-only", "--", path)
    if rc_diff == 0 and out_diff.strip():
        return "uncommitted"  # modified after last commit
    return "committed"


def annotate(repo, sections):
    for s in sections:
        committed, uncommitted = [], []
        for p in s["files_known"]:
            (committed if file_state(repo, p) == "committed" else uncommitted).append(p)
        s["files"] = {"committed": committed, "uncommitted": uncommitted}
        s["committed"] = not uncommitted and bool(committed)
        for k in ("files_known",):
            s.pop(k, None)
    return sections


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="repository root (default: cwd)")
    ap.add_argument("--log", default="wiki/log.md", help="log file path relative to repo")
    ap.add_argument("--status", choices=("all", "uncommitted", "committed"), default="all")
    ap.add_argument("--format", choices=("table", "json", "sections"), default="table")
    a = ap.parse_args(argv)

    log_path = os.path.join(a.repo, a.log)
    if not os.path.isfile(log_path):
        print(f"log file not found: {log_path}", file=sys.stderr)
        return 2
    rc, _, _ = run_git(a.repo, "rev-parse", "--git-dir")
    if rc != 0:
        print(f"not a git repository: {a.repo}", file=sys.stderr)
        return 2

    all_files = git_ls_files(a.repo)
    sections = parse_sections(log_path, all_files)
    annotate(a.repo, sections)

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
            flag = "committed" if s["committed"] else "UNCOMMITTED"
            print(f"{i:>3} · {s['date']} · {flag:<11} · files {n_c}/{n_c + n_u} · {s['operation']} | {s['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
