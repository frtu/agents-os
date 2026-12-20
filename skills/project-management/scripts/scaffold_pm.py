#!/usr/bin/env python3
"""
scaffold_pm — orchestrator for the project-management skill.

Renders one project note per name, the one-big-base dashboard file (when
absent), and reports the vault state. Statuses per item:

    written         — page created
    skipped-exists  — page already exists (rerun with --force to rewrite)
    base-written    — dashboard .base created
    base-exists     — dashboard .base already present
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


def scaffold_page(notes_dir: Path, name: str, force: bool) -> dict:
    """Create one project page; return a status dict."""
    safe = lib._safe_name(name)
    if not safe:
        return {"name": name, "status": "error", "detail": "empty name after sanitising"}
    path = notes_dir / f"{safe}.md"
    if path.exists() and not force:
        return {"name": safe, "status": "skipped-exists", "path": str(path)}
    text = lib.project_page(safe)
    problems = lib.validate_page(text)
    if problems and not force:
        return {"name": safe, "status": "error", "detail": "; ".join(problems)}
    write_atomic(path, text)
    return {"name": safe, "status": "written", "path": str(path),
            "properties": sorted(lib.SCHEMA)}


def scaffold_base(notes_dir: Path, base_name: str, force: bool, dry_run: bool = False) -> dict:
    """Create the dashboard .base file; return a status dict (nothing written when dry_run)."""
    path = notes_dir / f"{base_name}.base"
    if path.exists() and not force:
        return {"name": base_name, "status": "base-exists", "path": str(path)}
    yaml_text = lib.base_yaml(base_name, str(notes_dir))
    problems = lib.validate_base(yaml_text)
    if problems and not force:
        return {"name": base_name, "status": "error", "detail": "; ".join(problems)}
    if dry_run:
        return {"name": base_name, "status": "base-dry-run", "path": str(path)}
    write_atomic(path, yaml_text + "\n")
    return {"name": base_name, "status": "base-written", "path": str(path)}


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
    ap.add_argument("names", nargs="+", help="project names (one page each)")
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
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    notes_dir = Path(args.vault) / args.notes_dir
    results: list[dict] = []

    base = scaffold_base(notes_dir, args.base_name, args.force, dry_run=args.dry_run)
    results.append(base)

    for name in args.names:
        if args.dry_run:
            safe = lib._safe_name(name)
            path = notes_dir / f"{safe}.md"
            status = "skipped-exists" if path.exists() else "dry-run"
            results.append({"name": safe, "status": status, "path": str(path)})
            continue
        results.append(scaffold_page(notes_dir, name, args.force))

    existing = lib.scan_vault(notes_dir)
    results.append({"name": "vault-scan", "status": "ok",
                    "kind_notes": len(existing),
                    "detail": ", ".join(p.name for p in existing) or "none yet"})
    print_report(results, args.json, args.quiet)
    return 1 if any(r["status"] == "error" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
