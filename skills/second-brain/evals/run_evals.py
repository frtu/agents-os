"""Evals for second-brain's scripted modes, end-to-end through the entry point, offline.

Each E-number pins one case in cases/. Fixtures are synthetic temp-dir
workspaces (scripts/_fixture.py); no network, no real data.
Exit 0 when every eval passes, 1 otherwise.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENTRY = HERE.parent / "scripts" / "second-brain.sh"
sys.path.insert(0, str(HERE.parent / "scripts"))
from _fixture import make_workspace  # noqa: E402


def sb(*args):
    p = subprocess.run([str(ENTRY), *args, "--json"], capture_output=True, text=True)
    return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else {})


def st(rep):
    return {(r["path"], r["status"]) for r in rep.get("results", [])}


def main():
    ok_all = []

    def check(name, ok, note=""):
        ok_all.append(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {note}")

    with tempfile.TemporaryDirectory() as d:
        ws = make_workspace(d)
        hand = (ws / "vault/wiki/product/tools/README.md").read_text()
        # E1 a-refresh-indexes-areas-and-projects
        code, rep = sb("refresh-readmes", "--workspace", str(ws))
        readme = (ws / "README.md").read_text()
        check("E1 a-refresh-indexes-areas-and-projects",
              code == 0 and ("vault/wiki/product/entities/README.md", "written") in st(rep)
              and ("vault/wiki/projects/product-greenhouse/README.md", "written") in st(rep)
              and "## Product area" in readme and "## Projects" in readme
              and readme.index("## Projects") < readme.index("## Dependencies"))
        # E2 b-hand-written-readme-kept
        check("E2 b-hand-written-readme-kept",
              (ws / "vault/wiki/product/tools/README.md").read_text() == hand
              and ("vault/wiki/product/tools/README.md", "skipped-exists") in st(rep)
              and "vault/wiki/product/tools/README.md" in readme)
        # E3 c-docs-blocks-in-every-schema-and-architecture-file
        docs = ws / "vault/docs"
        blocks = {f.name: f.read_text().count("second-brain:readme-index:start") for f in docs.iterdir()}
        check("E3 c-docs-blocks-in-every-schema-and-architecture-file",
              blocks == {"wiki-schema.md": 1, "wiki-schema-extension.md": 1, "wiki-architecture.md": 1,
                         "wiki-architecture-extension.md": 1, "other.md": 0}, str(blocks))
        # E4 d-refresh-idempotent
        code, rep2 = sb("refresh-readmes", "--workspace", str(ws))
        changed = {s for _, s in st(rep2)} & {"written", "refreshed", "sections-updated", "block-updated"}
        check("E4 d-refresh-idempotent", code == 0 and not changed, str(changed))

    with tempfile.TemporaryDirectory() as d:
        # E5 e-scaffold-workspace
        code, rep = sb("scaffold-workspace", "--root", d, "--name", "garden-club", "--theme", "community gardening")
        ws = Path(d) / "garden-club"
        check("E5 e-scaffold-workspace",
              code == 0 and (ws / "bootstrap.sh").exists() and (ws / "vault/wiki/projects").is_dir()
              and (ws / "vault/docs/wiki-architecture-extension.md").exists()
              and not (ws / "README.md").exists())
        # E6 f-scaffold-refuses-existing
        code, rep = sb("scaffold-workspace", "--root", d, "--name", "garden-club", "--theme", "x")
        check("E6 f-scaffold-refuses-existing", code == 1 and rep["items"][0]["status"] == "exists")
        # E7 g-new-workspace-then-refresh-needs-readme
        code, rep = sb("refresh-readmes", "--workspace", str(ws), "--dry-run")
        check("E7 g-new-workspace-then-refresh-needs-readme",
              code == 1 and ("README.md", "missing-readme") in st(rep))

    print(f"{sum(ok_all)}/{len(ok_all)} passed")
    return 0 if all(ok_all) else 1


if __name__ == "__main__":
    sys.exit(main())
