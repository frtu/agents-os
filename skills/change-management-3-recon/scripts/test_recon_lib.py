#!/usr/bin/env python3
"""Tests for recon_lib.py (temp git repo)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import recon_lib as lib  # noqa: E402
from _fixture import RepoCase  # noqa: E402


class ParsePorcelain(unittest.TestCase):
    def test_plain_and_rename_entries(self):
        text = " D a/x.md\0?? b/x.md\0R  n.md\0o.md\0"
        self.assertEqual(lib.parse_porcelain_z(text), [(" D", "a/x.md"), ("??", "b/x.md"), ("R ", "n.md")])

    def test_spaces_in_paths(self):
        self.assertEqual(lib.parse_porcelain_z(" D docs/Note A B.md\0"), [(" D", "docs/Note A B.md")])


class MatchByName(unittest.TestCase):
    def test_basename_match(self):
        m = lib.match_by_name(["docs/x.md", "docs/y.md"], ["docs/sub/x.md", "other/z.md"])
        self.assertEqual(m, {"docs/x.md": ["docs/sub/x.md"], "docs/y.md": []})


class Discovery(RepoCase):
    def test_worktree_vs_staged_deletions_and_untracked_expansion(self):
        self.commit({"a/one.md": "1", "a/two.md": "2"})
        self.plain_mv("a/one.md", "a/sub/one.md")
        os.remove(os.path.join(self.repo, "a/two.md"))
        lib.git(self.repo, "rm", "-q", "--cached", "a/two.md")
        worktree, staged = lib.list_deletions(self.repo)
        self.assertEqual(worktree, ["a/one.md"])
        self.assertEqual(staged, ["a/two.md"])
        self.assertEqual(lib.list_untracked(self.repo), ["a/sub/one.md"])


class ReplayMove(RepoCase):
    def test_identical_content_and_rename_recorded(self):
        self.commit({"docs/Note A.md": "hello\n"})
        self.plain_mv("docs/Note A.md", "docs/sub/Note A.md")
        self.assertTrue(lib.same_content(self.repo, "docs/Note A.md", "docs/sub/Note A.md"))
        lib.replay_move(self.repo, "docs/Note A.md", "docs/sub/Note A.md")
        self.assertIn("R  docs/Note A.md -> docs/sub/Note A.md", self.status())

    def test_differing_content(self):
        self.commit({"a/x.md": "old\n"})
        self.plain_mv("a/x.md", "b/x.md")
        self.write("b/x.md", "new\n")
        self.assertFalse(lib.same_content(self.repo, "a/x.md", "b/x.md"))

    def test_recreates_and_cleans_vanished_parent_dir(self):
        self.commit({"gone/x.md": "x"})
        self.plain_mv("gone/x.md", "kept/x.md")
        os.rmdir(os.path.join(self.repo, "gone"))
        lib.replay_move(self.repo, "gone/x.md", "kept/x.md")
        self.assertIn("R  gone/x.md -> kept/x.md", self.status())
        self.assertFalse(os.path.exists(os.path.join(self.repo, "gone")))

    def test_refuses_when_old_path_exists(self):
        self.commit({"a/x.md": "x"})
        self.write("b/x.md", "x")
        with self.assertRaises(FileExistsError):
            lib.replay_move(self.repo, "a/x.md", "b/x.md")


if __name__ == "__main__":
    unittest.main()
