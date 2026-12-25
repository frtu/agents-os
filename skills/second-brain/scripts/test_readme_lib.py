import os
import tempfile
import unittest
from pathlib import Path

import readme_lib as rl
from _fixture import TempWorkspace


class SummariseTest(unittest.TestCase):
    def test_title_and_first_sentence(self):
        t, s = rl.summarise_text("---\na: b\n---\n\n# Plot\n\nA rented patch of soil, e.g. a raised bed. More.\n")
        self.assertEqual(t, "Plot")
        self.assertEqual(s, "A rented patch of soil, e.g. a raised bed.")

    def test_wikilinks_and_pipes_flattened(self):
        _, s = rl.summarise_text("# X\n\nUses [[seed-packet|Seed Packets]] and a | pipe for swaps.\n")
        self.assertNotIn("[[", s)
        self.assertNotIn("|", s)

    def test_truncates(self):
        _, s = rl.summarise_text("# X\n\n" + "word " * 100 + "\n", max_chars=50)
        self.assertLessEqual(len(s), 50)
        self.assertTrue(s.endswith("…"))

    def test_generated_backlink_not_in_summary(self):
        _, s = rl.summarise_text(rl.GENERATED_MARKER + "\n# T\n\nIntro text here, long enough to keep.\n\nPart of the **x** workspace.\n")
        self.assertEqual(s, "Intro text here, long enough to keep.")


class FillTest(unittest.TestCase):
    def test_unfilled_raises(self):
        with self.assertRaises(ValueError):
            rl.fill("{{A}} {{B}}", {"A": "1"})


class GeneratedTest(unittest.TestCase):
    def test_parse_generated_keeps_title_and_intro(self):
        text = rl.GENERATED_MARKER + "\n# Plots\n\nAll about plots.\nSecond line.\n\nPart of the **g** workspace.\n## Pages\n"
        self.assertTrue(rl.is_generated(text))
        self.assertEqual(rl.parse_generated(text), ("Plots", "All about plots.\nSecond line."))

    def test_hand_written_not_generated(self):
        self.assertFalse(rl.is_generated("# Tools\n\nHand-written.\n"))


class SectionsTest(unittest.TestCase):
    def test_insert_before_dependencies_and_replace(self):
        text = "# W\n\n## Layout\n\nx\n\n## Dependencies\n\n- none\n"
        once = rl.replace_sections(text, ["Product area", "Projects"], "## Product area\n\nA\n\n## Projects\n\nB\n", "## Dependencies")
        self.assertLess(once.index("## Product area"), once.index("## Dependencies"))
        twice = rl.replace_sections(once, ["Product area", "Projects"], "## Product area\n\nC\n\n## Projects\n\nD\n", "## Dependencies")
        self.assertEqual(twice.count("## Product area"), 1)
        self.assertIn("C", twice)
        self.assertNotIn("\nA\n", twice)

    def test_append_when_no_anchor(self):
        out = rl.replace_sections("# W\n", ["Projects"], "## Projects\n\nB\n", "## Dependencies")
        self.assertTrue(out.rstrip().endswith("B"))

    def test_marked_block_idempotent(self):
        once = rl.replace_marked_block("# Doc\n", "block one")
        self.assertIn(rl.BLOCK_START, once)
        again = rl.replace_marked_block(once, "block two")
        self.assertEqual(again.count(rl.BLOCK_START), 1)
        self.assertIn("block two", again)
        self.assertEqual(rl.replace_marked_block(again, "block two"), again)


class RenderTest(unittest.TestCase):
    def test_folder_readme(self):
        with TempWorkspace() as t:
            cfg = rl.load_config()
            folder = t.ws / "vault/wiki/product/features"
            text = rl.render_folder_readme(folder, "product", "garden-club", t.ws / "README.md",
                                           "Features", "What members can do.", cfg)
            self.assertTrue(rl.is_generated(text))
            self.assertIn("[[swap-day\\|Swap Day]]", text)
            self.assertIn("Has its own index: [Watering](watering/README.md)", text)
            self.assertIn("](../../../../README.md)", text)
            self.assertIn("## What does NOT belong here", text)

    def test_compact_table_for_many_nested(self):
        with TempWorkspace() as t:
            cfg = rl.load_config()
            folder = t.ws / "vault/wiki/projects/product-greenhouse"
            text = rl.render_folder_readme(folder, "projects", "garden-club", t.ws / "README.md",
                                           "Greenhouse", "Build it.", cfg)
            self.assertIn("| `visit-1/` | [[report-1]] |", text)

    def test_layout_bare_vault(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "wiki").mkdir()
            lay = rl.workspace_layout(d)
            self.assertEqual(lay["docs"], Path(d).resolve() / "docs")
            self.assertIsNone(rl.workspace_layout(os.path.join(d, "wiki")))


class ConfigTest(unittest.TestCase):
    def test_config_shape(self):
        cfg = rl.load_config()
        for c in rl.CATEGORIES:
            self.assertIn("section", cfg["categories"][c])
            self.assertIn("not_here", cfg["categories"][c])
        self.assertIn("{summary}", cfg["index_table"]["row"])


if __name__ == "__main__":
    unittest.main()
