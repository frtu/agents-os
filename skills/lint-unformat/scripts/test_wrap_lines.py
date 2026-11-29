#!/usr/bin/env python3
"""
Unit tests for wrap-lines.py.
Covers rendered width, atomic links, broken-link rejoin, block types, frontmatter
folded scalars, minimal diffs and idempotence.
"""

import importlib.util
import unittest
from pathlib import Path


def _load(name, filename):
	spec = importlib.util.spec_from_file_location(name, Path(__file__).parent / filename)
	mod = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(mod)
	return mod


wl = _load("wrap_lines", "wrap-lines.py")


def wrap(text, width=40):
	return wl.wrap_text(text, width)[0]


def widths(text):
	return [wl.text_width(l) for l in text.split('\n')]


class TestRenderedWidth(unittest.TestCase):
	def test_wikilink_counts_name_only(self):
		self.assertEqual(wl.text_width("[[a/very/long/path/page|Name]]"), 4)

	def test_escaped_pipe_alias(self):
		self.assertEqual(wl.text_width("[[path/page\\|Name]]"), 4)

	def test_wikilink_without_alias_counts_target(self):
		self.assertEqual(wl.text_width("[[page]]"), 4)

	def test_markdown_link_counts_text(self):
		self.assertEqual(wl.text_width("[doc](https://example.com/x/y/z)"), 3)

	def test_cjk_counts_two(self):
		self.assertEqual(wl.text_width("你好"), 4)


class TestSplitWords(unittest.TestCase):
	def test_spaces_inside_links_and_code_do_not_split(self):
		words = [w for w, _, _ in wl.split_words("see [[a b|c d]] and `x y` and [e f](u)")]
		self.assertEqual(words, ["see", "[[a b|c d]]", "and", "`x y`", "and", "[e f](u)"])

	def test_punctuation_stays_attached(self):
		words = [w for w, _, _ in wl.split_words("([[a|b]]), next")]
		self.assertEqual(words, ["([[a|b]]),", "next"])


class TestParagraphs(unittest.TestCase):
	def test_short_text_untouched(self):
		self.assertEqual(wrap("short line\n"), "short line\n")

	def test_long_line_wrapped_within_width(self):
		out = wrap("one two three four five six seven eight nine ten eleven twelve\n")
		self.assertTrue(all(w <= 40 for w in widths(out)))
		self.assertEqual(" ".join(out.split()), "one two three four five six seven eight nine ten eleven twelve")

	def test_long_wikilink_path_not_counted(self):
		line = "alpha [[some/really/long/folder/path/to/the/page|Page]] beta gamma\n"
		self.assertEqual(wrap(line), line)  # rendered width 27 <= 40

	def test_never_breaks_inside_link(self):
		out = wrap("aaaa bbbb cccc dddd eeee ffff [[path/x|a long link name here]] gggg\n")
		self.assertIn("[[path/x|a long link name here]]", out)

	def test_broken_link_rejoined_after(self):
		src = "aaaa bbbb cccc dddd eeee ffff gggg [[page|name\nwith break]] tail\n"
		out = wrap(src)
		self.assertIn("[[page|name with break]]", out)
		self.assertTrue(all(w <= 40 for w in widths(out)))

	def test_broken_link_rejoined_before_when_it_fits(self):
		out = wrap("short [[page|name\nbreak]] end\n")
		self.assertEqual(out, "short [[page|name break]] end\n")

	def test_minimal_diff_stops_carry(self):
		src = ("one two three four five six seven eight nine ten\n"
		       "x\n"
		       "fits fine here\n")
		out = wrap(src).split('\n')
		self.assertEqual(out[-2], "fits fine here")

	def test_hard_break_kept(self):
		out = wrap("aaaa bbbb cccc dddd eeee ffff gggg hhhh iiii  \nnext line\n")
		lines = out.split('\n')
		self.assertTrue(any(l.endswith("  ") for l in lines))
		self.assertIn("next line", lines)

	def test_idempotent(self):
		src = "one two three four five six seven eight nine ten eleven twelve thirteen\n"
		once = wrap(src)
		self.assertEqual(wrap(once), once)


class TestBlocks(unittest.TestCase):
	def test_list_continuation_indent(self):
		out = wrap("- one two three four five six seven eight nine ten eleven\n")
		lines = [l for l in out.split('\n') if l]
		self.assertTrue(lines[0].startswith("- "))
		self.assertTrue(all(l.startswith("  ") for l in lines[1:]))

	def test_checkbox_continuation_indent(self):
		out = wrap("- [ ] one two three four five six seven eight nine ten eleven\n")
		lines = [l for l in out.split('\n') if l]
		self.assertTrue(all(l.startswith("      ") for l in lines[1:]))

	def test_existing_continuation_indent_kept(self):
		src = "1. one two three four five six seven eight nine ten\n   eleven\n"
		lines = [l for l in wrap(src).split('\n') if l]
		self.assertTrue(all(l.startswith("   ") for l in lines[1:]))

	def test_blockquote_prefix_repeated(self):
		out = wrap("> one two three four five six seven eight nine ten eleven\n")
		self.assertTrue(all(l.startswith(">") for l in out.split('\n') if l))

	def test_new_list_item_not_merged(self):
		src = "- a\n- b\n"
		self.assertEqual(wrap(src), src)

	def test_untouched_blocks(self):
		long = "x " * 40
		src = (f"# {long}\n\n| {long} |\n|---|\n\n```\n{long}\n```\n\n<div>{long}</div>\n\n"
		       f"[ref]: https://example.com/{long.replace(' ', '')}\n")
		self.assertEqual(wrap(src), src)


class TestFrontmatter(unittest.TestCase):
	def test_folded_scalar_wrapped(self):
		src = ("---\nname: x\ndescription: >\n"
		       "  one two three four five six seven eight nine ten eleven twelve\n"
		       "version: 1\n---\nbody\n")
		out = wrap(src)
		fm = out.split('---')[1].split('\n')
		desc = [l for l in fm if l.startswith("  ")]
		self.assertGreater(len(desc), 1)
		self.assertTrue(all(wl.display_width(l) <= 40 for l in desc))
		self.assertIn("version: 1", out)

	def test_plain_value_not_wrapped_but_warned(self):
		src = "---\ndescription: '" + "word " * 20 + "'\n---\n"
		new, changed, warnings = wl.wrap_text(src, 40)
		self.assertEqual(new, src)
		self.assertTrue(any("not a folded scalar" in w for w in warnings))

	def test_duplicate_key_warned(self):
		src = "---\ndescription: a\ndescription: b\n---\n"
		self.assertTrue(any("duplicate key" in w for w in wl.wrap_text(src, 40)[2]))


if __name__ == '__main__':
	unittest.main()
