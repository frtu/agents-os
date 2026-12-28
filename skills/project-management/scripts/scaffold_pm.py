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
    converted       — labels updated and page moved to its folder (--convert)
    error           — invalid input or unwritable path (detail explains)

Usage:
    python3 scaffold_pm.py "Project A" ["Project B" ...] [options]
    python3 scaffold_pm.py "Project A" --set "Status=in progress" [--set Owner=Sam]
    python3 scaffold_pm.py "Project A" --delete
    python3 scaffold_pm.py --convert --dry-run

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
          products: list[str] | None, vault: Path | None = None) -> Path:
    """Folder of a new page: only a project is placed by its (first) product line."""
    if parent_path is not None and kind not in lib.CONTAINER_KINDS:
        return lib.leaf_folder(notes_dir, vault or notes_dir, parent_path)
    line = products[0] if products and kind == "project" else ""
    return lib.placement(notes_dir, kind, stem, parent_path, line)


def scaffold_page(notes_dir: Path, name: str, force: bool, kind: str = "project",
                  parent: str = "", project: str = "", parent_path: Path | None = None,
                  base_name: str = DEFAULT_BASE_NAME, owner: str = "",
                  products: list[str] | None = None, title: str = "",
                  values: dict[str, str] | None = None, vault: Path | None = None,
                  parent_title: str = "", project_title: str = "") -> dict:
    """Create one page of the given kind, placed per the placement convention;
    return a status dict."""
    stem = lib.prefixed_stem(kind, name)
    if not stem.removeprefix(f"{lib.KIND_PREFIXES[kind]}-").strip("- "):
        return {"name": name, "status": "error", "detail": "empty name after sanitising"}
    folder = place(notes_dir, kind, stem, parent_path, products, vault)
    path = folder / f"{stem}.md"
    if path.exists() and not force:
        return {"name": stem, "status": "skipped-exists", "path": str(path)}
    text = lib.page(stem, kind, parent, project, base_name,
                    lib.owner_value(owner, notes_dir), title=title or name, products=products,
                    product=lib.product_value(products or [], notes_dir),
                    parent_title=parent_title, project_title=project_title)
    if values:
        text = lib.set_properties(text, values)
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
    title = values.get(lib.TITLE)
    values = {k: v for k, v in values.items() if k != lib.TITLE}
    new = lib.set_properties(text, values)
    if title:
        new = lib.set_title(new, title)
    if new == text:
        return {**result, "status": "unchanged"}
    if dry_run:
        return {**result, "status": "dry-run"}
    if title:  # the links to this page show its title: its own Project, its children
        new = lib.relabel(new, {path.stem: title})
    write_atomic(path, lib.set_properties(new, {"Last Updated": date.today().isoformat()}))
    for other in lib.scan_vault(vault) if title else []:
        before = other.read_bytes().decode("utf-8")
        after = lib.relabel(before, {path.stem: title})
        if after != before:
            write_atomic(other, after)
    return {**result, "status": "deleted" if lib.DELETED in values else "modified",
            "properties": sorted(values)}


def convert(vault: Path, notes_dir: Path, dry_run: bool = False) -> list[dict]:
    """Bring the pages of notes_dir to the current labels, link labels and folders. Only pages
    lying directly in notes_dir move; names do not change, so links by name hold.
    A project without a Parent gets its workspace page. Bases get the current labels in
    their filters."""
    pages = lib.scan_vault(notes_dir)
    titles = {p.stem: lib.title_of(p.read_text(encoding="utf-8")) for p in pages}
    moves = {}
    for path in pages:
        if path.parent != notes_dir:
            continue
        text = path.read_text(encoding="utf-8")
        kind = lib.kind_of(text)
        if kind in lib.CONTAINER_KINDS:
            moves[path] = notes_dir / lib.own_stem(kind, path.stem)
        elif kind in lib.KIND_PREFIXES:
            moves[path] = lib.leaf_folder(notes_dir, vault, path)
    results = []
    for path in pages:
        text = path.read_bytes().decode("utf-8")
        new, unknown = lib.convert_labels(text)
        new = lib.relabel(new, titles)
        if lib.kind_of(new) == "project" and not lib.property_of(new, "Parent"):
            workspace = lib.workspace_page(path.parent)
            if workspace:
                new = lib.set_properties(new, {"Parent": lib.workspace_link(workspace)})
        target = moves.get(path, path.parent) / path.name
        result = {"name": path.stem, "path": str(target)}
        if unknown:
            result["detail"] = "not a known label: " + ", ".join(unknown)
        if new == text and target == path:
            results.append({**result, "status": "unchanged"})
            continue
        if target != path and target.exists():
            results.append({**result, "status": "error", "detail": f"{target} already exists"})
            continue
        if not dry_run:
            if new != text:
                write_atomic(path, lib.set_properties(
                    new, {"Last Updated": date.today().isoformat()}))
            if target != path:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.rename(path, target)
        results.append({**result, "status": "dry-run" if dry_run else "converted",
                        **({"from": str(path)} if target != path else {})})
    for path in sorted(notes_dir.glob("*.base")):
        text = path.read_text(encoding="utf-8")
        new = lib.label_filters(text)
        if new != text and not dry_run:
            write_atomic(path, new)
        results.append({"name": path.name, "path": str(path), "status":
                        "unchanged" if new == text else "dry-run" if dry_run else "converted"})
    return results


def scaffold_base(notes_dir: Path, base_name: str, force: bool, dry_run: bool = False,
                  embed: bool = False) -> dict:
    """Create the dashboard (or embed) .base file; return a status dict (nothing written when dry_run)."""
    if embed:
        base_name = f"{base_name} embed"
    path = notes_dir / f"{base_name}.base"
    if path.exists() and not force:
        result = {"name": base_name, "status": "base-exists", "path": str(path)}
        text = path.read_text(encoding="utf-8")
        if lib.label_filters(text) != text:
            result["detail"] = "filters on older labels, so new pages do not show: run --convert"
        return result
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
    if tracker == "portfolio" and not lib.is_workspace_page(path):
        result["detail"] = ("not named workspace-{slug}.md with Category: workspace, so new "
                            "projects do not link to it (portfolio-page.md)")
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
        if item.get("detail") and item["name"] != "vault-scan":
            line += f" — {item['detail']}"
        print(line)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", help="page names (one page each)")
    ap.add_argument("--portfolio", action="append", default=[], metavar="PAGE",
                    help="add or refresh the portfolio tracker in a workspace page, "
                         "workspace-{slug}.md (path relative to the vault, repeatable)")
    ap.add_argument("--product", action="append", default=[], metavar="PAGE",
                    help="add or refresh the product tracker in a product page "
                         "(path relative to the vault, repeatable)")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", dest="changes",
                    help="change a property of the named existing pages (repeatable; empty "
                         "value clears it): "
                         + ", ".join(lib.PLAIN_PROPERTIES + lib.TEXT_PROPERTIES + lib.LIST_PROPERTIES)
                         + ". Several products: repeat Product=")
    ap.add_argument("--with", action="append", default=[], metavar="KEY=VALUE", dest="given",
                    help="property of the new page (repeatable): the keys of --set, except "
                         "Owner (--owner), Product (--product-line) and Title (--title)")
    ap.add_argument("--title", default="",
                    help="heading of the new page when it differs from its name (one page)")
    ap.add_argument("--convert", action="store_true",
                    help="bring existing pages to the current labels (config/labels.json) and "
                         "folders, and the bases' filters to these labels. Names do not change")
    ap.add_argument("--delete", action="store_true",
                    help="soft-delete the named existing pages: set `Deleted: true`, keep the "
                         "file. The bases hide them. Undo: remove the property")
    ap.add_argument("--kind", default="",
                    choices=[*lib.PAGE_TEMPLATES, *lib.KIND_ALIASES],
                    help="work-item kind of the pages (default: project; initiative = project). "
                         "With --set or --delete: only match pages of this kind")
    ap.add_argument("--parent", default="",
                    help="parent note name; for a project its workspace page (default: the one "
                         "above the notes folder); required for epic (project), story and bug "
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
    if args.convert:
        if (args.names or args.portfolio or args.product or args.changes or args.delete
                or args.given or args.title or args.force):
            ap.error("--convert takes only --vault, --notes-dir, --dry-run and --json")
        return args
    if not (args.names or args.portfolio or args.product):
        ap.error("give at least one page name, --portfolio, --product or --convert")
    args.kind = lib.KIND_ALIASES.get(args.kind, args.kind)
    if args.changes or args.delete:
        if args.changes and args.delete:
            ap.error("--set and --delete are exclusive")
        if not args.names:
            ap.error("--set and --delete need at least one page name")
        if (args.parent or args.owner or args.portfolio or args.product or args.force
                or args.given or args.title):
            ap.error("--set and --delete take no --parent, --owner, --with, --title, --portfolio, --product "
                     "or --force (to change the owner: --set Owner=NAME)")
        args.values = {lib.DELETED: "true"} if args.delete else {}
        for change in args.changes:
            key, rendered = rendered_property(ap, "--set", change)
            if key in lib.LIST_PROPERTIES and key in args.values:  # repeated: one more value
                rendered = json.dumps(json.loads(args.values[key]) + json.loads(rendered),
                                      ensure_ascii=False)
            args.values[key] = rendered
        return args
    args.values = {}
    for change in args.given:
        key, rendered = rendered_property(ap, "--with", change)
        if key in ("Owner", lib.TITLE, *lib.LIST_PROPERTIES):
            ap.error(f"--with does not take {key}: use --owner, --product-line or --title")
        args.values[key] = rendered
    if args.title and len(args.names) != 1:
        ap.error("--title takes exactly one page name")
    args.title = " ".join(args.title.split())
    args.kind = args.kind or "project"
    allowed = lib.ALLOWED_PARENTS[args.kind]
    if allowed and not args.parent:
        ap.error(f"--kind {args.kind} needs --parent ({' or '.join(allowed)})")
    args.product_line = [line.strip() for line in args.product_line if line.strip()]
    return args


def rendered_property(ap: argparse.ArgumentParser, option: str, change: str) -> tuple[str, str]:
    """(property, rendered value) of one KEY=VALUE; a wrong one ends the run."""
    key, equals, value = change.partition("=")
    rendered, problem = lib.property_line(key.strip(), value)
    if not equals or problem:
        ap.error(problem or f"{option} takes KEY=VALUE, not {change!r}")
    return key.strip(), rendered


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    notes_dir = Path(args.vault) / args.notes_dir
    results: list[dict] = []

    if args.convert:
        results = convert(Path(args.vault), notes_dir, args.dry_run)
        print_report(results, args.json, args.quiet)
        return 1 if any(r["status"] == "error" for r in results) else 0

    if args.changes or args.delete:
        results = [change_page(Path(args.vault), name, args.values, args.kind, args.dry_run)
                   for name in args.names]
        print_report(results, args.json, args.quiet)
        return 1 if any(r["status"] == "error" for r in results) else 0

    project, parent_stem, parent_path, parent_title = "", "", None, ""
    if args.kind == "project" and args.names:
        workspace, problem = (lib.named_workspace(Path(args.vault), args.parent) if args.parent
                              else (lib.workspace_page(notes_dir), ""))
        if problem:
            results = [{"name": n, "status": "error", "detail": problem} for n in args.names]
            print_report(results, args.json, args.quiet)
            return 1
        if workspace:
            parent_stem = workspace.stem
            parent_title = lib.title_of(workspace.read_text(encoding="utf-8", errors="replace"))
    elif args.parent:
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
            folder = place(notes_dir, args.kind, stem, parent_path, args.product_line,
                           Path(args.vault))
            path = folder / f"{stem}.md"
            status = "skipped-exists" if path.exists() else "dry-run"
            results.append({"name": stem, "status": status, "path": str(path)})
            continue
        results.append(scaffold_page(notes_dir, name, args.force, args.kind,
                                     parent_stem or args.parent, project, parent_path,
                                     args.base_name, args.owner, args.product_line,
                                     args.title, args.values, Path(args.vault),
                                     parent_title or lib.title_at(Path(args.vault), parent_stem),
                                     lib.title_at(Path(args.vault), project)))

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
