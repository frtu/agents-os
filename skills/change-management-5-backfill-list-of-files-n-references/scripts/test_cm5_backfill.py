#!/usr/bin/env python3
"""Tests for log_sections.py and resolve_files.py (temp git repo + synthetic vault)."""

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
        with open(self.log, "a") as fh:
            fh.write(
                "## [2026-11-30] ingest | Pending\n\n**Change context:**\n```\n"
                "ingest: pending\nCreated: wiki/sources/source-p.md\nInput: raw/docs/X/new.md\n```\n"
            )
        files = subprocess.run(["git", "ls-files"], cwd=self.repo, capture_output=True, text=True).stdout.splitlines()
        annotated = log_sections.annotate(self.repo, log_sections.parse_sections(self.log, set(files)))
        self.assertFalse(annotated[0]["committed"])
        self.assertIn("wiki/sources/source-p.md", annotated[0]["files"]["uncommitted"])

    def test_missing_log(self):
        rc = log_sections.main(["--repo", self.repo, "--log", "nope.md"])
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


if __name__ == "__main__":
    unittest.main()
