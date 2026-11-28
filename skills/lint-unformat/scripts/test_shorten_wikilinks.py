#!/usr/bin/env python3
"""
Unit tests for shorten_wikilinks.py.
run: python3 -m unittest discover -s scripts -p 'test_*.py'
"""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import shorten_wikilinks as sw

LONG = "Workspaces/x/vault/wiki/concepts/context/technologies/ontology"


class TestShortTarget(unittest.TestCase):
    def test_path_to_slug(self):
        self.assertEqual(sw.short_target("a/b/slug"), "slug")

    def test_md_suffix_dropped(self):
        self.assertEqual(sw.short_target("a/b/slug.md"), "slug")
        self.assertEqual(sw.short_target("slug.md"), "slug")

    def test_already_short(self):
        self.assertIsNone(sw.short_target("slug"))

    def test_non_note_files_skipped(self):
        self.assertIsNone(sw.short_target("assets/pic.png"))
        self.assertIsNone(sw.short_target("docs/report.pdf"))


class TestShortenLine(unittest.TestCase):
    def test_alias_pipe(self):
        new, ev = sw.shorten_line(f"see [[{LONG}|Ontology]].", {})
        self.assertEqual(new, "see [[ontology|Ontology]].")
        self.assertEqual(ev[0][0], "shortened")

    def test_escaped_pipe_in_table(self):
        new, _ = sw.shorten_line(f"| [[{LONG}\\|Ontology]] | x |", {})
        self.assertEqual(new, "| [[ontology\\|Ontology]] | x |")

    def test_bare_link_and_anchor_and_embed(self):
        self.assertEqual(sw.shorten_line("[[a/b/slug]]", {})[0], "[[slug]]")
        self.assertEqual(sw.shorten_line("[[a/b/slug#Head|S]]", {})[0], "[[slug#Head|S]]")
        self.assertEqual(sw.shorten_line("![[a/b/slug]]", {})[0], "![[slug]]")

    def test_ambiguous_left_alone(self):
        line = "[[a/b/slug|S]]"
        new, ev = sw.shorten_line(line, {"slug": 2})
        self.assertEqual(new, line)
        self.assertEqual(ev, [("ambiguous", line)])

    def test_short_links_and_inline_code_untouched(self):
        line = "[[slug|S]] and `[[a/b/slug]]`"
        self.assertEqual(sw.shorten_line(line, {})[0], line)


class TestShortenText(unittest.TestCase):
    def test_fenced_code_untouched(self):
        text = "```\n[[a/b/slug]]\n```\n[[a/b/slug]]\n"
        new, ev = sw.shorten_text(text, {})
        self.assertEqual(new, "```\n[[a/b/slug]]\n```\n[[slug]]\n")
        self.assertEqual(len(ev), 1)


class TestMain(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "wiki" / "c").mkdir(parents=True)
        (self.root / "wiki" / "c" / "ontology.md").write_text("# O\n", encoding="utf-8")
        self.page = self.root / "wiki" / "page.md"
        self.page.write_text(f"[[{LONG}|Ontology]]\n", encoding="utf-8")
        (self.root / "wiki" / "raw").mkdir()
        self.raw = self.root / "wiki" / "raw" / "src.md"
        self.raw.write_text(f"[[{LONG}]]\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, *argv):
        with redirect_stdout(io.StringIO()) as out:
            code = sw.main(list(argv))
        return code, out.getvalue()

    def test_rewrites_and_is_idempotent(self):
        code, _ = self.run_main(str(self.root / "wiki"))
        self.assertEqual(code, 0)
        self.assertEqual(self.page.read_text(encoding="utf-8"), "[[ontology|Ontology]]\n")
        _, out = self.run_main(str(self.root / "wiki"))
        self.assertIn("Shortened 0 link(s)", out)

    def test_raw_skipped(self):
        self.run_main(str(self.root / "wiki"))
        self.assertIn(LONG, self.raw.read_text(encoding="utf-8"))

    def test_docs_skipped(self):
        docs = self.root / "wiki" / "docs"
        docs.mkdir()
        rule = docs / "rule.md"
        rule.write_text(f"[[{LONG}]]\n", encoding="utf-8")
        self.run_main(str(self.root / "wiki"))
        self.assertIn(LONG, rule.read_text(encoding="utf-8"))
        self.run_main(str(rule))  # also when named explicitly
        self.assertIn(LONG, rule.read_text(encoding="utf-8"))

    def test_dry_run_writes_nothing(self):
        _, out = self.run_main(str(self.root / "wiki"), "--dry-run")
        self.assertIn("Would shorten 1", out)
        self.assertIn(LONG, self.page.read_text(encoding="utf-8"))

    def test_collision_in_extra_vault_is_ambiguous(self):
        other = self.root / "other"
        other.mkdir()
        (other / "ontology.md").write_text("x\n", encoding="utf-8")
        _, out = self.run_main(str(self.root / "wiki"), "--vault", str(other))
        self.assertIn("1 ambiguous", out)
        self.assertIn(LONG, self.page.read_text(encoding="utf-8"))

    def test_missing_path(self):
        with redirect_stdout(io.StringIO()):
            import contextlib
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(sw.main([str(self.root / "nope")]), 2)


if __name__ == "__main__":
    unittest.main()
