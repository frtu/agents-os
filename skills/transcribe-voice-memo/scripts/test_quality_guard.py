#!/usr/bin/env python3
"""Unit tests for quality_guard (hallucination/corruption detection)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from quality_guard import analyze


class TestQualityGuard(unittest.TestCase):
    def test_empty_is_corrupted(self):
        self.assertTrue(analyze("").corrupted)

    def test_repetition_loop_is_corrupted(self):
        text = "It's so delicious.\n" * 60
        v = analyze(text)
        self.assertTrue(v.corrupted)
        self.assertTrue(any("repetition loop" in r for r in v.reasons))

    def test_marker_dominance_is_corrupted(self):
        text = "*sad music*\n*chewing*\nso\nokay\n" * 20
        v = analyze(text)
        self.assertTrue(v.corrupted)

    def test_healthy_meeting_transcript_passes(self):
        text = "\n".join(
            f"Speaker discussed topic number {i} and agreed on the remediation plan"
            for i in range(30)
        )
        self.assertFalse(analyze(text).corrupted)

    def test_tail_loop_warns_but_passes(self):
        # Healthy body + repetition loop in the last 25% = post-meeting noise
        body = [
            f"Speaker discussed topic number {i} and agreed on the remediation plan"
            for i in range(75)
        ]
        tail = ["I'm going to go to the next video."] * 30
        v = analyze("\n".join(body + tail))
        self.assertFalse(v.corrupted)
        self.assertTrue(any(w.startswith("tail loop") for w in v.warnings))

    def test_interleaved_loop_is_corrupted(self):
        # Loop spread through the transcript (not tail-confined)
        lines = []
        for i in range(40):
            lines.append(f"Discussion of agenda item {i} concludes with next steps")
            lines.append("Let's go.")
        v = analyze("\n".join(lines))
        self.assertTrue(v.corrupted)
        self.assertTrue(any("repetition loop" in r for r in v.reasons))

    def test_short_real_transcript_passes(self):
        text = "We discussed the security incident and the remediation steps for the Flink cluster."
        self.assertFalse(analyze(text).corrupted)

    def test_verdict_stats_populated(self):
        v = analyze("We discussed the security incident and next steps.\nOkay.")
        self.assertIn("total_lines", v.stats)
        self.assertIn("non_content_fraction", v.stats)


if __name__ == "__main__":
    unittest.main()
