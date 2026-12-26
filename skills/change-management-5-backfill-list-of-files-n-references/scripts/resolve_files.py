#!/usr/bin/env python3
"""Resolve the provenance of a list of files: source pages, raw references, portal state.

Usage:
  python3 resolve_files.py --workspace <workspace> --files <f1.md,f2.md,… | @list.txt>
                           [--log wiki/log.md] [--format json|table]

Given seed files (typically one wiki/log.md section's Created/Updated/Moved pages) this reports:
  seeds                    seeds that exist on disk
  seeds_missing            seeds not found on disk                      → stop and ask
  seeds_committed          seeds whose latest state is already committed → report only
  source_pages             wiki/sources/*.md whose frontmatter Source links, body paths or
                           "Pages Produced" wikilinks name a seed       → stage alongside
  raw_referenced           raw/ files referenced by those source pages (untracked included) → stage
  raw_renamed              referenced raw path missing, plausible same-dir name variant  → confirm
  raw_missing              referenced raw path missing, no variant      → report, never stage
  raw_untracked_unreferenced  untracked raw/ files NOT referenced       → NEVER stage
  portal_missing           seed new pages absent from wiki/portal.md    → report

Exit codes: 0 ok (warnings included), 2 bad arguments / repo or log missing.
"""

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys

from vault_layout import VAULT_DIR, enter_vault, strip_vault

WIKILINK_RE = re.compile(r"\[\[([^\]\|]+?)(?:\|[^\]]*)?\]\]")
RAW_PATH_RE = re.compile(r"`?(?:\./)?((?:raw|vault/raw)/[^`\s\)\],\"]+)`?")
FRONTMATTER_RE = re.compile(r"\A---\n(.*?)\n---", re.S)


def run_git(repo, *args):
    res = subprocess.run(["git", "-c", "core.quotepath=false", "-C", repo, *args], capture_output=True, text=True)
    return res.returncode, res.stdout, res.stderr


def git_all_files(repo):
    tracked = set()
    rc, out, _ = run_git(repo, "ls-files", "--cached")
    if rc == 0:
        tracked |= set(out.splitlines())
    rc, out, _ = run_git(repo, "ls-files", "--others", "--exclude-standard")
    if rc == 0:
        tracked |= set(out.splitlines())
    return tracked


def git_is_committed(repo, path):
    rc, out, _ = run_git(repo, "ls-files", "--cached", "--", path)
    if rc != 0 or not out.strip():
        return False
    rc, out, _ = run_git(repo, "diff", "HEAD", "--name-only", "--", path)
    return not (rc == 0 and out.strip())


def normalize(p):
    """Normalize a page-relative path: page paths are vault-relative already ('raw/…' → 'vault/raw/…'
    when the repo layout mounts the vault inside vault/); strip leading ./ only."""
    p = p.strip().strip("`'\"")
    p = re.sub(r"^\./", "", p)
    return p


def parse_frontmatter_sources(text):
    """Return the Source links block's raw values (tolerant parse)."""
    m = FRONTMATTER_RE.match(text)
    if not m:
        return []
    out, in_links = [], False
    for line in m.group(1).splitlines():
        stripped = line.strip()
        if re.match(r"^Source links\s*:", stripped, re.I):
            in_links = True
            continue
        if in_links:
            if stripped.startswith("- "):
                out.append(stripped[2:].strip().strip('"').strip("'"))
            elif stripped and not stripped.startswith("#") and ":" in stripped:
                break  # next frontmatter key
    return out


def body_raw_refs(text):
    """raw/ path-looking strings and raw-resolving wikilinks in the body."""
    refs = set()
    for m in RAW_PATH_RE.finditer(text):
        refs.add(m.group(1))
    for m in WIKILINK_RE.finditer(text):
        slug = m.group(1).strip()
        for cand in (f"raw/{slug}.md", f"raw/{slug}.json", f"raw/{slug}"):
            refs.add(cand)
    return refs


def slug_to_file(slug, all_files):
    """Resolve a wikilink slug to exactly one file (by basename), else None."""
    cands = [f for f in all_files if os.path.basename(f) == f"{slug}.md"]
    return cands[0] if len(cands) == 1 else None


def name_variant_candidates(ref_path, all_files):
    """Same-directory name variants (case, spacing, punctuation) for a missing raw ref."""
    d = os.path.dirname(ref_path)
    base = os.path.basename(ref_path)
    squash = re.sub(r"[^a-z0-9]", "", base.lower())
    cands = []
    for f in all_files:
        if os.path.dirname(f) == d and os.path.basename(f) != base:
            fb = os.path.basename(f)
            if re.sub(r"[^a-z0-9]", "", fb.lower()) == squash:
                cands.append(f)
    return cands


def resolve_slug_stems(stems, all_files, repo):
    """Map bare page-name stems (from log change-context lines) to repo files by basename.

    A stem matching exactly one repo file resolves; ambiguous or unmatched stems come back
    in `unresolved` so the agent can disambiguate (log section body, user).
    """
    by_base = {}
    for f in all_files:
        by_base.setdefault(os.path.splitext(os.path.basename(f))[0], []).append(f)
    out, unresolved = [], []
    for stem in stems:
        cands = by_base.get(os.path.splitext(os.path.basename(stem))[0], [])
        if len(cands) == 1:
            out.append(cands[0])
        else:
            unresolved.append(stem)
    return out, unresolved


def resolve(repo, seeds, log_rel):
    all_files = git_all_files(repo)
    untracked = set()
    rc, out, _ = run_git(repo, "ls-files", "--others", "--exclude-standard")
    if rc == 0:
        untracked = set(out.splitlines())

    seeds = [normalize(s) for s in seeds if s.strip()]
    seeds = [s for s in seeds if s]
    # bare stems (no slash, from log change-context lines) → resolve by basename
    stems = [s for s in seeds if "/" not in s]
    paths = [s for s in seeds if "/" in s]
    resolved_stems, unresolved_stems = resolve_slug_stems(stems, all_files, repo)
    seeds = paths + resolved_stems
    # try path variants: as-given, under vault/, and raw/→vault/raw/
    expanded = []
    for s in seeds:
        variants = [s]
        if s.startswith("wiki/"):
            variants.append(os.path.join("vault", s))
        if s.startswith("raw/"):
            variants.append(os.path.join("vault", s))
        expanded.extend(variants)
    # keep the first existing variant per canonical name; only *fully* unresolved names are missing
    existing = []
    canon_resolved = set()
    for s in expanded:
        canon = re.sub(r"^vault/", "", s)
        if os.path.isfile(os.path.join(repo, s)):
            if canon not in canon_resolved:
                canon_resolved.add(canon)
                existing.append(s)
    missing = sorted(
        {f"{u} (unresolved name)" for u in unresolved_stems}
        | {s for s in expanded if not any(
            re.sub(r"^vault/", "", e) == re.sub(r"^vault/", "", s) for e in existing)}
    )
    committed = [s for s in existing if git_is_committed(repo, s)]

    # --- find source pages for the seeds ---
    seed_names = {os.path.basename(s) for s in existing}
    seed_stems = {os.path.splitext(os.path.basename(s))[0] for s in existing}
    source_pages = set()
    src_dir = os.path.join(repo, "wiki", "sources")
    if os.path.isdir(src_dir):
        for fn in sorted(os.listdir(src_dir)):
            if not fn.endswith(".md"):
                continue
            path = os.path.join("wiki", "sources", fn)
            abs_path = os.path.join(repo, path)
            with open(abs_path, encoding="utf-8") as fh:
                text = fh.read()
            fm_links = [normalize(v) for v in parse_frontmatter_sources(text)]
            produced = any(
                stem in text.lower().replace("_", " ") or f"[[{stem}" in text
                for stem in seed_stems
            )
            hit = produced or any(normalize(v) in existing for v in fm_links)
            if hit:
                source_pages.add(path)

    # --- raw refs from those source pages (frontmatter + body) ---
    raw_referenced, raw_missing, raw_renamed = set(), set(), {}
    for sp in sorted(source_pages):
        with open(os.path.join(repo, sp), encoding="utf-8") as fh:
            text = fh.read()
        refs = set(parse_frontmatter_sources(text)) | body_raw_refs(text)
        for r in refs:
            p = normalize(r)
            if not os.path.isdir(os.path.join(repo, VAULT_DIR)):
                p = strip_vault(p)  # page cites vault/raw/… and repo is the vault itself
            if not p.startswith("raw/"):
                continue
            if os.path.isfile(os.path.join(repo, p)):
                raw_referenced.add(p)
            elif os.path.isdir(os.path.join(repo, p)):
                for root, _dirs, files in os.walk(os.path.join(repo, p)):
                    for f in files:
                        if f.endswith(".md"):
                            full = os.path.relpath(os.path.join(root, f), repo)
                            raw_referenced.add(full)
            else:
                variants = name_variant_candidates(p, all_files)
                if variants:
                    raw_renamed[p] = variants
                else:
                    raw_missing.add(p)

    raw_untracked_unreferenced = sorted(
        u for u in untracked
        if u.startswith("raw/") and u not in raw_referenced
        and not any(fnmatch.fnmatch(u, pat) for pat in ())
    )

    portal_missing = []
    portal = os.path.join(repo, "wiki", "portal.md")
    if os.path.isfile(portal):
        with open(portal, encoding="utf-8") as fh:
            ptext = fh.read()
        for s in existing:
            if s.startswith("wiki/") and os.path.basename(s) not in ptext:
                portal_missing.append(s)

    return {
        "seeds": sorted(existing),
        "seeds_missing": sorted(missing),
        "seeds_committed": sorted(committed),
        "source_pages": sorted(source_pages),
        "raw_referenced": sorted(raw_referenced),
        "raw_renamed": dict(sorted(raw_renamed.items())),
        "raw_missing": sorted(raw_missing),
        "raw_untracked_unreferenced": raw_untracked_unreferenced,
        "portal_missing": sorted(set(portal_missing)),
        "untracked_all": sorted(untracked),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", default=".", help="workspace (git repository) root (default: cwd)")
    ap.add_argument("--repo", dest="workspace", default=argparse.SUPPRESS, help=argparse.SUPPRESS)  # old name
    ap.add_argument("--files", required=True,
                    help="comma/space-separated seed paths, or @path/to/list.txt (one per line)")
    ap.add_argument("--log", default="wiki/log.md", help="log path relative to the workspace (for context)")
    ap.add_argument("--format", choices=("json", "table"), default="json")
    ap.add_argument("--no-vault", action="store_true",
                    help="do not switch into <workspace>/vault when the log is only found there")
    a = ap.parse_args(argv)
    repo, a.log, in_vault = enter_vault(a.workspace, a.log, not a.no_vault)

    if not os.path.isdir(os.path.join(repo, ".git")) and run_git(repo, "rev-parse", "--git-dir")[0] != 0:
        print(f"not a git repository: {repo}", file=sys.stderr)
        return 2

    if a.files.startswith("@"):
        try:
            with open(a.files[1:], encoding="utf-8") as fh:
                seeds = [ln.strip() for ln in fh if ln.strip()]
        except OSError as e:
            print(f"cannot read list file: {e}", file=sys.stderr)
            return 2
    else:
        seeds = re.split(r",|\s{2,}|\n", a.files)
        # rejoin path tokens split by single spaces inside a raw/ segment
        joined, prev_raw = [], False
        for t in (t.strip() for t in seeds):
            if not t:
                continue
            if prev_raw and not t.startswith(("raw/", "vault/")):
                joined[-1] = f"{joined[-1]} {t}"
            else:
                joined.append(t)
            prev_raw = os.path.isdir(t) or t.startswith(("raw/", "vault/raw")) and not t.endswith(".md")
        seeds = [t for t in joined if t]

    if in_vault:
        seeds = [strip_vault(normalize(s)) for s in seeds]
    res = resolve(repo, seeds, a.log)
    if a.format == "json":
        print(json.dumps(res, indent=2))
    else:
        def lst(title, items, note=""):
            print(f"\n{title} ({len(items)}){note}:")
            for i in items:
                print(f"  {i}" if isinstance(i, str) else f"  {i}")
        lst("Seeds to stage", res["seeds"])
        if res["seeds_missing"]:
            lst("Seeds MISSING on disk — stop and ask", res["seeds_missing"])
        if res["seeds_committed"]:
            lst("Seeds already committed (report only)", res["seeds_committed"])
        lst("Source pages to stage", res["source_pages"])
        lst("Raw referenced to stage", res["raw_referenced"])
        if res["raw_renamed"]:
            print("\nRaw RENAME GUESSES — confirm with the user before staging:")
            for k, vs in res["raw_renamed"].items():
                print(f"  referenced {k}\n    candidates: {', '.join(vs)}")
        if res["raw_missing"]:
            lst("Raw referenced but MISSING (never stage)", res["raw_missing"])
        if res["raw_untracked_unreferenced"]:
            lst("Untracked raw NOT referenced — NEVER stage", res["raw_untracked_unreferenced"])
        if res["portal_missing"]:
            lst("New pages MISSING from portal.md (report)", res["portal_missing"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
