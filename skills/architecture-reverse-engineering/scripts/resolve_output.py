#!/usr/bin/env python3
"""
resolve_output — say where the component-diagram document goes (read-only, writes nothing).

The project name is the repo folder's name (`~/code/orders-service/` -> `orders-service`).
  vault    `{cwd}/vault/raw/` exists -> `{cwd}/vault/raw/components/architecture-{name}.md`
  project  otherwise                -> `{repo}/docs/architecture-{name}.md`
The writer creates the parent folder (`components/` or `docs/`) if it is missing.

    python3 resolve_output.py <repo> [--cwd DIR] [--json]

Output fields: project, repo, doc, location (vault | project), exists (the doc is already
there: refresh it), legacy (path of an older `docs/architecture/component-diagram.md`
in the repo, or null).

Exit code: 0 = resolved, 2 = bad arguments or the repo is not a directory.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import arch_lib as lib


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", help="repository root (its folder name is the project name)")
    ap.add_argument("--cwd", default=".",
                    help="folder that may contain vault/raw/ (default: current directory)")
    ap.add_argument("--json", action="store_true", help="print the result as JSON (for agents)")
    return ap.parse_args(argv)


def resolve(repo: Path, cwd: Path) -> dict:
    """Return the output fields for one repo."""
    doc, location = lib.output_path(repo, cwd)
    legacy = repo / lib.LEGACY_OUTPUT
    return {"project": lib.project_name(repo), "repo": str(repo), "doc": str(doc),
            "location": location, "exists": doc.is_file(),
            "legacy": str(legacy) if legacy.is_file() and legacy != doc else None}


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    repo = Path(args.repo).expanduser().resolve()
    if not repo.is_dir():
        print(f"error: repo is not a directory: {args.repo}", file=sys.stderr)
        return 2
    result = resolve(repo, Path(args.cwd))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        state = "refresh" if result["exists"] else "new"
        print(f"{result['doc']} ({result['location']}, {state}, project: {result['project']})")
        if result["legacy"]:
            print(f"legacy: {result['legacy']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
