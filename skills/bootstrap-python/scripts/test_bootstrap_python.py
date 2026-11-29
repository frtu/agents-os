"""Tests for bootstrap_python. run: python3 -m unittest discover -s scripts -p 'test_*.py'"""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import bootstrap_lib as lib
import bootstrap_python as bp

EXPECTED = {
    "pyproject.toml", ".gitignore", ".env.example", "README.md", "AGENTS.md", "CLAUDE.md",
    "app/__init__.py", "app/__main__.py", "tests/__init__.py", "tests/test_smoke.py",
    "memory/constitution.md", "specs/README.md", "specs/_templates/spec-template.md",
    "specs/_templates/plan-template.md", "specs/_templates/tasks-template.md",
    "specs/001-my-tool/spec.md", "start.sh", "tests/test_start_script.py",
    "docs/architecture-my-tool.md",
}


def run(argv: list[str]) -> tuple[int, dict]:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        code = bp.main(argv + ["--json"])
    return code, json.loads(out.getvalue()) if out.getvalue() else {}


class ShippedTemplatesTest(unittest.TestCase):
    def test_only_known_placeholders(self):
        known = {"PROJECT_NAME", "PACKAGE", "TITLE", "DESCRIPTION", "PYTHON_VERSION", "DATE",
                 "DOCKER_PATH"}
        for rel in lib.list_templates(bp.TEMPLATE_ROOT):
            used = lib.find_placeholders((bp.TEMPLATE_ROOT / rel).read_text(encoding="utf-8"))
            self.assertLessEqual(used, known, rel)

    def test_variables_doc_lists_every_placeholder(self):
        # references/variables.md is the gate the agent resolves before running; keep it complete.
        doc = (bp.TEMPLATE_ROOT.parent.parent / "variables.md").read_text(encoding="utf-8")
        used = set()
        for rel in lib.list_templates(bp.TEMPLATE_ROOT):
            used |= lib.find_placeholders((bp.TEMPLATE_ROOT / rel).read_text(encoding="utf-8"))
        self.assertTrue(used)
        self.assertLessEqual(used, lib.find_placeholders(doc))


class MainTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "my-tool"

    def tearDown(self):
        self._tmp.cleanup()

    def test_writes_full_tree(self):
        code, report = run([str(self.target), "--date", "2026-01-02"])
        self.assertEqual(code, 0)
        self.assertEqual({r["path"] for r in report["results"]}, EXPECTED)
        self.assertEqual(report["summary"], {"written": len(EXPECTED)})
        py = (self.target / "pyproject.toml").read_text()
        self.assertIn('name = "my-tool"', py)
        self.assertIn('my-tool = "app.__main__:main"', py)
        self.assertEqual((self.target / "CLAUDE.md").read_text().strip().splitlines()[-1], "@AGENTS.md")
        self.assertIn("2026-01-02", (self.target / "specs/001-my-tool/spec.md").read_text())
        for rel in EXPECTED:
            self.assertNotIn("{{", (self.target / rel).read_text(), rel)

    def test_constitution_ratifies_spec_first(self):
        run([str(self.target), "--date", "2026-01-02"])
        constitution = (self.target / "memory/constitution.md").read_text()
        self.assertIn("## Principle 1 — Spec-first development", constitution)
        self.assertIn("Ratified: 2026-01-02", constitution)
        self.assertIn("Constitution **Principle 1**", (self.target / "AGENTS.md").read_text())
        self.assertIn("P1 Spec-first", (self.target / "specs/_templates/plan-template.md").read_text())

    def test_start_script_is_executable_and_reads_pyproject(self):
        run([str(self.target)])
        start = self.target / "start.sh"
        self.assertTrue(os.access(start, os.X_OK))
        self.assertFalse(os.access(self.target / "README.md", os.X_OK))
        self.assertIn("[project.scripts]", start.read_text())
        self.assertIn("./start.sh", (self.target / "README.md").read_text())
        self.assertIn("./start.sh", (self.target / "AGENTS.md").read_text())
        self.assertIn(".run/", (self.target / ".gitignore").read_text())

    def test_architecture_doc_skeleton_and_agents_rule(self):
        run([str(self.target), "--date", "2026-01-02"])
        doc = (self.target / "docs/architecture-my-tool.md").read_text()
        for heading in ("## Summary", "## Component diagram", "## Flows in a nutshell",
                        "## Components and evidence", "## Runtime specs",
                        "## Components not defined in this repo"):
            self.assertIn(heading, doc)
        agents = (self.target / "AGENTS.md").read_text()
        self.assertIn("## Architecture doc", agents)
        self.assertIn("docs/architecture-my-tool.md", agents)

    def test_rendered_python_compiles(self):
        run([str(self.target)])
        for rel in ("app/__init__.py", "app/__main__.py", "tests/test_smoke.py"):
            compile((self.target / rel).read_text(), rel, "exec")

    def test_dry_run_writes_nothing(self):
        code, report = run([str(self.target), "--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(report["summary"], {"would-write": len(EXPECTED)})
        self.assertFalse(self.target.exists())

    def test_rerun_is_noop(self):
        run([str(self.target)])
        code, report = run([str(self.target)])
        self.assertEqual(code, 0)
        self.assertEqual(report["summary"], {"skipped-identical": len(EXPECTED)})

    def test_never_overwrites_without_force(self):
        self.target.mkdir()
        (self.target / "README.md").write_text("mine")
        code, report = run([str(self.target)])
        self.assertEqual(code, 1)
        self.assertEqual(report["summary"]["skipped-exists"], 1)
        self.assertEqual((self.target / "README.md").read_text(), "mine")
        code, report = run([str(self.target), "--force"])
        self.assertEqual(code, 0)
        self.assertEqual(report["summary"]["overwritten"], 1)

    def test_package_auto_and_name_override(self):
        code, report = run([str(self.target), "--name", "data-sync", "--package", "auto"])
        self.assertEqual(code, 0)
        self.assertTrue((self.target / "data_sync" / "__main__.py").exists())
        self.assertTrue((self.target / "specs/001-data-sync/spec.md").exists())

    def test_bad_name_exit_2(self):
        code, _ = run([str(Path(self._tmp.name) / "Bad_Name")])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
