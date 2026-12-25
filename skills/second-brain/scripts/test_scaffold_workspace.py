import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import scaffold_workspace


def run(*argv):
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        code = scaffold_workspace.main([*argv, "--json"])
    return code, json.loads(out.getvalue()) if out.getvalue().strip() else {}


class ScaffoldTest(unittest.TestCase):
    def test_creates_workspace(self):
        with tempfile.TemporaryDirectory() as d:
            code, rep = run("--root", d, "--name", "garden-club", "--theme", "community gardening")
            self.assertEqual(code, 0)
            ws = Path(d) / "garden-club"
            self.assertTrue(os.access(ws / "bootstrap.sh", os.X_OK))
            for p in ("skills", "sessions", "vault/wiki/product/entities", "vault/wiki/projects",
                      "vault/raw/notes", "vault/output"):
                self.assertTrue((ws / p).is_dir(), p)
            for p in ("wiki-schema.md", "wiki-architecture.md", "wiki-schema-extension.md",
                      "wiki-architecture-extension.md"):
                self.assertTrue((ws / "vault/docs" / p).is_file(), p)
            ext = (ws / "vault/docs/wiki-schema-extension.md").read_text()
            self.assertIn("community gardening", ext)
            self.assertIn("garden-club", ext)
            self.assertFalse((ws / "README.md").exists())  # the agent writes it
            self.assertEqual({i["status"] for i in rep["items"]}, {"created"})

    def test_existing_workspace_refused(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "garden-club").mkdir()
            (Path(d) / "garden-club" / "note.md").write_text("keep me")
            code, rep = run("--root", d, "--name", "garden-club", "--theme", "x")
            self.assertEqual(code, 1)
            self.assertEqual(rep["items"][0]["status"], "exists")
            self.assertEqual((Path(d) / "garden-club" / "note.md").read_text(), "keep me")

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            code, rep = run("--root", d, "--name", "garden-club", "--theme", "x", "--dry-run")
            self.assertEqual(code, 0)
            self.assertEqual(os.listdir(d), [])
            self.assertEqual({i["status"] for i in rep["items"]}, {"would-create"})

    def test_bad_name_exit_2(self):
        with tempfile.TemporaryDirectory() as d, redirect_stderr(io.StringIO()):
            self.assertEqual(scaffold_workspace.main(["--root", d, "--name", "Garden Club", "--theme", "x"]), 2)


if __name__ == "__main__":
    unittest.main()
