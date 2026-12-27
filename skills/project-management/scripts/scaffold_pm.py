#!/usr/bin/env python3
"""
scaffold_pm — orchestrator for the project-management skill.

Renders one note per name (project, epic, story, bug or task), the one-big-base dashboard file (when
absent), and reports the vault state. Statuses per item:

    written         — page created
    skipped-exists  — page already exists (rerun with --force to rewrite)
    base-written    — dashboard or embed .base created
    base-exists     — dashboard or embed .base already present
    modified        — properties of an existing page changed (--set)
    deleted         — page flagged `Deleted: true` (--delete); the file stays
    unchanged       — page already has these values
    tracker-written — tracker section added to a portfolio or product page
    tracker-updated — tracker section refreshed
    tracker-ok      — tracker section already up to date
    tracker-skipped — hand-written section with the same heading, left alone
    error           — invalid input or unwritable path (detail explains)

Usage:
    python3 scaffold_pm.py "Project A" ["Project B" ...] [options]
    python3 scaffold_pm.py "Project A" --set "Status=in progress" [--set Owner=Sam]
    python3 scaffold_pm.py "Project A" --delete

Exit codes: 0 all fine, 1 some item failed, 2 bad arguments.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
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
    tmp.write_bytes(text.encode("utf-8"))  # line endings as given
    os.replace(tmp, path)


def place(notes_dir: Path, kind: str, stem: str, parent_path: Path | None,
          products: list[str] | None) -> Path:
    """Folder of a new page: only a project is placed by its (first) product line."""
    line = products[0] if products and kind == "project" else ""
    return lib.placement(notes_dir, kind, stem, parent_path, line)


def scaffold_page(notes_dir: Path, name: str, force: bool, kind: str = "project",
                  parent: str = "", project: str = "", parent_path: Path | None = None,
                  base_name: str = DEFAULT_BASE_NAME, owner: str = "",
                  products: list[str] | None = None) -> dict:
    """Create one page of the given kind, placed per the placement convention;
    return a status dict."""
    stem = lib.prefixed_stem(kind, name)
    if not stem.removeprefix(f"{lib.KIND_PREFIXES[kind]}-").strip("- "):
        return {"name": name, "status": "error", "detail": "empty name after sanitising"}
    folder = place(notes_dir, kind, stem, parent_path, products)
    path = folder / f"{stem}.md"
    if path.exists() and not force:
        return {"name": stem, "status": "skipped-exists", "path": str(path)}
    text = lib.page(stem, kind, parent, project, base_name,
                    lib.owner_value(owner, notes_dir), title=name, products=products,
                    product=lib.product_value(products or [], notes_dir))
    problems = lib.validate_page(text)
    if problems and not force:
        return {"name": stem, "status": "error", "detail": "; ".join(problems)}
    write_atomic(path, text)
    return {"name": stem, "status": "written", "path": str(path),
            "properties": sorted(lib.SCHEMA)}


def change_page(vault: Path, name: str, values: dict[str, str], kind: str = "",
                dry_run: bool = False) -> dict:
    """Set rendered properties of one existing page; return a status dict."""
    path, problem = lib.find_page(vault, name, kind)
    if problem:
        return {"name": name, "status": "error", "detail": problem}
    result = {"name": name, "path": str(path)}
    if values.get("Owner"):
        owner = lib.owner_value(json.loads(values["Owner"]), path.parent)
        values = {**values, "Owner": lib.property_line("Owner", owner)[0]}
    if "Product" in values:
        values = {**values, "Product": lib.product_value(json.loads(values["Product"]), path.parent)}
    text = path.read_bytes().decode("utf-8")
    new = lib.set_properties(text, values)
    if new == text:
        return {**result, "status": "unchanged"}
    if dry_run:
        return {**result, "status": "dry-run"}
    write_atomic(path, lib.set_properties(new, {"Last Updated": date.today().isoformat()}))
    return {**result, "status": "deleted" if lib.DELETED in values else "modified",
            "properties": sorted(values)}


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
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", dest="changes",
                    help="change a property of the named existing pages (repeatable; empty "
                         "value clears it): "
                         + ", ".join(lib.PLAIN_PROPERTIES + lib.TEXT_PROPERTIES + lib.LIST_PROPERTIES)
                         + ". Several products: repeat Product=")
    ap.add_argument("--delete", action="store_true",
                    help="soft-delete the named existing pages: set `Deleted: true`, keep the "
                         "file. The bases hide them. Undo: remove the property")
    ap.add_argument("--kind", default="",
                    choices=[*lib.PAGE_TEMPLATES, *lib.KIND_ALIASES],
                    help="work-item kind of the pages (default: project; initiative = project). "
                         "With --set or --delete: only match pages of this kind")
    ap.add_argument("--parent", default="",
                    help="parent note name; required for epic (project), story and bug "
                         "(epic or project) and task (story or bug). Prefixed stems "
                         "(epic-raised-beds) and plain names (Raised Beds) both work")
    ap.add_argument("--product-line", action="append", default=[], metavar="LINE",
                    help="product line of the new pages, written to Product (a link when "
                         "the vault has a page for it) and to Tags (repeatable). A project "
                         "also goes to product-{line}/ instead of initiative-*/. Default: "
                         "the parent's products")
    ap.add_argument("--owner", default="",
                    help="accountable person or team, written to Owner of the new pages, "
                         "as a link when the wiki has a member page for that name "
                         "(existing pages: --set Owner=NAME)")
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
    if args.changes or args.delete:
        if args.changes and args.delete:
            ap.error("--set and --delete are exclusive")
        if not args.names:
            ap.error("--set and --delete need at least one page name")
        if args.parent or args.owner or args.portfolio or args.product or args.force:
            ap.error("--set and --delete take no --parent, --owner, --portfolio, --product "
                     "or --force (to change the owner: --set Owner=NAME)")
        args.values = {lib.DELETED: "true"} if args.delete else {}
        for change in args.changes:
            key, equals, value = change.partition("=")
            rendered, problem = lib.property_line(key.strip(), value)
            if not equals or problem:
                ap.error(problem or f"--set takes KEY=VALUE, not {change!r}")
            key = key.strip()
            if key in lib.LIST_PROPERTIES and key in args.values:  # repeated: one more value
                rendered = json.dumps(json.loads(args.values[key]) + json.loads(rendered),
                                      ensure_ascii=False)
            args.values[key] = rendered
        return args
    args.kind = args.kind or "project"
    allowed = lib.ALLOWED_PARENTS[args.kind]
    if allowed and not args.parent:
        ap.error(f"--kind {args.kind} needs --parent ({' or '.join(allowed)})")
    if args.parent and not allowed:
        ap.error("a project is top level: --parent is not allowed")
    args.product_line = [line.strip() for line in args.product_line if line.strip()]
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    notes_dir = Path(args.vault) / args.notes_dir
    results: list[dict] = []

    if args.changes or args.delete:
        results = [change_page(Path(args.vault), name, args.values, args.kind, args.dry_run)
                   for name in args.names]
        print_report(results, args.json, args.quiet)
        return 1 if any(r["status"] == "error" for r in results) else 0

    project, parent_stem, parent_path = "", "", None
    if args.parent:
        project, parent_stem, parent_path, problem = lib.resolve_parent(
            Path(args.vault), args.kind, args.parent)
        if problem:
            results = [{"name": n, "status": "error", "detail": problem} for n in args.names]
            print_report(results, args.json, args.quiet)
            return 1
        if not args.product_line:  # a child belongs to its parent's products
            args.product_line = lib.products_of(parent_path.read_text(encoding="utf-8"))

    base = scaffold_base(notes_dir, args.base_name, args.force, dry_run=args.dry_run)
    results.append(base)
    results.append(scaffold_base(notes_dir, args.base_name, args.force,
                                 dry_run=args.dry_run, embed=True))

    for name in args.names:
        if args.dry_run:
            stem = lib.prefixed_stem(args.kind, name)
            folder = place(notes_dir, args.kind, stem, parent_path, args.product_line)
            path = folder / f"{stem}.md"
            status = "skipped-exists" if path.exists() else "dry-run"
            results.append({"name": stem, "status": status, "path": str(path)})
            continue
        results.append(scaffold_page(notes_dir, name, args.force, args.kind,
                                     parent_stem or args.parent, project, parent_path,
                                     args.base_name, args.owner, args.product_line))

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
