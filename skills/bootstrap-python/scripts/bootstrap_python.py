#!/usr/bin/env python3
"""
bootstrap_python — orchestrator: render the project template tree into a target folder.

Renders <skill>/references/templates/project/ into TARGET: pyproject.toml (uv + hatchling),
the application package, a pytest smoke test, .gitignore, .env.example, AGENTS.md (+ CLAUDE.md
importing it), README.md and a Spec-Kit layout (memory/constitution.md, specs/README.md,
specs/_templates/, specs/001-<name>/spec.md). With --api (default) the package is a FastAPI
service exposing Swagger UI at /api; --no-api renders a plain CLI. Optionally runs `uv sync` +
the tests (--verify).

    python3 bootstrap_python.py <target> [--name NAME] [--package PKG] [--description TEXT]
                                [--python 3.13] [--api|--no-api] [--port 8000]
                                [--docker-path DIR] [--dry-run] [--force] [--verify] [--json]

Template rules:
    {{PROJECT_NAME}} {{PACKAGE}} {{TITLE}} {{DESCRIPTION}} {{PYTHON_VERSION}} {{DATE}}
    {{DOCKER_PATH}} {{PORT}} are replaced in file contents. Lines between {{#API}} and {{/API}}
    are kept only with --api, between {{^API}} and {{/API}} only with --no-api; a template whose
    sections leave it empty is not written. In paths: `dot-x` -> `.x`, `__PACKAGE__` -> package,
    `__PROJECT__` -> project name. An unknown {{NAME}} fails the run (nothing is written).

Status per file:
    written            new file created
    would-write        --dry-run: would be created (or overwritten with --force)
    skipped-identical  file exists with the same content
    skipped-exists     file exists with different content (use --force to overwrite)
    overwritten        file existed and was replaced (--force)

Exit code: 0 = OK, 1 = some files skipped-exists or --verify failed, 2 = bad arguments/template.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

import bootstrap_lib as lib

SCRIPTS_DIR = Path(__file__).resolve().parent
TEMPLATE_ROOT = SCRIPTS_DIR.parent / "references" / "templates" / "project"
DEFAULT_PYTHON = "3.13"
DEFAULT_DESCRIPTION = "TODO: one-line description"
DEFAULT_PORT = 8000
FLAGS = ("API",)  # conditional template sections; value "true" / "false" in the report


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="project folder to create or fill (created if missing)")
    ap.add_argument("--name", help="kebab-case project name (default: target folder name)")
    ap.add_argument("--package", default="app",
                    help="import package name (default: app; use 'auto' for name with _)")
    ap.add_argument("--description", default=DEFAULT_DESCRIPTION,
                    help=f"one-line description (default: {DEFAULT_DESCRIPTION!r})")
    ap.add_argument("--docker-path", default="",
                    help="docker compose folder start.sh starts/stops with the app, "
                         "written to .env.example as DOCKER_PATH (default: none)")
    ap.add_argument("--api", action=argparse.BooleanOptionalAction, default=True,
                    help="HTTP service with FastAPI + Swagger UI at /api (default); "
                         "--no-api for a plain CLI")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT,
                    help=f"default HTTP port, APP_PORT in .env.example (default: {DEFAULT_PORT})")
    ap.add_argument("--python", default=DEFAULT_PYTHON,
                    help=f"minimum Python version (default: {DEFAULT_PYTHON})")
    ap.add_argument("--date", default=dt.date.today().isoformat(),
                    help="date stamped into the first spec (default: today)")
    ap.add_argument("--templates", type=Path, default=TEMPLATE_ROOT,
                    help="template tree to render (default: the skill's references/templates/project)")
    ap.add_argument("-n", "--dry-run", action="store_true", help="report, write nothing")
    ap.add_argument("-f", "--force", action="store_true",
                    help="overwrite existing files whose content differs (default: skip them)")
    ap.add_argument("--verify", action="store_true",
                    help="after writing, run `uv sync --extra dev` and `uv run --extra dev pytest`")
    ap.add_argument("--json", action="store_true", help="print the report as JSON (for agents)")
    return ap.parse_args(argv)


# --------------------------------------------------------------------------- #
# Steps
# --------------------------------------------------------------------------- #

def build_values(args: argparse.Namespace, target: Path) -> dict[str, str]:
    """Resolve placeholder values from args; raise ValueError on invalid names."""
    name = lib.validate_project_name(args.name or target.name)
    if not 1 <= args.port <= 65535:
        raise ValueError(f"port must be 1-65535, got {args.port}")
    package = lib.package_from_name(name) if args.package == "auto" else args.package
    return {
        "PROJECT_NAME": name,
        "PACKAGE": lib.validate_package(package),
        "TITLE": lib.title_from_name(name),
        "DESCRIPTION": args.description,
        "PYTHON_VERSION": args.python,
        "DATE": args.date,
        "DOCKER_PATH": args.docker_path,
        # .env.example line for the stack's web UI port; empty DOCKER_PATH → commented out.
        "DOCKER_UI_PORT_LINE": (
            "DOCKER_UI_PORT=8080" if args.docker_path else "# DOCKER_UI_PORT=8080"
        ),
        "PORT": str(args.port),
        "API": "true" if args.api else "false",
    }


def flags_from(values: dict[str, str]) -> dict[str, bool]:
    """Conditional-section flags from the resolved values."""
    return {name: values[name] == "true" for name in FLAGS}


def plan(templates: Path, values: dict[str, str]) -> list[tuple[Path, str, bool]]:
    """Render every template in memory: [(output relative path, text, executable)].

    A template with the owner-execute bit (e.g. start.sh) renders as an executable file; one
    that renders empty from its sections (all of it inside a disabled one, e.g. api.py with --no-api) is
    left out. Raises on bad templates.
    """
    out = []
    flags = flags_from(values)
    for rel in lib.list_templates(templates):
        src = templates / rel
        raw = src.read_text(encoding="utf-8")
        text = lib.render_text(raw, values, flags)
        if lib.find_sections(raw) and not text.strip():
            continue  # wholly conditional and disabled (an intentionally empty file is kept)
        executable = bool(src.stat().st_mode & 0o100)
        out.append((lib.map_template_path(rel, values), text, executable))
    return out


def apply(target: Path, rendered: list[tuple[Path, str, bool]], dry_run: bool, force: bool) -> list[dict]:
    """Write rendered files under target, returning one {path, status} per file."""
    results = []
    for rel, text, executable in rendered:
        dest = target / rel
        if dest.exists():
            if dest.read_text(encoding="utf-8") == text:
                status = "skipped-identical"
            elif not force:
                status = "skipped-exists"
            else:
                status = "would-write" if dry_run else "overwritten"
        else:
            status = "would-write" if dry_run else "written"
        if status in ("written", "overwritten"):
            lib.write_atomic(dest, text, executable)
        results.append({"path": rel.as_posix(), "status": status})
    return results


def verify(target: Path) -> dict:
    """Run uv sync + pytest in target; return {ok, step, output}."""
    if shutil.which("uv") is None:
        return {"ok": False, "step": "uv", "output": "uv not found — install from https://docs.astral.sh/uv/"}
    for step, cmd in (("sync", ["uv", "sync", "--extra", "dev"]),
                      ("test", ["uv", "run", "--extra", "dev", "pytest"])):
        proc = subprocess.run(cmd, cwd=target, capture_output=True, text=True, timeout=600)
        if proc.returncode != 0:
            return {"ok": False, "step": step, "output": (proc.stdout + proc.stderr)[-2000:]}
    return {"ok": True, "step": "test", "output": proc.stdout.strip().splitlines()[-1:]}


def print_report(report: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    for r in report["results"]:
        print(f"{r['status']:<18} {r['path']}")
    print("summary: " + ", ".join(f"{k}={v}" for k, v in sorted(report["summary"].items())))
    if "verify" in report:
        v = report["verify"]
        print(f"verify: {'ok' if v['ok'] else 'FAILED at ' + v['step']}")
        if not v["ok"]:
            print(v["output"])


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    target = Path(args.target).expanduser().resolve()
    try:
        values = build_values(args, target)
        rendered = plan(args.templates, values)
    except (ValueError, OSError) as exc:
        print(f"bootstrap-python: {exc}", file=sys.stderr)
        return 2

    results = apply(target, rendered, args.dry_run, args.force)
    summary: dict[str, int] = {}
    for r in results:
        summary[r["status"]] = summary.get(r["status"], 0) + 1
    report = {"target": str(target), "values": values, "summary": summary, "results": results}

    if args.verify and not args.dry_run:
        print("bootstrap-python: running uv sync + pytest", file=sys.stderr)
        report["verify"] = verify(target)

    print_report(report, args.json)
    failed = summary.get("skipped-exists", 0) or not report.get("verify", {"ok": True})["ok"]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
