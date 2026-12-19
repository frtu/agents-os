"""Tests for meeting-minutes templates and structure conventions.

Synthetic fixtures only — no real names, projects, paths or dates.
"""
import os
import re
import sys
import unittest

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = os.path.join(SKILL, "references", "templates")
CASES = os.path.join(SKILL, "references", "cases")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class TestTemplatesExist(unittest.TestCase):
    def test_both_templates_present(self):
        for name in ("minutes-qa.md", "minutes-key-points.md"):
            self.assertTrue(os.path.isfile(os.path.join(TEMPLATES, name)), name)

    def test_case_registry_and_case_present(self):
        self.assertTrue(os.path.isfile(os.path.join(CASES, "README.md")))
        self.assertTrue(os.path.isfile(os.path.join(CASES, "a-security-signoff-review.md")))


class TestHiringInterviewCase(unittest.TestCase):
    """Case B is the Q&A format /interview-2-capture-interview-q-a delegates to."""

    def setUp(self):
        self.case = read(os.path.join(CASES, "b-hiring-interview.md"))

    def test_registered(self):
        self.assertIn("b-hiring-interview.md", read(os.path.join(CASES, "README.md")))

    def test_overrides_interview_specifics(self):
        for token in (
            "hiring, interview-qa",
            "# Interview Q&A:",
            "**Interviewer:**",
            "Candidate's Questions",
            "✅ strong / ⚠️ mixed / ❌ weak / ➖ neutral",
            "engineering-screen",
            "3b-{step}-report-{slug}",
        ):
            self.assertIn(token, self.case)

    def test_builds_on_generic_template(self):
        self.assertIn("minutes-qa.md", self.case)

    def test_skill_documents_caller_contract(self):
        skill = read(os.path.join(SKILL, "SKILL.md"))
        self.assertIn("## Input when invoked by another skill", skill)
        for token in ("`mode`", "`case`", "`output`", "Skip step 6"):
            self.assertIn(token, skill)


class TestQaTemplateContract(unittest.TestCase):
    def setUp(self):
        self.text = read(os.path.join(TEMPLATES, "minutes-qa.md"))

    def test_frontmatter_and_header_skeleton(self):
        for token in ("Category:", "Tags:", "Source links:", "Created:", "Last Updated:"):
            self.assertIn(token, self.text)
        self.assertIn("Participants:", self.text)
        self.assertIn("Source:", self.text)

    def test_themed_structure_signals(self):
        for token in ("Themes at a Glance", "### Q:", "↳", "In short:", "Signal:"):
            self.assertIn(token, self.text)

    def test_honesty_and_evidence_sections(self):
        self.assertIn("Notable Quotes", self.text)
        self.assertIn("Open Threads / Not Covered", self.text)
        self.assertIn("Related", self.text)

    def test_has_minimal_variant(self):
        self.assertIn("Minimal Q&A Minutes", self.text)


class TestKeyPointsTemplateContract(unittest.TestCase):
    def setUp(self):
        self.text = read(os.path.join(TEMPLATES, "minutes-key-points.md"))

    def test_response_shape(self):
        self.assertIn("response (draft", self.text)
        self.assertIn("recap of what we agreed on", self.text)

    def test_agreed_only_rules(self):
        self.assertIn("Agreements only", self.text)
        self.assertIn("never phrased as settled", self.text)

    def test_tone_reference_rule(self):
        self.assertIn("tone", self.text.lower())
        self.assertIn("mirror", self.text.lower())

    def test_pointer_rule(self):
        self.assertIn("Full detail", self.text)

    def test_self_review_requires_traceability(self):
        self.assertIn("Self-review", self.text)
        self.assertIn("traces to a line in the source", self.text)


class TestCombinedOrderConvention(unittest.TestCase):
    def test_skill_states_key_points_on_top(self):
        skill = read(os.path.join(SKILL, "SKILL.md"))
        self.assertIn("key points **on top**, full detail and references **below**", skill)

    def test_skill_defers_hiring_and_retro(self):
        skill = read(os.path.join(SKILL, "SKILL.md"))
        self.assertIn("interview-2-capture-interview-q-a", skill)
        self.assertIn("retrospective-3-report", skill)


class TestNoLeaks(unittest.TestCase):
    """Templates and cases must stay generic — synthetic illustration only."""

    def test_no_real_world_leak_patterns(self):
        pattern = re.compile(
            r"/Users/|/home/|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}|https?://",
            re.IGNORECASE,
        )
        for root, _, files in os.walk(SKILL):
            for name in files:
                if name.endswith(".md"):
                    with self.subTest(file=name):
                        hits = pattern.findall(read(os.path.join(root, name)))
                        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
