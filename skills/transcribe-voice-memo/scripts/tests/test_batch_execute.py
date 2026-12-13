#!/usr/bin/env python3
"""Unit tests for batch_execute.py (stateless task-list executor)."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

EXECUTE = Path(__file__).resolve().parent.parent / "batch_execute.py"


def tasks_document(*tasks, summary=None):
    doc = {"tasks": list(tasks)}
    if summary is not None:
        doc["summary"] = summary
    return doc


def pending(title="Team Sync", source="/tmp/rec.m4a", output="/tmp/out.md"):
    return {
        "status": "pending",
        "title": title,
        "path": source,
        "output_path": output,
        "language": "English",
    }


def run_execute(document, extra_args=(), transcribe=None):
    with tempfile.NamedTemporaryFile(
        "w", suffix=".json", delete=False
    ) as f:
        json.dump(document, f)
        tasks_path = f.name
    if transcribe is None:
        stub = Path(tasks_path).parent / "stub_transcribe.sh"
        stub.write_text("#!/bin/bash\nexit 0\n")
        stub.chmod(0o755)
        transcribe = str(stub)
    try:
        return subprocess.run(
            ["python3", str(EXECUTE), "--tasks", tasks_path,
             "--transcribe", transcribe, *extra_args],
            capture_output=True, text=True,
        )
    finally:
        Path(tasks_path).unlink()


class TestDryRun(unittest.TestCase):
    def test_dry_run_logs_without_running(self):
        proc = run_execute(tasks_document(pending()), extra_args=["--dry-run"])
        self.assertEqual(proc.returncode, 0)
        self.assertIn("[dry-run] would transcribe: Team Sync", proc.stdout)
        self.assertIn("[dry-run]   from: /tmp/rec.m4a", proc.stdout)
        self.assertIn("[dry-run]   to:   /tmp/out.md", proc.stdout)
        self.assertIn("Dry run complete: 1 pending, no file written.", proc.stdout)

    def test_dry_run_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "out.md")
            proc = run_execute(
                tasks_document(pending(output=out)), extra_args=["--dry-run"]
            )
            self.assertEqual(proc.returncode, 0)
            self.assertFalse(Path(out).exists())


class TestExecute(unittest.TestCase):
    def test_runs_transcribe_per_pending_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "called.txt"

            # fake transcribe.sh: touch the output, exit 0
            fake = Path(tmp) / "fake_transcribe.sh"
            fake.write_text(
                f'#!/bin/bash\necho "$3" >> {log}\ntouch "$3"\n'
            )
            out = str(Path(tmp) / "out.md")
            proc = run_execute(
                tasks_document(pending(output=out)),
                transcribe=str(fake),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(Path(out).exists())
            self.assertIn("Batch complete: 1 succeeded, 0 failed.", proc.stdout)

    def test_failure_continues_and_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            touched = Path(tmp) / "touched"

            # fake transcribe.sh: mark, then fail
            fake = Path(tmp) / "fake_transcribe.sh"
            fake.write_text(f'#!/bin/bash\ntouch {touched}\nexit 1\n')
            proc = run_execute(
                tasks_document(pending("A"), pending("B")),
                transcribe=str(fake),
            )
            self.assertEqual(proc.returncode, 1)
            self.assertTrue(touched.exists())  # second task still ran
            self.assertIn("Batch complete: 0 succeeded, 2 failed.", proc.stdout)

    def test_non_pending_tasks_are_skipped(self):
        proc = run_execute(
            tasks_document(
                {"status": "already-transcribed", "title": "Done Talk"},
                pending("Next Talk"),
            )
        )
        self.assertEqual(proc.returncode, 0)
        self.assertIn("skipped-already-transcribed: Done Talk", proc.stdout)
        self.assertIn("Batch complete: 1 succeeded, 0 failed.", proc.stdout)

    def test_transcribe_receives_source_language_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            seen = Path(tmp) / "args.txt"
            fake = Path(tmp) / "fake_transcribe.sh"
            fake.write_text(f'#!/bin/bash\nprintf "%s\\n" "$@" > {seen}\n')
            run_execute(
                tasks_document(pending(output="/tmp/o.md")),
                transcribe=str(fake),
            )
            args = Path(seen).read_text().splitlines()
            self.assertEqual(args, ["/tmp/rec.m4a", "English", "/tmp/o.md"])


class TestStatelessness(unittest.TestCase):
    def test_same_input_same_log_output(self):
        doc = tasks_document(pending(), {"failures": 0})
        a = run_execute(doc, extra_args=["--dry-run"])
        b = run_execute(doc, extra_args=["--dry-run"])
        self.assertEqual(a.stdout, b.stdout)
        self.assertEqual(a.returncode, b.returncode)


if __name__ == "__main__":
    unittest.main()
