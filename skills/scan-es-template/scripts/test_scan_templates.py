#!/usr/bin/env python3
"""test_scan_templates — orchestrator tests: discovery, CSV writing, statuses, exit codes.

Run: scan-es-template.sh --test  (or python3 -m unittest discover -s scripts -p 'test_*.py')
"""

from __future__ import annotations

import csv
import io
import json
import json as _json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import scan_templates as orch
from test_es_template_lib import MUSTACHE_TEMPLATE, make_template


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        (self.folder / "product_search.json").write_text(make_template(), encoding="utf-8")
        (self.folder / "product_search_params_sample.json").write_text(
            "{}", encoding="utf-8")
        (self.folder / "notes.txt").write_text("nope", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_discovers_only_json(self):
        found = [p.name for p in orch.discover_templates(self.folder)]
        self.assertEqual(found, ["product_search.json", "product_search_params_sample.json"])

    def test_exclude_glob(self):
        found = [p.name for p in orch.discover_templates(self.folder, ["*_sample.json"])]
        self.assertEqual(found, ["product_search.json"])

    def test_csv_name_is_stem(self):
        target = orch.csv_path_for(self.folder / "product_search.json",
                                   self.folder / "out")
        self.assertEqual(target, self.folder / "out" / "product_search.csv")


class MainTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.folder = self.root / "templates"
        self.out = self.root / "vault" / "raw" / "data"
        self.folder.mkdir()
        (self.folder / "a.json").write_text(MUSTACHE_TEMPLATE, encoding="utf-8")
        (self.folder / "b.json").write_text(make_template(), encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = orch.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_writes_one_csv_per_template(self):
        code, _, _ = self.run_main([str(self.folder), "-o", str(self.out)])
        self.assertEqual(code, 0)
        csvs = sorted(p.name for p in self.out.glob("*.csv"))
        self.assertEqual(csvs, ["a.csv", "b.csv"])
        with (self.out / "a.csv").open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertTrue(rows)
        self.assertEqual(rows[0]["template_file"], "a.json")
        self.assertIn("fuzziness_values", rows[0])
        fields = {r["field"] for r in rows}
        self.assertIn("title.text", fields)
        nick = next(r for r in rows if r["field"] == "title.text")
        self.assertEqual(nick["fuzziness_values"], "AUTO")

    def test_second_run_skips_up_to_date(self):
        self.run_main([str(self.folder), "-o", str(self.out)])
        code, stdout, _ = self.run_main(
            [str(self.folder), "-o", str(self.out), "--json"])
        report = json.loads(stdout)
        self.assertEqual(report["summary"].get("skipped-up-to-date"), 2)

    def test_force_rewrites(self):
        self.run_main([str(self.folder), "-o", str(self.out)])
        code, stdout, _ = self.run_main(
            [str(self.folder), "-o", str(self.out), "--force", "--json"])
        report = json.loads(stdout)
        self.assertEqual(report["summary"].get("written"), 2)

    def test_dry_run_writes_nothing(self):
        code, stdout, _ = self.run_main(
            [str(self.folder), "-o", str(self.out), "--dry-run", "--json"])
        self.assertEqual(code, 0)
        self.assertFalse(self.out.exists() and any(self.out.glob("*.csv")))
        report = json.loads(stdout)
        self.assertEqual(report["summary"].get("written"), 2)

    def test_parse_error_exit_code(self):
        (self.folder / "bad.json").write_text('{"query": [', encoding="utf-8")
        code, stdout, _ = self.run_main(
            [str(self.folder), "-o", str(self.out), "--json"])
        self.assertEqual(code, 1)
        report = json.loads(stdout)
        self.assertEqual(report["summary"].get("parse-error"), 1)

    def test_non_template_json_is_skipped(self):
        (self.folder / "metadata.json").write_text(
            _json.dumps({"templates": []}), encoding="utf-8")
        code, stdout, _ = self.run_main(
            [str(self.folder), "-o", str(self.out), "--json"])
        self.assertEqual(code, 0)
        report = json.loads(stdout)
        self.assertEqual(report["summary"].get("skipped-not-template"), 1)
        self.assertFalse((self.out / "metadata.csv").exists())

    def test_missing_folder_exit_code(self):
        code, _, err = self.run_main([str(self.root / "nope")])
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err)

    def test_empty_folder_exit_code(self):
        empty = self.root / "empty"
        empty.mkdir()
        code, _, err = self.run_main([str(empty)])
        self.assertEqual(code, 2)
        self.assertIn("no template", err)


if __name__ == "__main__":
    unittest.main()
