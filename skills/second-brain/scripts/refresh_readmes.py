"""Refresh the README index of one or more second-brain workspaces.

For each workspace (a folder holding vault/wiki/, or a bare vault holding wiki/):

  1. every non-empty folder wiki/product/{area}/ and wiki/projects/{project}/
     gets a README.md (rendered from references/templates/area-readme.md);
  2. the workspace README.md gets its `## Product area` and `## Projects`
     sections rebuilt (references/templates/index-sections.md);
  3. every docs/wiki-schema*.md gets the README convention block and every
     docs/wiki-architecture*.md gets the area/project routing block, between
     <!-- second-brain:readme-index:start/end --> markers.

A folder README starting with the `second-brain:readme generated` marker is
regenerated, keeping its title and intro. A README without the marker is
hand-written: it is never overwritten, only linked from the index.

Inputs
  --workspace DIR     a workspace to refresh (repeatable)
  --root DIR          refresh every child folder of DIR that holds a wiki
  --intros FILE       JSON {"<workspace>/<product|projects>/<folder>":
                      {"title": "...", "intro": "..."}}; key may omit the
                      "<workspace>/" prefix when only one workspace is given.
                      Used for new READMEs, and overrides a generated README's
                      kept title/intro.
  --dry-run           report what would change, write nothing
  --json              machine-readable report on stdout

Item statuses
  folder README   written | refreshed | up-to-date | skipped-exists | skipped-empty | needs-intro
  workspace README sections-updated | up-to-date | missing-readme
  docs file       block-updated | up-to-date
  any             error
  `needs-intro` is reported alongside `written`/dry-run when a new README had
  no intro in --intros and got the default one: write an intro and re-run.

Exit codes
  0 success   1 at least one item is `error` or `missing-readme`   2 bad arguments / no workspace found
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readme_lib as rl  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--workspace", action="append", default=[])
    p.add_argument("--root")
    p.add_argument("--intros")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--json", action="store_true")
    return p.parse_args(argv)


def discover(args):
    dirs = list(args.workspace)
    if args.root:
        root = Path(args.root)
        dirs += [str(root / c) for c in sorted(os.listdir(root))
                 if (root / c).is_dir() and not c.startswith(".")]
    layouts = []
    for d in dirs:
        lay = rl.workspace_layout(d)
        if lay:
            layouts.append(lay)
        elif args.workspace and d in args.workspace:
            print(f"warning: no wiki/ under {d}", file=sys.stderr)
    return layouts


def lookup_intro(intros, ws, key, single):
    return intros.get(f"{ws}/{key}") or (intros.get(key) if single else None)


def refresh_folder(lay, cat, folder, cfg, intros, single, dry, results):
    """Write/refresh one folder README; return its index row or None."""
    key = f"{cat}/{folder.name}"
    readme = folder / "README.md"
    item = {"workspace": lay["name"], "path": str(readme.relative_to(lay["root"]))}
    if rl.count_md(folder) == 0:
        results.append({**item, "status": "skipped-empty"})
        return None
    given = lookup_intro(intros, lay["name"], key, single) or {}
    existing = readme.read_text(encoding="utf-8") if readme.exists() else None
    if existing is not None and not rl.is_generated(existing):
        results.append({**item, "status": "skipped-exists"})
    else:
        kept_title, kept_intro = rl.parse_generated(existing) if existing else ("", "")
        title = given.get("title") or kept_title or rl.default_title(folder.name)
        intro = given.get("intro") or kept_intro
        needs_intro = not intro
        if needs_intro:
            intro = f"Index of the `{folder.name}` {cfg['categories'][cat]['kind']}."
        text = rl.render_folder_readme(folder, cat, lay["name"], lay["readme"], title, intro, cfg)
        if existing == text:
            status = "up-to-date"
        else:
            status = "refreshed" if existing else "written"
            if not dry:
                rl.atomic_write(readme, text)
        results.append({**item, "status": status})
        if needs_intro:
            results.append({**item, "status": "needs-intro", "key": key})
        if dry and status != "up-to-date":
            existing = text  # summarise what would be written
    src = readme.read_text(encoding="utf-8") if readme.exists() and not dry else existing
    _, summary = rl.summarise_text(src or "", cfg["summary_max_chars"])
    return (folder.name, summary, readme)


def refresh_workspace(lay, cfg, intros, single, dry, results):
    rows = {c: [] for c in rl.CATEGORIES}
    for cat in rl.CATEGORIES:
        base = lay["wiki"] / cat
        if not base.is_dir():
            continue
        root_readme = base / "README.md"
        if cat == "product" and root_readme.exists() and not rl.is_generated(
                root_readme.read_text(encoding="utf-8")) and rl.count_md(base):
            _, s = rl.summarise_file(root_readme, cfg["summary_max_chars"])
            rows[cat].append((None, s, root_readme))
        for name in rl.subdirs(base):
            try:
                row = refresh_folder(lay, cat, base / name, cfg, intros, single, dry, results)
            except Exception as e:  # report and continue with the next folder
                results.append({"workspace": lay["name"], "path": f"{cat}/{name}",
                                "status": "error", "error": str(e)})
                continue
            if row:
                rows[cat].append(row)

    # 2. workspace README sections
    item = {"workspace": lay["name"], "path": "README.md"}
    if not lay["readme"].exists():
        results.append({**item, "status": "missing-readme"})
    else:
        table_rows = {c: [(cfg["index_table"]["root_name"] if n is None else f"`{n}`",
                           os.path.relpath(r, lay["readme"].parent), s)
                          for n, s, r in rows[c]] for c in rl.CATEGORIES}
        block = rl.render_index_sections(table_rows, cfg)
        old = lay["readme"].read_text(encoding="utf-8")
        new = rl.replace_sections(old, [cfg["categories"][c]["section"] for c in rl.CATEGORIES],
                                  block, cfg["insert_sections_before"])
        status = "up-to-date" if new == old else "sections-updated"
        if status != "up-to-date" and not dry:
            rl.atomic_write(lay["readme"], new)
        results.append({**item, "status": status})

    # 3. docs blocks
    docs = lay["docs"]
    if not docs.is_dir():
        return
    c = cfg["categories"]
    schema_block = rl.fill(rl.load_template("docs-schema-block.md"), {
        "PRODUCT_HEADING": c["product"]["section"],
        "PROJECTS_HEADING": c["projects"]["section"]})
    lists = {}
    for cat in rl.CATEGORIES:
        lst = [(f"{cat}" if n is None else f"{cat}/{n}", s, r) for n, s, r in rows[cat]]
        lists[cat] = rl.render_docs_list(lst, cfg, c[cat]["empty"], docs)
    arch_block = rl.fill(rl.load_template("docs-architecture-block.md"), {
        "PRODUCT_LIST": lists["product"], "PROJECTS_LIST": lists["projects"]})
    for f in sorted(docs.iterdir()):
        if f.suffix != ".md":
            continue
        if f.name.startswith("wiki-schema"):
            block = schema_block
        elif f.name.startswith("wiki-architecture"):
            block = arch_block
        else:
            continue
        old = f.read_text(encoding="utf-8")
        new = rl.replace_marked_block(old, block)
        status = "up-to-date" if new == old else "block-updated"
        if status != "up-to-date" and not dry:
            rl.atomic_write(f, new)
        results.append({"workspace": lay["name"], "path": str(f.relative_to(lay["root"])),
                        "status": status})


def main(argv=None):
    args = parse_args(argv)
    if not args.workspace and not args.root:
        print("error: give --workspace DIR or --root DIR", file=sys.stderr)
        return 2
    layouts = discover(args)
    if not layouts:
        print("error: no workspace with a wiki/ folder found", file=sys.stderr)
        return 2
    intros = {}
    if args.intros:
        with open(args.intros, encoding="utf-8") as f:
            intros = json.load(f)
    cfg = rl.load_config()
    results = []
    for lay in layouts:
        print(f"refreshing {lay['name']}", file=sys.stderr)
        refresh_workspace(lay, cfg, intros, len(layouts) == 1, args.dry_run, results)

    if args.json:
        print(json.dumps({"dry_run": args.dry_run, "results": results}, indent=2))
    else:
        for r in results:
            print(f"{r['status']:<17} {r['workspace']}/{r['path']}")
    bad = any(r["status"] in ("error", "missing-readme") for r in results)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
