#!/usr/bin/env python3
"""Unit tests for batch_plan.py (reconcile recordings vs transcripts)."""

import json
import tempfile
import unittest
from pathlib import Path

from batch_plan import has_transcript, recording_date, sanitize_title


def recording(title, path="/tmp/rec.m4a", recording_time=None, **extra):
    rec = {
        "title": title,
        "path": path,
        "recording_time": recording_time,
        "duration_seconds": None,
        "file_size_bytes": 0,
    }
    rec.update(extra)
    return rec


class TestSanitize(unittest.TestCase):
    def test_slashes_and_colons_become_dashes(self):
        self.assertEqual(sanitize_title("a/b:c|d"), "a-b-c-d")

    def test_whitespace_collapses(self):
        self.assertEqual(sanitize_title("  a   b  "), "a b")

    def test_plain_title_unchanged(self):
        self.assertEqual(sanitize_title("Weekly Sync"), "Weekly Sync")


class TestHasTranscript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "2026-01-02 Team Sync.md").write_text("x")

    def tearDown(self):
        self.tmp.cleanup()

    def test_matches_dated_transcript(self):
        self.assertTrue(has_transcript(self.dir, "Team Sync"))

    def test_no_match_for_other_title(self):
        self.assertFalse(has_transcript(self.dir, "Other Talk"))

    def test_matches_undated_transcript(self):
        (self.dir / "Weekly Review.md").write_text("x")
        self.assertTrue(has_transcript(self.dir, "Weekly Review"))

    def test_missing_dir_is_false(self):
        self.assertFalse(has_transcript(self.dir / "nope", "Team Sync"))


class TestRecordingDate(unittest.TestCase):
    def test_uses_recording_time_not_today(self):
        self.assertEqual(recording_date("2026-01-02T08:00:00+00:00"), "2026-01-02")

    def test_falls_back_to_today_when_unknown(self):
        self.assertEqual(recording_date(None), recording_date(None))  # today, stable shape
        self.assertRegex(recording_date(None), r"^\d{4}-\d{2}-\d{2}$")

    def test_invalid_value_falls_back(self):
        self.assertRegex(recording_date("not-a-date"), r"^\d{4}-\d{2}-\d{2}$")


class TestPlanDocument(unittest.TestCase):
    def run_plan(self, tmp, recordings, args=None):
        transcripts = Path(tmp) / "transcripts"
        transcripts.mkdir(exist_ok=True)
        recs = Path(tmp) / "recs.jsonl"
        recs.write_text(
            "\n".join(json.dumps(r) for r in recordings), encoding="utf-8"
        )
        import subprocess

        proc = subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent.parent / "batch_plan.py"),
                "--transcripts-dir", str(transcripts),
                "--recordings-json", str(recs),
                "--language", "French",
            ] + (args or []),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout), transcripts

    def test_pending_task_carries_metadata_and_recording_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = self.run_plan(
                tmp,
                [recording("Team Sync", recording_time="2026-01-02T08:00:00+00:00")],
            )
            task = doc["tasks"][0]
            self.assertEqual(task["status"], "pending")
            self.assertEqual(task["language"], "French")
            self.assertTrue(task["output_path"].endswith("2026-01-02 Team Sync.md"))
            self.assertEqual(doc["summary"]["pending"], 1)

    def test_existing_transcript_stops_early_without_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            recordings = [
                recording("Newest Talk"),
                recording("Team Sync"),
                recording("Oldest Talk"),
            ]
            _, transcripts = self.run_plan(tmp, recordings)
            (transcripts / "2026-01-02 Team Sync.md").write_text("x")
            doc, _ = self.run_plan(tmp, recordings)
            self.assertEqual([t["status"] for t in doc["tasks"]],
                             ["pending", "already-transcribed"])
            self.assertTrue(doc["summary"]["stopped_early"])
            self.assertEqual(doc["summary"]["pending"], 1)

    def test_skip_existing_continues_past_transcribed(self):
        with tempfile.TemporaryDirectory() as tmp:
            recordings = [
                recording("Newest Talk"),
                recording("Team Sync"),
                recording("Oldest Talk"),
            ]
            _, transcripts = self.run_plan(tmp, recordings)
            (transcripts / "2026-01-02 Team Sync.md").write_text("x")
            doc, _ = self.run_plan(tmp, recordings, args=["--skip-existing"])
            statuses = [t["status"] for t in doc["tasks"]]
            self.assertEqual(statuses, ["pending", "already-transcribed", "pending"])
            self.assertFalse(doc["summary"]["stopped_early"])
            self.assertEqual(doc["summary"]["pending"], 2)

    def test_duplicate_titles_kept_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = self.run_plan(
                tmp,
                [recording("Same Name"), recording("Same Name",
                                                  path="/tmp/other.m4a")],
            )
            statuses = [t["status"] for t in doc["tasks"]]
            self.assertEqual(statuses, ["pending", "duplicate-in-run"])
            self.assertEqual(doc["summary"]["pending"], 1)

    def test_empty_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, _ = self.run_plan(tmp, [])
            self.assertEqual(doc["tasks"], [])
            self.assertEqual(doc["summary"]["pending"], 0)

    def test_invalid_json_line_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            transcripts = Path(tmp) / "transcripts"
            transcripts.mkdir()
            recs = Path(tmp) / "recs.jsonl"
            recs.write_text("{not json}\n", encoding="utf-8")
            import subprocess

            proc = subprocess.run(
                [
                    "python3",
                    str(Path(__file__).resolve().parent.parent / "batch_plan.py"),
                    "--transcripts-dir", str(transcripts),
                    "--recordings-json", str(recs),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
