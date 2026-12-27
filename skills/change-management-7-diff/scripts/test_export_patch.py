"""Tests for export_patch.sh (stdlib unittest, throwaway repositories).

Run: python3 -m unittest discover -s scripts -p 'test_*.py'
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "export_patch.sh"


class TestExportPatch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.repo, self.out = self.root / "my repo", self.root / "my patches"
        self.repo.mkdir()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith("GIT_") and k != "CHANGE_MANAGEMENT_REPO_PATH"}
        self.env.update(HOME=str(self.root), GIT_CONFIG_NOSYSTEM="1")
        self.git("init", "-q")
        self.git("config", "user.name", "Alice")
        self.git("config", "user.email", "alice@example.com")
        self.note = self.repo / "note.txt"
        self.note.write_text("one\n")
        self.git("add", "note.txt")
        self.git("commit", "-qm", "first")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env, check=True,
                              capture_output=True, text=True).stdout

    def export(self, *args, code=0, cwd=None, **env):
        done = subprocess.run([str(SCRIPT), *map(str, args)], cwd=cwd or self.repo,
                              env={**self.env, **env}, capture_output=True, text=True)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        last = (done.stdout.strip().splitlines() or [""])[-1]
        return Path(last.removeprefix("Patch exported: ")) if code == 0 else done.stderr

    def test_default_name_is_patch_with_no_other_extension(self):
        self.note.write_text("two\n")
        path = self.export(self.out)
        self.assertEqual(path.parent, self.out)
        self.assertRegex(path.name, r"^\d{8}-\d{6}\.patch$")
        self.assertEqual([p.name for p in self.out.iterdir()], [path.name])

    def test_any_extension_only_when_asked(self):
        self.note.write_text("two\n")
        for ext, suffix in (("md", ".patch.md"), (".txt", ".patch.txt"), ("tar.gz", ".patch.tar.gz")):
            path = self.export(self.out, "--ext", ext)
            self.assertTrue(re.fullmatch(r"\d{8}-\d{6}(-\d+)?" + re.escape(suffix), path.name), path)

    def test_bad_usage(self):
        self.note.write_text("two\n")
        for args in (["--ext"], ["--ext", ""], ["--ext", "a/b"], ["--ext", ".."], ["--nope"],
                     ["a", "b"], ["--repo", self.root]):
            self.export(*args, code=2)
        self.assertEqual(sorted(p.name for p in self.repo.iterdir()), [".git", "note.txt"])

    def test_staged_wins_and_the_patch_applies_back(self):
        self.git("config", "diff.noprefix", "true")
        self.git("config", "color.ui", "always")
        self.note.write_text("staged\n")
        (self.repo / "pic.bin").write_bytes(bytes(range(256)))
        self.git("add", ".")
        self.note.write_text("unstaged\n")
        path = self.export(self.out, "--ext", "md")
        self.git("reset", "-q", "--hard")
        self.git("apply", str(path))
        self.assertEqual(self.note.read_text(), "staged\n")
        self.assertEqual((self.repo / "pic.bin").read_bytes(), bytes(range(256)))

    def test_output_directory_precedence(self):
        self.note.write_text("two\n")
        env = {"CHANGE_MANAGEMENT_REPO_PATH": str(self.root / "env")}
        self.assertEqual(self.export(self.out, **env).parent, self.out)
        self.assertEqual(self.export(**env).parent, self.root / "env")
        here = self.root / "here"
        here.mkdir()
        self.assertEqual(self.export("--repo", self.repo, cwd=here,
                                     CHANGE_MANAGEMENT_REPO_PATH="").parent, here)

    def test_no_changes_or_dry_run_writes_nothing(self):
        self.assertIn("No changes to export", self.export(self.out, code=1))
        self.note.write_text("two\n")
        self.export(self.out, "--dry-run")
        self.assertFalse(self.out.exists())

    def test_exports_in_the_same_second_never_overwrite(self):
        self.note.write_text("two\n")
        self.assertEqual(len({self.export(self.out) for _ in range(4)}), 4)
        self.assertEqual(len(list(self.out.iterdir())), 4)

    def test_help(self):
        out = subprocess.run([str(SCRIPT), "--help"], capture_output=True, text=True, check=True).stdout
        self.assertIn("--ext EXT", out)
        self.assertIn("Exit codes", out)
        self.assertNotIn("set -", out)


if __name__ == "__main__":
    unittest.main()
