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
API_ONLY = {"app/api.py", "tests/test_api.py"}
EXPECTED_API = EXPECTED | API_ONLY


def run(argv: list[str]) -> tuple[int, dict]:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        code = bp.main(argv + ["--json"])
    return code, json.loads(out.getvalue()) if out.getvalue() else {}


class ShippedTemplatesTest(unittest.TestCase):
    def test_only_known_placeholders(self):
        known = {"PROJECT_NAME", "PACKAGE", "TITLE", "DESCRIPTION", "PYTHON_VERSION", "DATE",
                 "DOCKER_PATH", "DOCKER_UI_PORT_LINE", "PORT"}
        for rel in lib.list_templates(bp.TEMPLATE_ROOT):
            text = (bp.TEMPLATE_ROOT / rel).read_text(encoding="utf-8")
            self.assertLessEqual(lib.find_placeholders(text), known, rel)
            self.assertLessEqual(lib.find_sections(text), set(bp.FLAGS), rel)

    def test_variables_doc_lists_every_placeholder(self):
        # references/variables.md is the gate the agent resolves before running; keep it complete.
        doc = (bp.TEMPLATE_ROOT.parent.parent / "variables.md").read_text(encoding="utf-8")
        used = set()
        for rel in lib.list_templates(bp.TEMPLATE_ROOT):
            used |= lib.find_placeholders((bp.TEMPLATE_ROOT / rel).read_text(encoding="utf-8"))
        self.assertTrue(used)
        self.assertLessEqual(used, lib.find_placeholders(doc))
        for flag in bp.FLAGS:
            self.assertIn(f"{{{{#{flag}}}}}", doc)


class MainTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.target = Path(self._tmp.name) / "my-tool"

    def tearDown(self):
        self._tmp.cleanup()

    def test_writes_full_tree(self):
        code, report = run([str(self.target), "--date", "2026-01-02"])
        self.assertEqual(code, 0)
        self.assertEqual({r["path"] for r in report["results"]}, EXPECTED_API)
        self.assertEqual(report["summary"], {"written": len(EXPECTED_API)})
        py = (self.target / "pyproject.toml").read_text()
        self.assertIn('name = "my-tool"', py)
        self.assertIn('my-tool = "app.__main__:main"', py)
        self.assertEqual((self.target / "CLAUDE.md").read_text().strip().splitlines()[-1], "@AGENTS.md")
        self.assertIn("2026-01-02", (self.target / "specs/001-my-tool/spec.md").read_text())
        for rel in EXPECTED_API:
            self.assertNotIn("{{", (self.target / rel).read_text(), rel)

    def test_api_exposes_swagger_and_documents_url(self):
        run([str(self.target), "--port", "8123"])
        api = (self.target / "app/api.py").read_text()
        self.assertIn('docs_url=SWAGGER_PATH', api)
        self.assertIn('SWAGGER_PATH = "/api"', api)
        self.assertIn("fastapi", (self.target / "pyproject.toml").read_text())
        self.assertIn("APP_PORT=8123", (self.target / ".env.example").read_text())
        self.assertIn("{base}/api", (self.target / "app/__main__.py").read_text())
        for doc in ("README.md", "AGENTS.md"):
            self.assertIn("http://localhost:8123/api", (self.target / doc).read_text(), doc)
        self.assertIn("/api (Swagger)", (self.target / "docs/architecture-my-tool.md").read_text())
        agents = (self.target / "AGENTS.md").read_text()
        self.assertIn("Adding a feature's routes", agents)
        for rule in ("app/<feature>_api.py", "openapi_examples", "dependency_overrides"):
            self.assertIn(rule, agents)
        self.assertIn("install(app)", api)
        self.assertIn('openapi_tags=', api)

    def test_no_api_is_a_plain_cli(self):
        code, report = run([str(self.target), "--no-api"])
        self.assertEqual(code, 0)
        self.assertEqual({r["path"] for r in report["results"]}, EXPECTED)
        self.assertEqual(report["values"]["API"], "false")
        self.assertIn("dependencies = []", (self.target / "pyproject.toml").read_text())
        for rel in EXPECTED:
            text = (self.target / rel).read_text()
            self.assertNotIn("{{", text, rel)
            self.assertNotIn("Swagger", text, rel)
            self.assertNotIn("APP_PORT", text, rel)

    def test_bad_port_exit_2(self):
        code, _ = run([str(self.target), "--port", "0"])
        self.assertEqual(code, 2)

    def test_constitution_ratifies_spec_first(self):
        run([str(self.target), "--date", "2026-01-02"])
        constitution = (self.target / "memory/constitution.md").read_text()
        self.assertIn("## Principle 1 — Spec-first development", constitution)
        self.assertIn("Ratified: 2026-01-02", constitution)
        self.assertIn("Constitution **Principle 1**", (self.target / "AGENTS.md").read_text())
        self.assertIn("P1 Spec-first", (self.target / "specs/_templates/plan-template.md").read_text())

    def test_status_tracked_in_specs_readme_not_agents(self):
        run([str(self.target)])
        agents = (self.target / "AGENTS.md").read_text()
        self.assertNotIn("Current status", agents)
        self.assertIn("## Implementation status", agents)
        self.assertIn("specs/README.md", agents)
        specs = (self.target / "specs/README.md").read_text()
        self.assertIn("## Features — implementation status", specs)
        self.assertIn("- [ ] **001 — [my-tool](001-my-tool/spec.md)**", specs)
        self.assertIn("Track status in the spec index",
                      (self.target / "memory/constitution.md").read_text())

    def test_start_script_is_executable_and_reads_pyproject(self):
        run([str(self.target)])
        start = self.target / "start.sh"
        self.assertTrue(os.access(start, os.X_OK))
        self.assertFalse(os.access(self.target / "README.md", os.X_OK))
        self.assertIn("[project.scripts]", start.read_text())
        self.assertIn("./start.sh", (self.target / "README.md").read_text())
        self.assertIn("./start.sh", (self.target / "AGENTS.md").read_text())
        ignore = (self.target / ".gitignore").read_text().splitlines()
        self.assertIn(".run/", ignore)  # whole line: git reads a trailing `# …` as pattern text
        self.assertFalse([l for l in ignore if "#" in l and not l.lstrip().startswith("#")])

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
        for flag in ("--api", "--no-api"):
            run([str(self.target), flag, "--force"])
            for rel in ("app/__init__.py", "app/__main__.py", "tests/test_smoke.py",
                        "tests/test_start_script.py") + (("app/api.py", "tests/test_api.py")
                                                          if flag == "--api" else ()):
                compile((self.target / rel).read_text(), f"{flag}:{rel}", "exec")

    def test_dry_run_writes_nothing(self):
        code, report = run([str(self.target), "--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(report["summary"], {"would-write": len(EXPECTED_API)})
        self.assertFalse(self.target.exists())

    def test_rerun_is_noop(self):
        run([str(self.target)])
        code, report = run([str(self.target)])
        self.assertEqual(code, 0)
        self.assertEqual(report["summary"], {"skipped-identical": len(EXPECTED_API)})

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
