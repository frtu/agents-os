import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import _fixture
import pull_transcript

A = "https://www.youtube.com/watch?v=aaaaaaaaaa1"
B = "https://youtu.be/bbbbbbbbbb2"


class PullTranscript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        fx = _fixture.build(root / "fixtures")
        self.out = root / "out"
        self.env = {"TRANSCRIBE_YOUTUBE_YTDLP": _fixture.fake_command(fx), "FAKE_YTDLP_FIXTURES": str(fx)}
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def tearDown(self):
        for k, v in self.old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.tmp.cleanup()

    def run_cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = pull_transcript.main([*args, "--out", str(self.out), "--today", "2025-06-01", "--json"])
        return code, json.loads(buf.getvalue())["items"]

    def test_manual_track_written(self):
        code, items = self.run_cli(A)
        self.assertEqual(code, 0)
        it = items[0]
        self.assertEqual(it["status"], "written")
        self.assertEqual(it["track"], {"lang": "en", "kind": "manual"})
        p = self.out / "Acme Studio" / "2025-06-01 Plan a Garden A Beginner Guide.md"
        self.assertEqual(Path(it["path"]), p)
        text = p.read_text()
        self.assertTrue(text.startswith("---\nCategory: transcripts\n"))
        self.assertIn('Title: "Plan a Garden: A Beginner Guide 🚀"', text)
        self.assertIn("Published: 2025-03-14", text)
        self.assertIn("Captions: en (manual)", text)
        self.assertIn('Description: "How Alice plans a garden. Second line."', text)
        self.assertTrue(text.rstrip().endswith("3:05\n\nSee you next time."))
        self.assertEqual(it["segments"], 3)

    def test_idempotent_and_force(self):
        self.run_cli(A)
        self.assertEqual(self.run_cli(A)[1][0]["status"], "skipped-exists")
        self.assertEqual(self.run_cli(A, "--force")[1][0]["status"], "written")

    def test_auto_only_long_video(self):
        code, items = self.run_cli(B, "--date-prefix", "published", "--no-channel-dir")
        it = items[0]
        self.assertEqual(it["track"], {"lang": "en-orig", "kind": "auto"})
        self.assertEqual(Path(it["path"]).name, "2024-01-02 Long Talk.md")
        self.assertEqual(it["last_timestamp"], "1:02:05")
        body = Path(it["path"]).read_text().split("---\n", 2)[2]
        self.assertEqual(body.strip(), "0:00\n\nthe new\n\n0:01\n\nplugin got\n\n1:02:05\n\nthanks for watching")

    def test_dry_run_writes_nothing(self):
        code, items = self.run_cli(A, "--dry-run")
        self.assertEqual(items[0]["status"], "would-write")
        self.assertFalse(self.out.exists())

    def test_statuses_and_exit_code(self):
        code, items = self.run_cli("https://example.com/x", "https://youtu.be/ccccccccccc",
                                   "https://youtu.be/ddddddddddd")
        self.assertEqual(code, 1)
        self.assertEqual([i["status"] for i in items], ["not-youtube", "no-captions", "error"])
        self.assertEqual(items[2]["hint"], "unavailable")

    def test_manual_only_policy_no_captions(self):
        code, items = self.run_cli(B, "--policy", "manual-only")
        self.assertEqual(items[0]["status"], "no-captions")
        self.assertEqual(items[0]["tracks"], {"manual": [], "auto_orig": ["en-orig"]})

    def test_list_tracks(self):
        code, items = self.run_cli(A, "--list-tracks")
        self.assertEqual(code, 0)
        self.assertEqual(items[0]["tracks"], {"manual": ["en"], "auto_orig": ["en-orig"]})
        self.assertFalse(self.out.exists())

    def test_playlist_needs_flag(self):
        pl = "https://www.youtube.com/playlist?list=PLdemo"
        self.assertEqual(self.run_cli(pl)[1][0]["status"], "not-youtube")
        code, items = self.run_cli(pl, "--playlist")
        self.assertEqual(code, 0)
        self.assertEqual([i["status"] for i in items], ["written", "written"])

    def test_missing_ytdlp(self):
        os.environ["TRANSCRIBE_YOUTUBE_YTDLP"] = "no-such-ytdlp-binary"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(pull_transcript.main([A, "--out", str(self.out)]), 3)

    def test_template_placeholders_all_filled(self):
        tmpl = pull_transcript.DEFAULT_TEMPLATE.read_text()
        for name in ["URL", "TITLE_YAML", "CHANNEL_YAML", "PUBLISHED", "DURATION",
                     "CAPTION_LANG", "CAPTION_KIND", "DESCRIPTION_YAML", "TODAY", "BODY"]:
            self.assertIn("{{" + name + "}}", tmpl)
            self.assertIn("{{" + name + "}}", pull_transcript.__doc__)


if __name__ == "__main__":
    unittest.main()
