#!/usr/bin/env python3
"""
{script} — {one-line role: util library | orchestrator | gate}.

{What it does, in 2–5 lines. For a CLI: usage line, decision flow, statuses, exit codes.}

    python3 {script}.py <inputs> [options]

Exit code: 0 = OK, 1 = …, 2 = ….
"""
# Template for a skill's scripts/{script}.py. Rules: ../skill-factory-scripts/python.md.
# Copy it, replace every {placeholder}, drop the parts the script doesn't need, delete this comment.

from __future__ import annotations      # modern type hints on Python 3.9+

import argparse                          # 1. stdlib, alphabetical
import json
import os
import sys
from pathlib import Path

import {domain}_lib as lib               # 2. local modules (same folder); third-party imported where needed

GENERATOR = "{skill}"                     # 3. constants, UPPER_SNAKE
SCRIPTS_DIR = Path(__file__).resolve().parent
CACHE_DIR = Path(os.environ.get("{SKILL}_CACHE", Path.home() / ".cache" / "{skill}"))


# --------------------------------------------------------------------------- #
# {Group name}                             4. functions grouped under banners
# --------------------------------------------------------------------------- #

def discover(inputs: list[str]) -> list[Path]: ...

def process(item: Path, args: argparse.Namespace) -> dict: ...

def print_report(results: list[dict], as_json: bool, quiet: bool) -> None: ...


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="files and/or directories")
    ap.add_argument("-n", "--dry-run", action="store_true", help="report, write nothing")
    ap.add_argument("-f", "--force", action="store_true", help="overwrite files we didn't create")
    ap.add_argument("--json", action="store_true", help="print the report as JSON (for agents)")
    ap.add_argument("-q", "--quiet", action="store_true", help="print only the summary")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    results = [process(item, args) for item in discover(args.inputs)]
    print_report(results, args.json, args.quiet)          # results → stdout
    return 2 if any(r["status"] == "error" for r in results) else 0


if __name__ == "__main__":                 # 5. no work at import time
    sys.exit(main())
