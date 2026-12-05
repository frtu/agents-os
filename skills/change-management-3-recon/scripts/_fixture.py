"""Shared test fixture: a temp git repo with helpers to commit and move files outside git."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest


def sh(cwd: str, *cmd: str) -> str:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout


class RepoCase(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = os.path.realpath(tempfile.mkdtemp(prefix="cm3-recon-"))
        sh(self.repo, "git", "init", "-q")
        sh(self.repo, "git", "config", "user.email", "t@t")
        sh(self.repo, "git", "config", "user.name", "t")

    def tearDown(self) -> None:
        shutil.rmtree(self.repo, ignore_errors=True)

    def write(self, rel: str, text: str) -> None:
        path = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(path) or self.repo, exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)

    def commit(self, files: dict[str, str]) -> None:
        for rel, text in files.items():
            self.write(rel, text)
        sh(self.repo, "git", "add", "-A")
        sh(self.repo, "git", "commit", "-qm", "seed")

    def plain_mv(self, old: str, new: str) -> None:
        """Move a file the way a file manager would: outside git."""
        dst = os.path.join(self.repo, new)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.rename(os.path.join(self.repo, old), dst)

    def status(self) -> str:
        """Human porcelain with git's quoting of space-containing paths stripped."""
        return sh(self.repo, "git", "status", "--porcelain=v1", "-uall").replace('"', "")
