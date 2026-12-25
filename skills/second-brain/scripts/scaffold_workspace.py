"""Scaffold a new second-brain workspace: {root}/{name}/ with

  bootstrap.sh        from references/templates/workspace-bootstrap.sh (executable)
  skills/ sessions/   empty folders (skills get linked by bootstrap.sh)
  vault/              created by scripts/onboarding.sh (raw/, wiki/, output/, portal, log)
  vault/docs/         wiki-schema.md + wiki-architecture.md copied from references/,
                      plus wiki-schema-extension.md + wiki-architecture-extension.md
                      rendered from references/templates/docs-extension.md

The workspace README.md, the agent config and the domain adaptation of the docs
are written by the agent afterwards (judgement); this script never writes them.

Inputs
  --root DIR      folder that holds the workspaces (created if missing)
  --name NAME     workspace folder name, kebab-case (e.g. garden-club)
  --theme TEXT    one-line theme, written into the extension docs
  --dry-run       report what would be created, write nothing
  --json          machine-readable report on stdout

Item statuses: created | would-create | exists | error
Exit codes: 0 created (or dry run)   1 the workspace already exists / a step failed   2 bad arguments
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readme_lib as rl  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--root", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--theme", required=True)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--json", action="store_true")
    return p.parse_args(argv)


def plan(ws):
    """Ordered (relative path, kind) the scaffold creates."""
    return [("bootstrap.sh", "file"), ("skills/", "dir"), ("sessions/", "dir"),
            ("vault/", "onboarding"),
            ("vault/docs/wiki-schema.md", "file"), ("vault/docs/wiki-architecture.md", "file"),
            ("vault/docs/wiki-schema-extension.md", "file"),
            ("vault/docs/wiki-architecture-extension.md", "file")]


def extension_doc(base_doc, title, name, theme):
    return rl.fill(rl.load_template("docs-extension.md"), {
        "DOC_TITLE": title, "WORKSPACE": name, "BASE_DOC": base_doc, "THEME": theme})


def create(ws, name, theme):
    ws.mkdir(parents=True)
    boot = ws / "bootstrap.sh"
    shutil.copyfile(SKILL_DIR / "references" / "templates" / "workspace-bootstrap.sh", boot)
    boot.chmod(0o755)
    (ws / "skills").mkdir()
    (ws / "sessions").mkdir()
    vault = ws / "vault"
    vault.mkdir()
    subprocess.run(["bash", str(SKILL_DIR / "scripts" / "onboarding.sh"), str(vault)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    docs = vault / "docs"
    docs.mkdir(exist_ok=True)
    for doc in ("wiki-schema.md", "wiki-architecture.md"):
        shutil.copyfile(SKILL_DIR / "references" / doc, docs / doc)
    (docs / "wiki-schema-extension.md").write_text(
        extension_doc("wiki-schema.md", "Wiki Schema", name, theme), encoding="utf-8")
    (docs / "wiki-architecture-extension.md").write_text(
        extension_doc("wiki-architecture.md", "Wiki Architecture", name, theme), encoding="utf-8")


def main(argv=None):
    args = parse_args(argv)
    if not NAME_RE.match(args.name):
        print(f"error: name must be kebab-case: {args.name!r}", file=sys.stderr)
        return 2
    ws = Path(args.root).expanduser() / args.name
    items = [{"path": f"{args.name}/{p}", "kind": k} for p, k in plan(ws)]
    code = 0
    if ws.exists() and any(ws.iterdir()):
        items = [{"path": f"{args.name}/", "kind": "dir", "status": "exists"}]
        code = 1
    elif args.dry_run:
        for i in items:
            i["status"] = "would-create"
    else:
        try:
            if ws.exists():
                ws.rmdir()  # empty folder: recreate cleanly
            create(ws, args.name, args.theme)
            for i in items:
                i["status"] = "created"
        except Exception as e:
            items.append({"path": f"{args.name}/", "kind": "dir", "status": "error",
                          "error": str(e)})
            code = 1
    report = {"workspace": str(ws), "name": args.name, "dry_run": args.dry_run, "items": items}
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for i in items:
            print(f"{i['status']:<13} {i['path']}")
    return code


if __name__ == "__main__":
    sys.exit(main())
