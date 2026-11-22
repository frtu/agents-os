"""Tests for resolve_output and arch_lib's Output utils. Run: ./architecture-reverse-engineering.sh --test"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import arch_lib as lib
import resolve_output


class ResolveOutputTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.repo = self.root / "code" / "orders-service"
        self.repo.mkdir(parents=True)
        self.cwd = self.root / "brain"
        self.cwd.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def run_main(self, *argv: str) -> tuple[int, dict]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = resolve_output.main(list(argv))
        return code, (json.loads(out.getvalue()) if out.getvalue().strip() else {})

    def test_project_name_from_folder(self):
        self.assertEqual(lib.project_name(str(self.repo) + "/"), "orders-service")

    def test_no_vault_goes_to_repo_docs(self):
        doc, location = lib.output_path(self.repo, self.cwd)
        self.assertEqual((doc, location),
                         (self.repo / "docs" / "architecture-orders-service.md", "project"))

    def test_vault_raw_goes_to_components(self):
        (self.cwd / "vault" / "raw").mkdir(parents=True)
        doc, location = lib.output_path(self.repo, self.cwd)
        self.assertEqual(
            (doc, location),
            (self.cwd / "vault" / "raw" / "components" / "architecture-orders-service.md",
             "vault"))

    def test_cli_reports_exists_and_legacy(self):
        code, res = self.run_main(str(self.repo), "--cwd", str(self.cwd), "--json")
        self.assertEqual((code, res["exists"], res["legacy"], res["location"]),
                         (0, False, None, "project"))
        (self.repo / "docs" / "architecture").mkdir(parents=True)
        (self.repo / lib.LEGACY_OUTPUT).write_text("# old\n", encoding="utf-8")
        (self.repo / "docs" / "architecture-orders-service.md").write_text("# x\n",
                                                                           encoding="utf-8")
        _, res = self.run_main(str(self.repo), "--cwd", str(self.cwd), "--json")
        self.assertTrue(res["exists"])
        self.assertEqual(res["legacy"], str(self.repo / lib.LEGACY_OUTPUT))

    def test_writes_nothing(self):
        (self.cwd / "vault" / "raw").mkdir(parents=True)
        self.run_main(str(self.repo), "--cwd", str(self.cwd), "--json")
        self.assertFalse((self.cwd / "vault" / "raw" / "components").exists())
        self.assertFalse((self.repo / "docs").exists())

    def test_missing_repo_is_exit_2(self):
        code, _ = self.run_main(str(self.root / "nope"), "--json")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
