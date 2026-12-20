import unittest

import yt_lib


class ParseVideoId(unittest.TestCase):
    def test_forms(self):
        for url in ["https://www.youtube.com/watch?v=aaaaaaaaaa1",
                    "youtube.com/watch?feature=share&v=aaaaaaaaaa1&t=30s",
                    "https://youtu.be/aaaaaaaaaa1?si=x",
                    "https://www.youtube.com/shorts/aaaaaaaaaa1",
                    "https://m.youtube.com/live/aaaaaaaaaa1",
                    "https://www.youtube.com/embed/aaaaaaaaaa1",
                    "aaaaaaaaaa1"]:
            self.assertEqual(yt_lib.parse_video_id(url), "aaaaaaaaaa1", url)

    def test_rejects(self):
        for url in ["https://example.com/watch?v=aaaaaaaaaa1", "https://www.youtube.com/@acme",
                    "not a url", "https://youtu.be/short"]:
            self.assertIsNone(yt_lib.parse_video_id(url), url)

    def test_playlist(self):
        self.assertTrue(yt_lib.is_playlist_url("https://www.youtube.com/playlist?list=PLdemo"))
        self.assertFalse(yt_lib.is_playlist_url("https://www.youtube.com/watch?v=aaaaaaaaaa1&list=PLdemo"))
        self.assertFalse(yt_lib.is_playlist_url("https://youtu.be/aaaaaaaaaa1"))


class Timestamps(unittest.TestCase):
    def test_format(self):
        self.assertEqual(yt_lib.format_timestamp(0), "0:00")
        self.assertEqual(yt_lib.format_timestamp(65_400), "1:05")
        self.assertEqual(yt_lib.format_timestamp(1_845_000), "30:45")
        self.assertEqual(yt_lib.format_timestamp(3_725_000), "1:02:05")


class Json3(unittest.TestCase):
    def test_auto_captions_rolling_lines(self):
        data = {"events": [
            {"tStartMs": 0, "dDurationMs": 9, "id": 1},
            {"tStartMs": 0, "segs": [{"utf8": "the new"}]},
            {"tStartMs": 1500, "aAppend": 1, "segs": [{"utf8": "\n"}]},
            {"tStartMs": 1600, "segs": [{"utf8": "plugin"}, {"utf8": " got"}]},
            {"tStartMs": 3000, "segs": [{"utf8": "\n"}]},
        ]}
        self.assertEqual(yt_lib.json3_to_segments(data), [
            {"start_ms": 0, "text": "the new"}, {"start_ms": 1600, "text": "plugin got"}])

    def test_markdown_shape(self):
        md = yt_lib.segments_to_markdown([{"start_ms": 0, "text": "a"}, {"start_ms": 2000, "text": "b"}])
        self.assertEqual(md, "0:00\n\na\n\n0:02\n\nb")


class PickTrack(unittest.TestCase):
    INFO = {"subtitles": {"en": [], "live_chat": []},
            "automatic_captions": {"en-orig": [], "en": [], "fr": []}}

    def test_prefer_manual(self):
        self.assertEqual(yt_lib.pick_track(self.INFO, ["en"]), {"lang": "en", "kind": "manual"})

    def test_prefer_auto_uses_orig(self):
        self.assertEqual(yt_lib.pick_track(self.INFO, ["en"], "prefer-auto"),
                         {"lang": "en-orig", "kind": "auto"})

    def test_language_order_and_regional(self):
        info = {"subtitles": {"fr-CA": []}, "automatic_captions": {}}
        self.assertEqual(yt_lib.pick_track(info, ["de", "fr"]), {"lang": "fr-CA", "kind": "manual"})

    def test_any_language_prefers_orig(self):
        info = {"subtitles": {}, "automatic_captions": {"de": [], "ja-orig": [], "ja": []}}
        self.assertEqual(yt_lib.pick_track(info, ["*"]), {"lang": "ja-orig", "kind": "auto"})

    def test_none(self):
        self.assertIsNone(yt_lib.pick_track({"subtitles": {}, "automatic_captions": {}}, ["en"]))
        self.assertIsNone(yt_lib.pick_track({"subtitles": {"live_chat": []}}, ["*"], "manual-only"))

    def test_list_tracks(self):
        self.assertEqual(yt_lib.list_tracks(self.INFO), {"manual": ["en"], "auto_orig": ["en-orig"]})


class Naming(unittest.TestCase):
    def test_safe_filename(self):
        self.assertEqual(yt_lib.safe_filename("Plan a Garden: A Beginner Guide 🚀 📝"),
                         "Plan a Garden A Beginner Guide")
        self.assertEqual(yt_lib.safe_filename("a/b?c#d [x]"), "a b c d x")
        self.assertEqual(yt_lib.safe_filename("🚀"), "untitled")
        self.assertLessEqual(len(yt_lib.safe_filename("x" * 300)), 120)

    def test_iso_date(self):
        self.assertEqual(yt_lib.iso_date("20250314"), "2025-03-14")
        self.assertEqual(yt_lib.iso_date(None), "")

    def test_yaml_quote(self):
        self.assertEqual(yt_lib.yaml_quote('A "B": c'), '"A \\"B\\": c"')


class Template(unittest.TestCase):
    def test_fill_and_missing(self):
        self.assertEqual(yt_lib.render_template("{{A}}-{{B}}", {"A": 1, "B": "x"}), "1-x")
        with self.assertRaises(KeyError):
            yt_lib.render_template("{{A}} {{C}}", {"A": 1})


class ClassifyError(unittest.TestCase):
    def test_hints(self):
        cases = {
            "ERROR: [youtube] x: Sign in to confirm you're not a bot": "bot-check",
            "ERROR: [youtube] x: Private video. Sign in": "private",
            "ERROR: [youtube] x: Video unavailable": "unavailable",
            "ERROR: [youtube] x: Unable to extract initial data; please report this issue": "update-ytdlp",
            "WARNING: version is older than 90 days\nERROR: boom": "other",
        }
        for err, hint in cases.items():
            self.assertEqual(yt_lib.classify_error(err), hint, err)


if __name__ == "__main__":
    unittest.main()
