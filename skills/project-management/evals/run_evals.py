"""Evals for project-management: end-to-end through the entry point, offline.

Each E-number pins one case in cases/. Fixtures are synthetic temp-dir
vaults; no network, no real data.
Exit 0 when every eval passes, 1 otherwise.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ENTRY = Path(__file__).resolve().parent.parent / "scripts" / "project-management.sh"


def run(*args, vault=None):
    """Run the entry point on a synthetic vault; return (code, report, files).

    Pass vault= to reuse a vault across calls (E2's rerun behaviour);
    otherwise a fresh temp-dir vault is created. files maps vault-relative
    paths to their content, read before the temp dir is cleaned up.
    """
    tmp = None
    if vault is None:
        tmp = tempfile.TemporaryDirectory()
        vault = Path(tmp.name) / "vault"
        (vault / "wiki" / "projects").mkdir(parents=True)
    try:
        env = {**os.environ}
        p = subprocess.run([str(ENTRY), *args, "--vault", str(vault),
                            "--notes-dir", "wiki/projects", "--json"],
                           capture_output=True, text=True, env=env, cwd=vault)
        report = json.loads(p.stdout) if p.stdout.strip() else {"results": []}
        files = {}
        for f in (vault / "wiki" / "projects").rglob("*"):
            if f.is_file():
                files[f.relative_to(vault).as_posix()] = f.read_text(encoding="utf-8")
        return p.returncode, report, files
    finally:
        if tmp is not None:
            tmp.cleanup()


def main():
    results = []

    def check(name, ok, note=""):
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {note}")

    # E1 a-create-project-pages-and-dashboard
    code, report, files = run("Plan a Garden", "Paint a Fence")
    statuses = [r["status"] for r in report["results"]]
    page_text = files.get("wiki/projects/Plan a Garden.md", "")
    base_text = files.get("wiki/projects/project management.base", "")
    check("E1 a-create-project-pages-and-dashboard",
          code == 0 and statuses.count("written") == 2 and "base-written" in statuses
          and "kind: project" in page_text and "kind.contains" in base_text
          and "project.contains" in base_text,
          f"statuses={statuses}")

    tmp = tempfile.TemporaryDirectory()
    try:
        vault = Path(tmp.name) / "vault"
        (vault / "wiki" / "projects").mkdir(parents=True)

        # E2 b-idempotent-rerun-skip — second run in the SAME vault skips
        run("Plan a Garden", vault=vault)
        code2, report2, _ = run("Plan a Garden", vault=vault)
        statuses2 = [r["status"] for r in report2["results"]]
        check("E2 b-idempotent-rerun-skip",
              code2 == 0 and "skipped-exists" in statuses2 and "base-exists" in statuses2,
              f"statuses={statuses2}")
    finally:
        tmp.cleanup()

    # E3 c-dry-run-writes-nothing
    code3, report3, files3 = run("Plan a Garden", "--dry-run")
    check("E3 c-dry-run-writes-nothing",
          code3 == 0 and files3 == {},
          f"files={list(files3)}")

    # E4 d-invalid-name-errors
    code4, report4, _ = run("///")
    check("E4 d-invalid-name-errors",
          code4 == 1 and any(r["status"] == "error" for r in report4["results"]),
          "")

    print(f"\n{sum(results)}/{len(results)} evals passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
