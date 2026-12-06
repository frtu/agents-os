#!/usr/bin/env python3
"""
scan_templates — orchestrator: scan ES search templates, write one CSV per file.

For every `*.json` template in the input folder (minus `--exclude` globs) it
extracts every field clause with the raw evidence needed to judge match mode (fuzziness, wildcard shape, multi_match
type, context, _name tags, ...) and writes `<template-name>.csv` to the output
folder. CSV name = template file stem + `.csv` (product_search.json -> product_search.csv).
A JSON file with no top-level `query` (metadata, parameter samples) is skipped
as `skipped-not-template`.

    python3 scan_templates.py <template-folder> -o <output-folder> [options]

Output: one CSV per template with the columns listed in CSV_COLUMNS (in --help).

Statuses per file: written | skipped-up-to-date | parse-error | skipped-not-template
Exit codes: 0 = all files scanned (skips allowed), 1 = at least one parse
error, 2 = bad arguments (missing folder, no templates found).

This script is high-level only: discovery, skip/overwrite decisions, reporting.
Parsing and extraction live in es_template_lib.
"""

from __future__ import annotations

import argparse
import csv
import fnmatch
import json
import os
import sys
from pathlib import Path

import es_template_lib as lib

GENERATOR = "scan-es-template"

CSV_COLUMNS = [
    "template_file",
    "field",
    "field_type_hint",
    "section",
    "contexts",
    "kinds",
    "fuzziness_values",
    "operators",
    "msm_values",
    "wildcards",
    "multi_types",
    "boosts",
    "parents",
    "clause_names",
    "clause_count",
    "mustache_params",
]

# --------------------------------------------------------------------------- #
# Discovery
# --------------------------------------------------------------------------- #


def discover_templates(folder: Path, excludes: list[str] | None = None) -> list[Path]:
    """List candidate `*.json` files in a folder (sorted), minus names matching an exclude glob."""
    excludes = excludes or []
    return sorted(
        p for p in folder.glob("*.json")
        if not any(fnmatch.fnmatch(p.name, pattern) for pattern in excludes)
    )


def csv_path_for(template: Path, out_dir: Path) -> Path:
    """Map a template file to its CSV output path (`a.json` -> `out/a.csv`)."""
    return out_dir / f"{template.stem}.csv"


def is_up_to_date(template: Path, csv_file: Path) -> bool:
    """True when the CSV exists and is not older than the template."""
    if not csv_file.exists():
        return False
    return csv_file.stat().st_mtime >= template.stat().st_mtime


# --------------------------------------------------------------------------- #
# Per-template scan
# --------------------------------------------------------------------------- #


def scan_template(template: Path) -> dict:
    """Extract rows for one template. Returns {rows, params, error, is_template}."""
    src = template.read_text(encoding="utf-8")
    params = lib.gather_mustache_params(src)
    try:
        doc = lib.load_template(template)
    except lib.TemplateParseError as exc:
        return {"rows": [], "params": params, "error": str(exc), "is_template": True}
    if not isinstance(doc, dict) or "query" not in doc:
        return {"rows": [], "params": params, "error": "", "is_template": False}
    clauses = lib.extract_clauses(doc)
    summarized = lib.summarize_clauses(clauses)
    rows = []
    for row in summarized:
        out = {"template_file": template.name}
        out.update(row)
        out["field_type_hint"] = lib.field_type_hint(row["field"])
        out["mustache_params"] = ",".join(params)
        rows.append(out)
    return {"rows": rows, "params": params, "error": "", "is_template": True}


def write_csv(csv_file: Path, rows: list[dict], force: bool = False) -> None:
    """Write rows as CSV atomically (temp file + rename). Creates the parent dir."""
    csv_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = csv_file.with_suffix(".csv.tmp")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, csv_file)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path,
                    help="folder containing Elasticsearch search templates (*.json)")
    ap.add_argument("-o", "--output-dir", type=Path, default=Path("vault/raw/data"),
                    help="CSV output folder (default: vault/raw/data)")
    ap.add_argument("-x", "--exclude", action="append", default=[], metavar="GLOB",
                    help="skip files whose name matches GLOB (repeatable)")
    ap.add_argument("-n", "--dry-run", action="store_true",
                    help="report what would be written, write nothing")
    ap.add_argument("-f", "--force", action="store_true",
                    help="rewrite CSVs even when up to date")
    ap.add_argument("--json", action="store_true",
                    help="print the report as JSON (for agents)")
    ap.add_argument("-q", "--quiet", action="store_true",
                    help="print only the summary")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    folder = args.folder
    if not folder.is_dir():
        print(f"scan-es-template: not a directory: {folder}", file=sys.stderr)
        return 2
    templates = discover_templates(folder, args.exclude)
    if not templates:
        print(f"scan-es-template: no template *.json found in {folder}", file=sys.stderr)
        return 2

    out_dir = args.output_dir
    if not args.dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for template in templates:
        target = csv_path_for(template, out_dir)
        if not args.force and is_up_to_date(template, target):
            results.append({"file": template.name, "csv": str(target),
                            "status": "skipped-up-to-date", "rows": 0, "error": ""})
            continue
        scanned = scan_template(template)
        if not scanned["is_template"]:
            results.append({"file": template.name, "csv": str(target),
                            "status": "skipped-not-template", "rows": 0, "error": ""})
            continue
        status = "parse-error" if scanned["error"] else "written"
        if scanned["error"]:
            results.append({"file": template.name, "csv": str(target),
                            "status": status, "rows": 0, "error": scanned["error"]})
            continue
        if not args.dry_run:
            write_csv(target, scanned["rows"])
        if not args.quiet:
            print(f"  {template.name}: {len(scanned['rows'])} fields -> {target}",
                  file=sys.stderr)
        results.append({"file": template.name, "csv": str(target), "status": status,
                        "rows": len(scanned["rows"]), "error": ""})

    summary = {}
    for r in results:
        summary[r["status"]] = summary.get(r["status"], 0) + 1
    if args.json:
        print(json.dumps({"summary": summary, "results": results, "output_dir": str(out_dir)},
                         ensure_ascii=False, indent=2))
    else:
        print(f"scanned {len(results)} templates -> {out_dir} | " +
              ", ".join(f"{k}={v}" for k, v in sorted(summary.items())))
    return 1 if summary.get("parse-error") else 0


if __name__ == "__main__":
    sys.exit(main())
