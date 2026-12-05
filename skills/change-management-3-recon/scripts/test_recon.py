#!/usr/bin/env python3
"""Tests for recon.py (orchestrator) — the eval cases E1–E6 in ../evals/cases/."""

import contextlib
import io
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import recon  # noqa: E402
from _fixture import RepoCase  # noqa: E402


class Recon(RepoCase):
    def run_recon(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = recon.main(["--repo", self.repo, "--json", *args])
        return rc, json.loads(buf.getvalue())

    def by_old(self, report):
        return {it["old"]: it for it in report["items"]}

    def seed_session(self):
        """Synthetic: 3 notes moved into a sub-folder outside git, 1 new file."""
        self.commit({
            "raw/notes/2000-01-01 Note A.md": "a\n",
            "raw/notes/2000-01-02 Note B.md": "b\n",
            "raw/notes/Note C.md": "c\n",
        })
        for name in ("2000-01-01 Note A.md", "2000-01-02 Note B.md", "Note C.md"):
            self.plain_mv(f"raw/notes/{name}", f"raw/notes/sub-a/{name}")
        self.write("raw/notes/sub-b/2000-01-03 Note D.md", "new\n")

    # E1 — identical same-name pairs become staged renames; new files untouched
    def test_e1_identical_moves(self):
        self.seed_session()
        rc, rep = self.run_recon()
        self.assertEqual(rc, 0)
        self.assertEqual({it["status"] for it in rep["items"]}, {"moved"})
        st = self.status()
        self.assertEqual(st.count("R  raw/notes/"), 3)
        self.assertNotIn(" D ", st)
        self.assertIn("?? raw/notes/sub-b/2000-01-03 Note D.md", st)
        self.assertEqual(rep["unmatched_untracked"], ["raw/notes/sub-b/2000-01-03 Note D.md"])

    # E2 — dry run changes nothing; second real run is a no-op
    def test_e2_dry_run_then_idempotent(self):
        self.seed_session()
        before = self.status()
        rc, rep = self.run_recon("--dry-run")
        self.assertEqual({it["status"] for it in rep["items"]}, {"would-move"})
        self.assertEqual(self.status(), before)
        self.run_recon()
        rc, rep = self.run_recon()
        self.assertEqual((rc, rep["items"]), (0, []))

    # E3 — content differs: held back unless --include-modified
    def test_e3_modified(self):
        self.commit({"a/x.md": "old\n"})
        self.plain_mv("a/x.md", "b/x.md")
        self.write("b/x.md", "old\nedited\n")
        _, rep = self.run_recon()
        self.assertEqual(self.by_old(rep)["a/x.md"]["status"], "modified")
        self.assertIn(" D a/x.md", self.status())
        _, rep = self.run_recon("--include-modified")
        self.assertEqual(self.by_old(rep)["a/x.md"]["status"], "moved-modified")
        self.assertRegex(self.status(), r"R[ M] a/x.md -> b/x.md")
        with open(os.path.join(self.repo, "b/x.md")) as fh:
            self.assertEqual(fh.read(), "old\nedited\n")

    # E4 — ambiguity: two candidates with no unique identical, or one candidate claimed twice
    def test_e4_ambiguous(self):
        self.commit({"a/README.md": "a", "b/README.md": "b", "c/n.md": "n"})
        self.plain_mv("a/README.md", "z/README.md")
        os.remove(os.path.join(self.repo, "b/README.md"))
        self.plain_mv("c/n.md", "d/n.md")
        self.write("e/n.md", "other")
        self.write("f/n.md", "other2")
        os.remove(os.path.join(self.repo, "d/n.md"))
        _, rep = self.run_recon()
        items = self.by_old(rep)
        self.assertEqual(items["a/README.md"]["status"], "ambiguous")
        self.assertEqual(items["b/README.md"]["status"], "ambiguous")
        self.assertEqual(items["c/n.md"]["status"], "ambiguous")
        self.assertNotIn("R ", self.status())

    # E5 — several candidates but exactly one identical: that one wins
    def test_e5_unique_identical_wins(self):
        self.commit({"a/x.md": "same"})
        self.plain_mv("a/x.md", "b/x.md")
        self.write("c/x.md", "different")
        _, rep = self.run_recon()
        it = self.by_old(rep)["a/x.md"]
        self.assertEqual((it["status"], it["new"]), ("moved", "b/x.md"))

    # E6 — real deletions and staged deletions are reported, never touched
    def test_e6_no_match_and_staged(self):
        self.commit({"a/gone.md": "g", "a/rm.md": "r"})
        os.remove(os.path.join(self.repo, "a/gone.md"))
        subprocess.run(["git", "rm", "-q", "a/rm.md"], cwd=self.repo, check=True)
        _, rep = self.run_recon()
        self.assertEqual(self.by_old(rep)["a/gone.md"]["status"], "no-match")
        self.assertEqual(rep["staged_deletions"], ["a/rm.md"])

    def test_help_and_not_a_repo(self):
        res = subprocess.run([sys.executable, os.path.join(HERE, "recon.py"), "--help"], capture_output=True)
        self.assertEqual(res.returncode, 0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(recon.main(["--repo", "/"]), 2)


if __name__ == "__main__":
    unittest.main()
