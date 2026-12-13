#!/usr/bin/env python3
"""test_conversation_digest — orchestrator tests: list/digest commands, exit codes, JSON contract.

Run: skill-maintainer.sh --test  (or python3 -m unittest discover -s scripts -p 'test_*.py')
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import conversation_digest as orch
import conversation_lib as clib
from test_conversation_lib import make_opencode_db, OPENCODE_SESSION_ID


class DigestCommandTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "opencode.db"
        make_opencode_db(self.db)

    def tearDown(self):
        self._tmp.cleanup()

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = orch.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_list_prints_sessions(self):
        code, stdout, _ = self.run_main(
            ["list", "--count", "5", "--directory", "/work/widgets",
             "--db-path", str(self.db)])
        self.assertEqual(code, 0)
        report = json.loads(stdout)
        self.assertEqual(report["sessions"][0]["session_id"], OPENCODE_SESSION_ID)

    def test_list_empty_exit_code(self):
        code, stdout, _ = self.run_main(
            ["list", "--count", "5", "--directory", "/nowhere",
             "--db-path", str(self.db)])
        self.assertEqual(code, 1)

    def test_digest_by_session_id(self):
        code, stdout, _ = self.run_main(
            ["digest", "--session-id", OPENCODE_SESSION_ID, "--db-path", str(self.db)])
        self.assertEqual(code, 0)
        report = json.loads(stdout)
        self.assertEqual(report["digests"][0]["status"], "read")
        digest = report["digests"][0]["digest"]
        self.assertTrue(digest["user_prompts"])
        self.assertTrue(digest["plan_steps"])

    def test_digest_count_recent(self):
        code, stdout, _ = self.run_main(
            ["digest", "--count", "1", "--db-path", str(self.db)])
        self.assertEqual(code, 0)
        report = json.loads(stdout)
        self.assertEqual(len(report["digests"]), 1)

    def test_digest_read_error_exit_code(self):
        code, stdout, _ = self.run_main(
            ["digest", "--session-id", "ses_missing", "--db-path", str(self.db)])
        self.assertEqual(code, 1)
        report = json.loads(stdout)
        self.assertEqual(report["digests"][0]["status"], "read-error")

    def test_bad_arguments_exit_code(self):
        # argparse exits 2 on validation errors (count < 1 without --session-id)
        with self.assertRaises(SystemExit) as ctx:
            self.run_main(["digest", "--count", "0"])
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
