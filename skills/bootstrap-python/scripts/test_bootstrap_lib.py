"""Tests for bootstrap_lib. run: python3 -m unittest discover -s scripts -p 'test_*.py'"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import bootstrap_lib as lib

VALUES = {"PROJECT_NAME": "my-tool", "PACKAGE": "app"}


class NamingTest(unittest.TestCase):
    def test_valid_names(self):
        for name in ("tool", "my-tool", "a1-b2"):
            self.assertEqual(lib.validate_project_name(name), name)

    def test_invalid_names(self):
        for name in ("My-Tool", "my_tool", "-x", "x-", "1tool", ""):
            with self.assertRaises(ValueError):
                lib.validate_project_name(name)

    def test_package(self):
        self.assertEqual(lib.package_from_name("my-tool"), "my_tool")
        self.assertEqual(lib.validate_package("my_tool"), "my_tool")
        with self.assertRaises(ValueError):
            lib.validate_package("my-tool")

    def test_title(self):
        self.assertEqual(lib.title_from_name("my-tool"), "My Tool")


class PathTest(unittest.TestCase):
    def test_dot_prefix(self):
        self.assertEqual(lib.map_template_path(Path("dot-gitignore"), VALUES), Path(".gitignore"))
        self.assertEqual(lib.map_template_path(Path("dot-env.example"), VALUES), Path(".env.example"))

    def test_package_and_project_segments(self):
        self.assertEqual(lib.map_template_path(Path("__PACKAGE__/__main__.py"), VALUES),
                         Path("app/__main__.py"))
        self.assertEqual(lib.map_template_path(Path("specs/001-__PROJECT__/spec.md"), VALUES),
                         Path("specs/001-my-tool/spec.md"))

    def test_dunder_files_untouched(self):
        self.assertEqual(lib.map_template_path(Path("tests/__init__.py"), VALUES),
                         Path("tests/__init__.py"))


class RenderTest(unittest.TestCase):
    def test_render(self):
        self.assertEqual(lib.render_text("name = {{PROJECT_NAME}}", VALUES), "name = my-tool")

    def test_leaves_other_brackets(self):
        text = "# [FEATURE NAME] YYYY-MM-DD {x}"
        self.assertEqual(lib.render_text(text, VALUES), text)

    def test_unknown_placeholder_fails(self):
        with self.assertRaises(lib.TemplateError):
            lib.render_text("{{NOPE}}", VALUES)


class SectionTest(unittest.TestCase):
    TEXT = "a\n{{#API}}\nweb {{PACKAGE}}\n{{/API}}\n{{^API}}\ncli\n{{/API}}\nz\n"

    def test_true_keeps_hash_block(self):
        self.assertEqual(lib.render_text(self.TEXT, VALUES, {"API": True}), "a\nweb app\nz\n")

    def test_false_keeps_caret_block(self):
        self.assertEqual(lib.render_text(self.TEXT, VALUES, {"API": False}), "a\ncli\nz\n")

    def test_nested(self):
        text = "{{#A}}\n{{^B}}\nx\n{{/B}}\ny\n{{/A}}\n"
        self.assertEqual(lib.render_sections(text, {"A": True, "B": False}), "x\ny\n")
        self.assertEqual(lib.render_sections(text, {"A": False, "B": False}), "")

    def test_errors(self):
        for text in ("{{#NOPE}}\nx\n{{/NOPE}}\n", "{{#API}}\nx\n", "x\n{{/API}}\n",
                     "inline {{#API}} marker\n"):
            with self.assertRaises(lib.TemplateError, msg=text):
                lib.render_sections(text, {"API": True})

    def test_find_sections(self):
        self.assertEqual(lib.find_sections(self.TEXT), {"API"})
        self.assertEqual(lib.find_placeholders(self.TEXT), {"PACKAGE"})


class WriteTest(unittest.TestCase):
    def test_write_atomic_and_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib.write_atomic(root / "a" / "b.txt", "hi")
            (root / ".DS_Store").write_text("x")
            self.assertEqual((root / "a" / "b.txt").read_text(), "hi")
            self.assertEqual(lib.list_templates(root), [Path("a/b.txt")])

    def test_write_atomic_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib.write_atomic(root / "plain.md", "x")
            lib.write_atomic(root / "start.sh", "#!/bin/sh\n", executable=True)
            self.assertEqual((root / "plain.md").stat().st_mode & 0o777, 0o644)
            self.assertEqual((root / "start.sh").stat().st_mode & 0o777, 0o755)


if __name__ == "__main__":
    unittest.main()
