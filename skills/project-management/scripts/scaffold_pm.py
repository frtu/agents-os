#!/usr/bin/env python3
"""
scaffold_pm — orchestrator for the project-management skill.

Renders one note per name (project, epic, story, bug or task), the one-big-base dashboard file (when
absent), and reports the vault state. Statuses per item:

    written         — page created
    skipped-exists  — page already exists (rerun with --force to rewrite)
    base-written    — dashboard or embed .base created
    base-exists     — dashboard or embed .base already present
    tracker-written — tracker section added to a portfolio or product page
    tracker-updated — tracker section refreshed
    tracker-ok      — tracker section already up to date
    tracker-skipped — hand-written section with the same heading, left alone
    error           — invalid input or unwritable path (detail explains)

Usage:
    python3 scaffold_pm.py "Project A" ["Project B" ...] [options]

Exit codes: 0 all fine, 1 some item failed, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pm_lib as lib

DEFAULT_NOTES_DIR = "vault/wiki/projects" if Path("vault/wiki/projects").is_dir() else "projects"
DEFAULT_BASE_NAME = "project management"


# --------------------------------------------------------------------------- #
# Actions
# ---------------------------------------------------------------------------

def write_atomic(path: Path, text: str) -> None:
    """Write text atomically (temp file in the same folder + os.replace)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def scaffold_page(notes_dir: Path, name: str, force: bool, kind: str = "project",
                  parent: str = "", project: str = "",
                  base_name: str = DEFAULT_BASE_NAME) -> dict:
    """Create one page of the given kind; return a status dict."""
    safe = lib._safe_name(name)
    if not safe:
        return {"name": name, "status": "error", "detail": "empty name after sanitising"}
    path = notes_dir / f"{safe}.md"
    if path.exists() and not force:
        return {"name": safe, "status": "skipped-exists", "path": str(path)}
    text = lib.page(safe, kind, parent, project, base_name)
    problems = lib.validate_page(text)
    if problems and not force:
        return {"name": safe, "status": "error", "detail": "; ".join(problems)}
    write_atomic(path, text)
    return {"name": safe, "status": "written", "path": str(path),
            "properties": sorted(lib.SCHEMA)}


def scaffold_base(notes_dir: Path, base_name: str, force: bool, dry_run: bool = False,
                  embed: bool = False) -> dict:
    """Create the dashboard (or embed) .base file; return a status dict (nothing written when dry_run)."""
    if embed:
        base_name = f"{base_name} embed"
    path = notes_dir / f"{base_name}.base"
    if path.exists() and not force:
        return {"name": base_name, "status": "base-exists", "path": str(path)}
    if embed:
        yaml_text = lib.base_yaml("embed-base.md")
        problems = lib.validate_embed_base(yaml_text)
    else:
        yaml_text = lib.base_yaml()
        problems = lib.validate_base(yaml_text)
    if problems and not force:
        return {"name": base_name, "status": "error", "detail": "; ".join(problems)}
    if dry_run:
        return {"name": base_name, "status": "base-dry-run", "path": str(path)}
    write_atomic(path, yaml_text + "\n")
    return {"name": base_name, "status": "base-written", "path": str(path)}


def scaffold_tracker(vault: Path, page: str, tracker: str, base_name: str,
                     dry_run: bool = False) -> dict:
    """Add or refresh the tracker section of an existing page; return a status dict."""
    path = vault / page
    result = {"name": f"{tracker} tracker", "path": str(path)}
    if not path.is_file():
        return {**result, "status": "error", "detail": f"{path} not found: create the page first"}
    text = path.read_bytes().decode("utf-8")
    new = lib.add_tracker(text, tracker, base_name)
    if new is None:
        return {**result, "status": "tracker-skipped",
                "detail": "hand-written section or broken markers, left alone"}
    if new == text:
        return {**result, "status": "tracker-ok"}
    if dry_run:
        return {**result, "status": "tracker-dry-run"}
    write_atomic(path, new)
    return {**result, "status": "tracker-updated" if lib.TRACKER_START in text
            else "tracker-written"}


def print_report(results: list[dict], as_json: bool, quiet: bool) -> None:
    """Print the run report to stdout (JSON only with --json)."""
    if as_json:
        print(json.dumps({"summary": {}, "results": results},
                         ensure_ascii=False, indent=2))
        return
    for item in results:
        line = f"{item['status']:<15} {item.get('path', item['name'])}"
        if item["status"] == "error":
            line += f" — {item.get('detail', '')}"
        print(line)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="page names (one page each)")
    ap.add_argument("--portfolio", action="append", default=[], metavar="README",
                    help="add or refresh the portfolio tracker in a workspace README "
                         "(path relative to the vault, repeatable)")
    ap.add_argument("--product", action="append", default=[], metavar="PAGE",
                    help="add or refresh the product tracker in a product page "
                         "(path relative to the vault, repeatable)")
    ap.add_argument("--kind", default="project",
                    choices=[*lib.PAGE_TEMPLATES, *lib.KIND_ALIASES],
                    help="work-item kind of the pages (default: project; initiative = project)")
    ap.add_argument("--parent", default="",
                    help="parent note name; required for epic (project), story and bug "
                         "(epic or project) and task (story or bug)")
    ap.add_argument("--vault", default=".", help="vault root (default: .)")
    ap.add_argument("--notes-dir", default=DEFAULT_NOTES_DIR,
                    help=f"notes folder inside the vault (default: {DEFAULT_NOTES_DIR})")
    ap.add_argument("--base-name", default=DEFAULT_BASE_NAME,
                    help=f"dashboard base file name (default: {DEFAULT_BASE_NAME!r})")
    ap.add_argument("-n", "--dry-run", action="store_true",
                    help="report paths and statuses, write nothing")
    ap.add_argument("-f", "--force", action="store_true",
                    help="overwrite existing pages/base we would otherwise skip")
    ap.add_argument("--json", action="store_true",
                    help="print the report as JSON (for agents)")
    ap.add_argument("-q", "--quiet", action="store_true", help="print only statuses")
    args = ap.parse_args(argv)
    if not (args.names or args.portfolio or args.product):
        ap.error("give at least one page name, --portfolio or --product")
    args.kind = lib.KIND_ALIASES.get(args.kind, args.kind)
    allowed = lib.ALLOWED_PARENTS[args.kind]
    if allowed and not args.parent:
        ap.error(f"--kind {args.kind} needs --parent ({' or '.join(allowed)})")
    if args.parent and not allowed:
        ap.error("a project is top level: --parent is not allowed")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    notes_dir = Path(args.vault) / args.notes_dir
    results: list[dict] = []

    project = ""
    if args.parent:
        project, problem = lib.resolve_parent(Path(args.vault), args.kind, args.parent)
        if problem:
            results = [{"name": n, "status": "error", "detail": problem} for n in args.names]
            print_report(results, args.json, args.quiet)
            return 1

    base = scaffold_base(notes_dir, args.base_name, args.force, dry_run=args.dry_run)
    results.append(base)
    results.append(scaffold_base(notes_dir, args.base_name, args.force,
                                 dry_run=args.dry_run, embed=True))

    for name in args.names:
        if args.dry_run:
            safe = lib._safe_name(name)
            path = notes_dir / f"{safe}.md"
            status = "skipped-exists" if path.exists() else "dry-run"
            results.append({"name": safe, "status": status, "path": str(path)})
            continue
        results.append(scaffold_page(notes_dir, name, args.force, args.kind,
                                     args.parent, project, args.base_name))

    for tracker, pages in (("portfolio", args.portfolio), ("product", args.product)):
        for page in pages:
            results.append(scaffold_tracker(Path(args.vault), page, tracker,
                                            args.base_name, args.dry_run))

    existing = lib.scan_vault(notes_dir)
    results.append({"name": "vault-scan", "status": "ok",
                    "kind_notes": len(existing),
                    "detail": ", ".join(p.name for p in existing) or "none yet"})
    print_report(results, args.json, args.quiet)
    return 1 if any(r["status"] == "error" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
