import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import readme_lib as rl
import refresh_readmes
from _fixture import TempWorkspace


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = refresh_readmes.main([*argv, "--json"])
    return code, json.loads(out.getvalue()) if out.getvalue().strip() else {}


def statuses(report):
    return {(r["path"], r["status"]) for r in report["results"]}


class RefreshTest(unittest.TestCase):
    def test_first_run_writes_and_indexes(self):
        with TempWorkspace() as t:
            code, rep = run("--workspace", str(t.ws))
            self.assertEqual(code, 0)
            s = statuses(rep)
            self.assertIn(("vault/wiki/product/entities/README.md", "written"), s)
            self.assertIn(("vault/wiki/product/persona/README.md", "skipped-empty"), s)
            self.assertIn(("vault/wiki/product/tools/README.md", "skipped-exists"), s)
            self.assertIn(("README.md", "sections-updated"), s)
            self.assertIn(("vault/docs/wiki-schema-extension.md", "block-updated"), s)
            self.assertNotIn("vault/docs/other.md", {p for p, _ in s})
            readme = (t.ws / "README.md").read_text()
            self.assertIn("## Product area", readme)
            self.assertIn("[README](vault/wiki/projects/initiative-dark-mode/README.md)", readme)
            self.assertIn("[README](vault/wiki/product/tools/README.md)", readme)
            self.assertLess(readme.index("## Projects"), readme.index("## Dependencies"))
            self.assertEqual((t.ws / "vault/wiki/product/tools/README.md").read_text(),
                             "# Tools\n\nHand-written index of the shed.\n")
            arch = (t.ws / "vault/docs/wiki-architecture.md").read_text()
            self.assertIn("`wiki/product/entities/`", arch)
            self.assertIn("(../wiki/product/entities/README.md)", arch)
            schema = (t.ws / "vault/docs/wiki-schema.md").read_text()
            self.assertIn("## README index convention", schema)

    def test_second_run_is_noop(self):
        with TempWorkspace() as t:
            run("--workspace", str(t.ws))
            code, rep = run("--workspace", str(t.ws))
            self.assertEqual(code, 0)
            changed = {st for _, st in statuses(rep)} & {"written", "refreshed", "sections-updated", "block-updated"}
            self.assertEqual(changed, set())

    def test_intro_kept_and_new_page_refreshed(self):
        with TempWorkspace() as t:
            intros = t.root / "intros.json"
            intros.write_text(json.dumps({"product/entities": {"title": "Garden Entities", "intro": "The things a garden club tracks."}}))
            run("--workspace", str(t.ws), "--intros", str(intros))
            (t.ws / "vault/wiki/product/entities/tool-shed.md").write_text("# Tool Shed\n\nWhere tools live, locked at night.\n")
            code, rep = run("--workspace", str(t.ws))
            self.assertIn(("vault/wiki/product/entities/README.md", "refreshed"), statuses(rep))
            text = (t.ws / "vault/wiki/product/entities/README.md").read_text()
            self.assertIn("# Garden Entities", text)
            self.assertIn("The things a garden club tracks.", text)
            self.assertIn("[[tool-shed\\|Tool Shed]]", text)
            self.assertIn("The things a garden club tracks.", (t.ws / "README.md").read_text())

    def test_needs_intro_reported(self):
        with TempWorkspace() as t:
            _, rep = run("--workspace", str(t.ws))
            self.assertIn(("vault/wiki/product/entities/README.md", "needs-intro"), statuses(rep))

    def test_dry_run_writes_nothing(self):
        with TempWorkspace() as t:
            before = {p: p.read_bytes() for p in t.ws.rglob("*") if p.is_file()}
            code, rep = run("--workspace", str(t.ws), "--dry-run")
            self.assertEqual(code, 0)
            after = {p: p.read_bytes() for p in t.ws.rglob("*") if p.is_file()}
            self.assertEqual(before, after)
            self.assertIn(("vault/wiki/product/entities/README.md", "written"), statuses(rep))

    def test_missing_readme_exit_1(self):
        with TempWorkspace() as t:
            (t.ws / "README.md").unlink()
            code, rep = run("--workspace", str(t.ws))
            self.assertEqual(code, 1)
            self.assertIn(("README.md", "missing-readme"), statuses(rep))

    def test_root_discovers_workspaces(self):
        with TempWorkspace() as t:
            (t.root / "empty-folder").mkdir()
            code, rep = run("--root", str(t.root))
            self.assertEqual(code, 0)
            self.assertEqual({r["workspace"] for r in rep["results"]}, {"garden-club"})

    def test_no_args_exit_2(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(refresh_readmes.main([]), 2)


if __name__ == "__main__":
    unittest.main()
