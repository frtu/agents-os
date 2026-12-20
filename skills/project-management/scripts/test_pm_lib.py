"""Tests for pm_lib and scaffold_pm (stdlib unittest, synthetic fixtures).

Run: ./project-management.sh --test
"""
from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pm_lib as lib
import scaffold_pm as orch


class TempVaultTestCase(unittest.TestCase):
    """Base: a temp vault with a notes dir."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self._tmp.name)
        self.notes = self.vault / "projects"
        self.notes.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()


class TestProjectPage(unittest.TestCase):
    def test_page_has_full_schema_frontmatter(self):
        text = lib.project_page("Plan a Garden")
        for key in lib.SCHEMA:
            self.assertIn(f"{key}:", text)
        self.assertIn("# Plan a Garden", text)

    def test_page_embed_points_at_base_view(self):
        text = lib.project_page("Plan a Garden", base_name="pm", embed_view="Project Embed")
        self.assertIn("!pm.base#Project Embed", text)

    def test_safe_name_strips_forbidden_chars(self):
        self.assertEqual(lib._safe_name('a/b:c*"d"?<e>|f#g'), "abcdefg")
        self.assertEqual(lib._safe_name("  spaced   out  "), "spaced out")


class TestBaseYaml(unittest.TestCase):
    def test_base_has_kind_filter_and_embed_view(self):
        text = lib.base_yaml("pm", "projects")
        self.assertIn("kind.contains", text)
        self.assertIn("project.contains", text)
        self.assertIn("pm Embed", text)

    def test_validation_flags_folder_scoping(self):
        bad = lib.base_yaml("pm", "projects").replace("kind.contains", "x.contains")
        bad = bad.replace("project.contains", "nothing.contains") + "\nfolders: [a]"
        problems = lib.validate_base(bad)
        self.assertTrue(any("no kind filter" in p for p in problems))
        self.assertTrue(any("folder scoping" in p for p in problems))


class TestScanAndValidate(TempVaultTestCase):
    def test_scan_finds_kind_notes_only(self):
        (self.notes / "Kinded Note.md").write_text("---\nkind: project\n---\nbody", encoding="utf-8")
        (self.notes / "Plain Note.md").write_text("---\ntags: []\n---\nbody", encoding="utf-8")
        (self.notes / "No Frontmatter.md").write_text("just text", encoding="utf-8")
        found = lib.scan_vault(self.notes)
        self.assertEqual([p.name for p in found], ["Kinded Note.md"])

    def test_validate_page_missing_frontmatter(self):
        self.assertEqual(lib.validate_page("no frontmatter"), ["no frontmatter: the note will never appear in the dashboard"])
        ok = lib.project_page("Anything")
        self.assertEqual(lib.validate_page(ok), [])


class TestOrchestrator(TempVaultTestCase):
    def run_main(self, *argv):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = orch.main(list(argv))
        return code, out.getvalue()

    def test_scaffold_creates_base_and_pages(self):
        code, out = self.run_main("Plan a Garden", "Paint a Fence",
                                  "--vault", str(self.vault), "--notes-dir", "projects",
                                  "--base-name", "pm", "--json")
        self.assertEqual(code, 0)
        report = json.loads(out)
        statuses = [r["status"] for r in report["results"]]
        self.assertIn("base-written", statuses)
        self.assertEqual(statuses.count("written"), 2)
        self.assertTrue((self.notes / "pm.base").exists())
        self.assertTrue((self.notes / "Plan a Garden.md").exists())
        self.assertTrue((self.notes / "Paint a Fence.md").exists())

    def test_second_run_skips_without_force(self):
        self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        before = (self.notes / "Plan a Garden.md").read_text(encoding="utf-8")
        code, out = self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        report = json.loads(out)
        page = next(r for r in report["results"] if r.get("name") == "Plan a Garden")
        self.assertEqual(page["status"], "skipped-exists")
        self.assertEqual((self.notes / "Plan a Garden.md").read_text(encoding="utf-8"), before)

    def test_force_rewrites(self):
        self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        code, out = self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--force", "--json")
        page = next(r for r in json.loads(out)["results"] if r.get("name") == "Plan a Garden")
        self.assertEqual(page["status"], "written")

    def test_dry_run_writes_nothing(self):
        code, out = self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--dry-run", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(list(self.notes.glob("*.md")), [])
        self.assertEqual(list(self.notes.glob("*.base")), [])

    def test_error_on_empty_name(self):
        code, out = self.run_main('  ///  ', "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        self.assertEqual(code, 1)
        report = json.loads(out)
        self.assertTrue(any(r["status"] == "error" for r in report["results"]))

    def test_vault_scan_counts_kind_notes(self):
        self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        code, out = self.run_main("Plan a Garden", "--vault", str(self.vault), "--notes-dir", "projects", "--json")
        scan = next(r for r in json.loads(out)["results"] if r["name"] == "vault-scan")
        self.assertEqual(scan["kind_notes"], 1)


if __name__ == "__main__":
    unittest.main()
