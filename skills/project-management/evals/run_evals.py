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


GARDEN = "wiki/projects/initiative-plan-a-garden/initiative-plan-a-garden.md"


def main():
    results = []

    def check(name, ok, note=""):
        results.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {note}")

    # E1 a-create-project-pages-and-dashboard
    code, report, files = run("Plan a Garden", "Paint a Fence")
    statuses = [r["status"] for r in report["results"]]
    page_text = files.get(GARDEN, "")
    base_text = files.get("wiki/projects/project management.base", "")
    embed_text = files.get("wiki/projects/project management embed.base", "")
    check("E1 a-create-project-pages-and-dashboard",
          code == 0 and statuses.count("written") == 2 and "base-written" in statuses
          and "Kind: 0-Project" in page_text and "Kind.contains" in base_text
          and "Project == this.file" in embed_text,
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

    # E5 e-full-hierarchy — initiative > epic > story / bug > task, each placed
    # in its parent's folder per the placement convention
    tmp = tempfile.TemporaryDirectory()
    try:
        vault = Path(tmp.name) / "vault"
        (vault / "wiki" / "projects").mkdir(parents=True)
        codes = [run("Plan a Garden", "--kind", "initiative", vault=vault)[0],
                 run("Raised Beds", "--kind", "epic", "--parent", "Plan a Garden", vault=vault)[0],
                 run("Build the First Bed", "--kind", "story", "--parent", "Raised Beds", vault=vault)[0],
                 run("Bed Leaks Soil", "--kind", "bug", "--parent", "Plan a Garden", vault=vault)[0]]
        code5, _, files5 = run("Buy Planks", "--kind", "task", "--parent", "Build the First Bed", vault=vault)
        task = files5.get("wiki/projects/epic-raised-beds/task-buy-planks.md", "")
        check("E5 e-full-hierarchy",
              codes == [0, 0, 0, 0] and code5 == 0
              and 'Parent: "[[story-build-the-first-bed|Build the First Bed]]"' in task
              and 'Project: "[[initiative-plan-a-garden|Plan a Garden]]"' in task
              and "Kind: 0-Project" in files5.get(GARDEN, "")
              and "wiki/projects/epic-raised-beds/story-build-the-first-bed.md" in files5
              and "wiki/projects/initiative-plan-a-garden/bug-bed-leaks-soil.md" in files5,
              f"codes={codes + [code5]}")

        # E6 f-wrong-parent-refused — a task directly under a project writes nothing
        code6, report6, files6 = run("Stray Task", "--kind", "task", "--parent", "Plan a Garden", vault=vault)
        check("E6 f-wrong-parent-refused",
              code6 == 1 and report6["results"][0]["status"] == "error"
              and "wiki/projects/Stray Task.md" not in files6
              and "task-stray-task" not in " ".join(files6),
              report6["results"][0].get("detail", ""))
    finally:
        tmp.cleanup()

    # E7 g-portfolio-and-product-trackers — sections added once, page text kept
    tmp = tempfile.TemporaryDirectory()
    try:
        vault = Path(tmp.name) / "vault"
        (vault / "wiki" / "projects").mkdir(parents=True)
        workspace, product = vault / "workspace-garden.md", vault / "wiki" / "Seeds.md"
        workspace.write_text("---\nCategory: workspace\n---\n\n# Workspace Garden\n\n"
                             "## Projects\n\n| a |\n", encoding="utf-8")
        product.write_text("# Seeds\n", encoding="utf-8")
        args = ("--portfolio", "workspace-garden.md", "--product", "wiki/Seeds.md")
        first = [r["status"] for r in run(*args, vault=vault)[1]["results"]]
        once = workspace.read_text(encoding="utf-8")
        second = [r["status"] for r in run(*args, vault=vault)[1]["results"]]
        check("E7 g-portfolio-and-product-trackers",
              first.count("tracker-written") == 2 and second.count("tracker-ok") == 2
              and workspace.read_text(encoding="utf-8") == once
              and once.endswith("## Projects\n\n| a |\n") and "#Embedded Projects]]" in once
              and "#Embedded Projects]]" in product.read_text(encoding="utf-8"),
              f"first={first} second={second}")
    finally:
        tmp.cleanup()

    # E8 h-modify-and-soft-delete — properties change, the body and the file stay
    tmp = tempfile.TemporaryDirectory()
    try:
        vault = Path(tmp.name) / "vault"
        (vault / "wiki" / "projects").mkdir(parents=True)
        before = run("Plan a Garden", vault=vault)[2][GARDEN]
        code8, report8, files8 = run("Plan a Garden", "--set", "Status=in progress",
                                     "--set", "Owner=Sam", vault=vault)
        changed = files8[GARDEN]
        code9, report9, files9 = run("Plan a Garden", "--delete", vault=vault)
        gone = files9[GARDEN]
        base = files9["wiki/projects/project management.base"]
        check("E8 h-modify-and-soft-delete",
              code8 == code9 == 0
              and [r["status"] for r in report8["results"] + report9["results"]] == ["modified", "deleted"]
              and "Status: 3-In progress\n" in changed and 'Owner: "Sam"\n' in changed
              and "Deleted" not in changed and "Deleted: true\n" in gone
              and gone.split("---\n", 2)[2] == before.split("---\n", 2)[2]
              and base.count("Deleted != true") == base.count("  - type: ") - 1
              and "Deleted == true" in base, "")
    finally:
        tmp.cleanup()

    # E9 i-owner-on-create — the assignee of the item lands in Owner
    code10, _, files10 = run("Plan a Garden", "--owner", "Alice")
    check("E9 i-owner-on-create",
          code10 == 0 and 'Owner: "Alice"\n' in files10[GARDEN], "")

    # E10 j-owner-links-to-member-page — page from the wiki, label from the parameter
    with tempfile.TemporaryDirectory() as tmp:
        vault = Path(tmp) / "vault"
        (vault / "wiki" / "projects").mkdir(parents=True)
        (vault / "wiki" / "people" / "members").mkdir(parents=True)
        (vault / "wiki" / "people" / "members" / "alice-martin.md").write_text("# Alice\n")
        code11, _, files11 = run("Plan a Garden", "--owner", "Alice Martin", vault=vault)
    check("E10 j-owner-links-to-member-page",
          code11 == 0 and 'Owner: "[[alice-martin|Alice Martin]]"\n'
          in files11[GARDEN], "")

    # E11 k-product-line-on-every-kind — written on the project, taken by its children
    with tempfile.TemporaryDirectory() as tmp:
        vault = Path(tmp) / "vault"
        (vault / "wiki" / "projects").mkdir(parents=True)
        run("Plan a Garden", "--product-line", "Seeds", vault=vault)
        code12, _, files12 = run("Raised Beds", "--kind", "epic", "--parent", "Plan a Garden",
                                 vault=vault)
    notes12 = [t for p, t in files12.items() if p.endswith(".md")]
    check("E11 k-product-line-on-every-kind",
          code12 == 0 and len(notes12) == 2
          and all('Product: ["Seeds"]\n' in t for t in notes12), "")

    # E12 l-project-links-to-workspace-page — so its Embedded Projects view lists it
    with tempfile.TemporaryDirectory() as tmp:
        vault = Path(tmp) / "vault"
        (vault / "wiki" / "projects").mkdir(parents=True)
        (vault / "workspace-garden.md").write_text(
            "---\nCategory: workspace\n---\n\n# Workspace Garden\n", encoding="utf-8")
        code13, _, files13 = run("Plan a Garden", vault=vault)
    check("E12 l-project-links-to-workspace-page",
          code13 == 0 and 'Parent: "[[workspace-garden|Workspace Garden]]"\n' in files13[GARDEN]
          and "Parent == this.file" in files13["wiki/projects/project management embed.base"], "")

    print(f"\n{sum(results)}/{len(results)} evals passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
