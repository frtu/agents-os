#!/usr/bin/env python3
"""Tests for log_sections.py and resolve_files.py (temp git repo + synthetic vault)."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import log_sections  # noqa: E402
import resolve_files  # noqa: E402


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp(prefix="cm5-test-")
        run(["git", "init", "-q"], self.repo)
        run(["git", "config", "user.email", "t@t"], self.repo)
        run(["git", "config", "user.name", "t"], self.repo)
        os.makedirs(os.path.join(self.repo, "wiki", "sources"), exist_ok=True)
        os.makedirs(os.path.join(self.repo, "raw", "docs", "X"), exist_ok=True)
        self.log = os.path.join(self.repo, "wiki", "log.md")
        with open(self.log, "w") as fh:
            fh.write("# log\n\n")

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)

    def commit_all(self, msg="c"):
        run(["git", "add", "-A"], self.repo)
        run(["git", "commit", "-qm", msg], self.repo)

    def write(self, rel, text):
        p = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            fh.write(text)


class TestLogSections(Base):
    def test_parse_and_states(self):
        self.write("wiki/sources/source-a.md", "---\nSource links:\n- raw/docs/X/a.md\n---\n# A")
        self.write("raw/docs/X/a.md", "raw a")
        self.commit_all()
        with open(self.log, "a") as fh:
            fh.write(
                "## [2026-11-29] ingest | Source A\n\nDid things.\n\n"
                "**Change context:**\n```\ningest: source-a\nCreated: wiki/sources/source-a.md\n"
                "Input: raw/docs/X/a.md\n```\n"
            )
        sections = log_sections.parse_sections(self.log, {p for p in []})
        # files_known may be empty here (all_files empty); annotate via git state instead
        annotated = log_sections.annotate(self.repo, log_sections.parse_sections(
            self.log, set(subprocess.run(["git", "ls-files"], cwd=self.repo, capture_output=True, text=True).stdout.splitlines())
        ))
        self.assertEqual(len(annotated), 1)
        s = annotated[0]
        self.assertEqual(s["date"], "2026-11-29")
        self.assertEqual(s["operation"], "ingest")
        self.assertIn("wiki/sources/source-a.md", s["files"]["committed"])
        self.assertIn("raw/docs/X/a.md", s["files"]["committed"])
        self.assertTrue(s["committed"])

    def test_uncommitted_detected(self):
        self.write("raw/docs/X/new.md", "new raw, never committed")
        self.commit_all()  # commit everything else so repo is not empty
        self.write("wiki/sources/source-p.md", "# P")
        with open(self.log, "a") as fh:
            fh.write(
                "## [2026-11-30] ingest | Pending\n\n**Change context:**\n```\n"
                "ingest: pending\nCreated: wiki/sources/source-p.md\nInput: raw/docs/X/new.md, raw/docs/X/gone.csv\n```\n"
            )
        files = subprocess.run(["git", "ls-files"], cwd=self.repo, capture_output=True, text=True).stdout.splitlines()
        annotated = log_sections.annotate(self.repo, log_sections.parse_sections(self.log, set(files)))
        self.assertFalse(annotated[0]["committed"])
        self.assertIn("wiki/sources/source-p.md", annotated[0]["files"]["uncommitted"])
        self.assertEqual(annotated[0]["files"]["missing"], ["raw/docs/X/gone.csv"])

    def test_file_states(self):
        for name in ("clean", "modified", "staged", "deleted", "removed"):
            self.write(f"wiki/d/{name}.md", "v1")
        self.write("wiki/clean/x.md", "v1")
        self.commit_all()
        self.write("wiki/d/modified.md", "v2")
        self.write("wiki/d/staged.md", "v2")
        run(["git", "add", "wiki/d/staged.md"], self.repo)
        os.remove(os.path.join(self.repo, "wiki/d/deleted.md"))
        run(["git", "rm", "-q", "wiki/d/removed.md"], self.repo)
        self.write("wiki/d/untracked.md", "v1")
        snap = log_sections.git_snapshot(self.repo)
        expected = {"wiki/d/clean.md": "committed", "wiki/clean/": "committed", "wiki/d/": "uncommitted",
                    "wiki/d/gone.md": "missing", "/elsewhere/x.md": "missing", "../x.md": "missing"}
        expected.update({f"wiki/d/{n}.md": "uncommitted"
                         for n in ("modified", "staged", "deleted", "removed", "untracked")})
        self.assertEqual({p: log_sections.file_state(self.repo, p, snap) for p in expected}, expected)

    def test_old_repo_option_still_works(self):
        for opt in ("--repo", "--workspace"):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(log_sections.main([opt, self.repo]), 0)
                self.assertEqual(resolve_files.main([opt, self.repo, "--files", "wiki/log.md"]), 0)

    def test_missing_log(self):
        rc = log_sections.main(["--workspace", self.repo, "--log", "nope.md"])
        self.assertEqual(rc, 2)


class TestResolveFiles(Base):
    def seed(self, committed=True):
        self.write("wiki/sources/source-a.md",
                   "---\nSource links:\n- raw/docs/X/a.md\n- raw/docs/X/a renamed.md\n---\n"
                   "# Source A\n\nPages Produced: [[source-page]]\n")
        self.write("raw/docs/X/a.md", "raw a")
        self.write("raw/docs/X/a renamed.md", "raw renamed variant")
        self.write("raw/docs/X/orphan.md", "nobody references me")
        if committed:
            self.commit_all()
        self.write("wiki/concepts/new-page.md", "# New Page\n")
        # source page for the new page (untracked, references an untracked raw file)
        self.write("wiki/sources/source-new.md",
                   "---\nSource links:\n- raw/docs/X/new-source.md\n---\n# Source New\n\n"
                   "Pages Produced: [[new-page]]\n")
        self.write("raw/docs/X/new-source.md", "raw new")

    def test_full_resolution(self):
        self.seed()
        res = resolve_files.resolve(self.repo, ["wiki/concepts/new-page.md", "wiki/sources/source-new.md"], "wiki/log.md")
        self.assertIn("wiki/concepts/new-page.md", res["seeds"])
        self.assertIn("wiki/sources/source-new.md", res["source_pages"])
        self.assertNotIn("wiki/sources/source-a.md", res["source_pages"])  # unrelated source page
        self.assertIn("raw/docs/X/new-source.md", res["raw_referenced"])
        self.assertNotIn("raw/docs/X/orphan.md", res["raw_referenced"])
        # orphan.md was committed by commit_all(), so it is not untracked — tracked-but-unreferenced raw is a different case, out of scope here

    def test_missing_seed_flagged(self):
        self.seed()
        res = resolve_files.resolve(self.repo, ["wiki/concepts/new-page.md", "wiki/does/not-exist.md"], "wiki/log.md")
        self.assertIn("wiki/does/not-exist.md", res["seeds_missing"])

    def test_committed_seed_reported(self):
        self.seed()
        self.commit_all()
        res = resolve_files.resolve(self.repo, ["raw/docs/X/a.md"], "wiki/log.md")
        self.assertIn("raw/docs/X/a.md", res["seeds_committed"])

    def test_untracked_unreferenced_never_empty_when_clean(self):
        self.seed()
        self.commit_all()
        self.write("raw/docs/X/unrelated.md", "untracked orphan")
        res = resolve_files.resolve(self.repo, ["raw/docs/X/a.md"], "wiki/log.md")
        self.assertIn("raw/docs/X/unrelated.md", res["raw_untracked_unreferenced"])
        self.assertNotIn("raw/docs/X/unrelated.md", res["raw_referenced"])


class TestNameVariants(Base):
    def test_variant_match(self):
        self.repo = tempfile.mkdtemp(prefix="cm5-var-")
        run(["git", "init", "-q"], self.repo)
        files = {"raw/docs/X/Practical BM25 Part 1 How Shards Affect Relevance Scoring In Elasticsearch.md": ""}
        for f in files:
            self.write(f, "x")
        all_files = set(files)
        cands = resolve_files.name_variant_candidates(
            "raw/docs/X/Practical BM25 - Part 1 How Shards Affect Relevance Scoring in Elasticsearch.md", all_files)
        self.assertEqual(len(cands), 1)
        shutil.rmtree(self.repo, ignore_errors=True)


class TestVaultLayout(Base):
    """wiki/ and raw/ under <workspace>/vault/."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(os.path.join(self.repo, "wiki"))
        shutil.rmtree(os.path.join(self.repo, "raw"))
        self.write("vault/wiki/log.md",
                   "# log\n\n## [2026-12-01] ingest | Café\n\n**Change context:**\n```\n"
                   "Created: vault/wiki/sources/source-new.md, café-page.md\n```\n")
        self.commit_all()
        self.write("vault/wiki/concepts/café-page.md", "# Café\n")
        self.write("vault/wiki/sources/source-new.md",
                   "---\nSource links:\n- vault/raw/docs/a — b.md\n- raw/docs/c.md\n---\n[[café-page]]\n")
        for name in ("a — b.md", "c.md", "orphan.md"):
            self.write(f"vault/raw/docs/{name}", "x")

    def call(self, module, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = module.main(["--workspace", self.repo, "--format", "json", *args])
        return rc, json.loads(out.getvalue() or "null")

    def test_log_sections_enters_vault(self):
        for log in ("wiki/log.md", "vault/wiki/log.md"):
            rc, res = self.call(log_sections, "--log", log, "--status", "uncommitted")
            self.assertEqual(rc, 0)
            self.assertEqual(sorted(res[0]["files"]["uncommitted"]),
                             ["wiki/concepts/café-page.md", "wiki/sources/source-new.md"])

    def test_resolve_enters_vault(self):
        rc, res = self.call(resolve_files, "--files", "vault/wiki/concepts/café-page.md")
        self.assertEqual(rc, 0)
        self.assertEqual(res["seeds"], ["wiki/concepts/café-page.md"])
        self.assertEqual(res["source_pages"], ["wiki/sources/source-new.md"])
        self.assertEqual(res["raw_referenced"], ["raw/docs/a — b.md", "raw/docs/c.md"])
        self.assertEqual(res["raw_untracked_unreferenced"], ["raw/docs/orphan.md"])

    def test_opt_out(self):
        rc, _ = self.call(log_sections, "--no-vault")
        self.assertEqual(rc, 2)

    def test_root_log_wins(self):
        self.write("wiki/log.md", "# log\n")
        rc, res = self.call(log_sections)
        self.assertEqual((rc, res), (0, []))


if __name__ == "__main__":
    unittest.main()
