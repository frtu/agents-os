"""Tests for arch_lib. Run: ./architecture-reverse-engineering.sh --test"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import arch_lib as lib

SKILL_DIR = Path(__file__).resolve().parent.parent
SIGNALS = SKILL_DIR / "config" / "signals.json"
TEMPLATE = SKILL_DIR / "references" / "templates" / "component-diagram.md"


def compiled() -> lib.Compiled:
    return lib.compile_signals(lib.load_signals(SIGNALS))


class ShippedConfigTest(unittest.TestCase):
    def test_signals_parse_and_compile(self):
        data = lib.load_signals(SIGNALS)
        c = lib.compile_signals(data)
        self.assertTrue(c.categories)
        self.assertIn(".env", c.skip_files)

    def test_every_rule_documents_a_field(self):
        data = json.loads(SIGNALS.read_text(encoding="utf-8"))
        for key in data["rules"]:
            self.assertIn(key, data, f"rules documents unknown field {key}")

    def test_template_has_required_headings(self):
        heads = lib.template_headings(TEMPLATE.read_text(encoding="utf-8"))
        self.assertIn("component diagram", heads)
        self.assertIn("runtime specs", heads)


class SignalsTest(unittest.TestCase):
    def test_missing_keys(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.json"
            p.write_text('{"version": 1}', encoding="utf-8")
            with self.assertRaises(lib.SignalsError):
                lib.load_signals(p)

    def test_bad_regex_named(self):
        data = lib.load_signals(SIGNALS)
        data["categories"]["cache"]["patterns"].append("(")
        with self.assertRaisesRegex(lib.SignalsError, "categories.cache.patterns"):
            lib.compile_signals(data)

    def test_merge_appends(self):
        base = lib.load_signals(SIGNALS)
        merged = lib.merge_signals(base, {
            "categories": {"cache": {"patterns": ["acme-cache"]},
                           "acme-peer": {"bucket": "downstream-peer", "patterns": ["acme-client"]}},
            "skip_dirs": ["generated"]})
        self.assertIn("acme-cache", merged["categories"]["cache"]["patterns"])
        self.assertIn("\\bredis\\b", merged["categories"]["cache"]["patterns"])
        self.assertIn("acme-peer", merged["categories"])
        self.assertIn("generated", merged["skip_dirs"])
        self.assertNotIn("acme-cache", base["categories"]["cache"]["patterns"])


class FilesTest(unittest.TestCase):
    def test_glob_matches(self):
        self.assertTrue(lib.glob_matches("a/b/Dockerfile", "Dockerfile"))
        self.assertTrue(lib.glob_matches("helm/values.yaml", "helm/*"))
        self.assertTrue(lib.glob_matches("deploy/helm/values.yaml", "helm/*"))
        self.assertFalse(lib.glob_matches("src/helmet.kt", "helm/*"))

    def test_file_kind_order(self):
        c = compiled()
        self.assertEqual(lib.file_kind("package.json", c), "manifest")
        self.assertEqual(lib.file_kind("openapi.yaml", c), "contract")
        self.assertEqual(lib.file_kind("src/application.yml", c), "config")
        self.assertEqual(lib.file_kind("src/A.kt", c), "source")
        self.assertIsNone(lib.file_kind("LICENSE", c))


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.c = compiled()

    def test_redact(self):
        key = self.c.secret_key
        self.assertEqual(lib.redact("  password: hunter2", key), "password: <redacted>")
        self.assertEqual(lib.redact("api_key=abc", key), "api_key=<redacted>")
        self.assertEqual(lib.redact("password: ${DB_PASS}", key), "password: ${DB_PASS}")
        self.assertEqual(lib.redact("url: jdbc:postgresql://db", key), "url: jdbc:postgresql://db")

    def test_scan_text_tiers_and_lines(self):
        text = "redis:\n  host: cache\nredis.port: 6379\ntoken: x\n"
        hits = lib.scan_text(text, "application.yml", "config", self.c)
        redis = [h for h in hits if h.category == "cache"]
        self.assertEqual(len(redis), 1)
        self.assertEqual(redis[0].lines, [1, 3])
        self.assertEqual(redis[0].tier, "confident")
        token = [h for h in hits if h.category == "auth" and h.match == "token"]
        self.assertEqual(token[0].tier, "flag")
        self.assertEqual(token[0].snippet, "token: <redacted>")

    def test_scope_respected(self):
        hits = lib.scan_text("@RestController", "README.md", "docs", self.c)
        self.assertFalse([h for h in hits if h.category == "endpoint"])

    def test_known_noise(self):
        hits = lib.scan_text("see https://example.com/x", "a.yml", "config", self.c)
        self.assertFalse([h for h in hits if h.category == "peer-url"])

    def test_extract_specs(self):
        specs = lib.extract_specs("FROM --platform=linux/amd64 node:20-alpine\nCOPY . /app\n",
                                  "Dockerfile", self.c)
        values = {(s.spec, s.value) for s in specs}
        self.assertIn(("base-image", "node:20-alpine"), values)
        self.assertIn(("image-copy", ". /app"), values)


class DocumentsTest(unittest.TestCase):
    MD = "# T\n\n## Summary\n\nSee `src/a.kt:12` and `build.gradle.kts`, not `1.2.3` or `--json`.\n" \
         "```mermaid\nflowchart TB\n  A[x]\n```\n## Runtime specs [table]\n"

    def test_doc_headings(self):
        self.assertEqual(lib.doc_headings(self.MD), ["summary", "runtime specs"])

    def test_mermaid_blocks(self):
        blocks = lib.mermaid_blocks(self.MD)
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0][0], 7)

    def test_cited_paths(self):
        self.assertEqual([p for _, p in lib.cited_paths(self.MD)], ["src/a.kt", "build.gradle.kts"])

    def test_cited_refs_and_line(self):
        refs = lib.cited_refs("`src/a.kt:12-40` `orders.created` `--json`\n```\n`in fence`\n```\n")
        self.assertEqual([(s, p) for _, s, p in refs],
                         [("src/a.kt:12-40", "src/a.kt"), ("orders.created", "orders.created"),
                          ("--json", None)])
        self.assertEqual([lib.cited_line(t) for t in ("a.kt:12", "a.kt:12-40", "a.kt:3,9", "a.kt")],
                         [12, 40, 9, None])

    def test_is_literal(self):
        yes = ["orders.created", "customers_connect", "kafka:29092", "APP_DB_USER",
               "debezium/connect:2.5", "flink:2.1.0-scala_2.12-java21", "xpack.security.enabled=false"]
        no = ["orders", "1.2.3", "v2.5.0", ":8083", "8.15", "--json", "<table>_connect", "inventory.*",
              "a b", "${DB_USER}", "http://x.io/a", "x(y)"]
        self.assertEqual([t for t in yes if not lib.is_literal(t)], [])
        self.assertEqual([t for t in no if lib.is_literal(t)], [])

    def test_repo_corpus(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.yml").write_text("topic: orders.created\n", encoding="utf-8")
            (root / ".env").write_text("DB_USER_NAME=s3cr3t-value\n# KIBANA_PASS=old-value\n", encoding="utf-8")
            (root / "doc.md").write_text("`orders.deleted`\n", encoding="utf-8")
            (root / "old.md").write_text(f"> ⚠ {lib.GENERATED_MARK}.\n`orders.updated`\n",
                                         encoding="utf-8")
            corpus = lib.repo_corpus(root, lib.compile_signals(lib.load_signals(SIGNALS)),
                                     exclude=root / "doc.md")
        self.assertIn("orders.created", corpus)
        self.assertIn("DB_USER_NAME", corpus)
        self.assertIn("KIBANA_PASS", corpus)
        for absent in ("s3cr3t-value", "old-value", "orders.deleted", "orders.updated"):
            self.assertNotIn(absent, corpus)


class MermaidTest(unittest.TestCase):
    def codes(self, text):
        return sorted(f.code for f in lib.lint_mermaid(text))

    def test_clean(self):
        text = ('flowchart TB\n subgraph S["Svc"]\n  api(["API (v1)"]) -->|GET /x (json)| db[(Orders)]\n'
                ' end\n classDef store fill:#fff\n class db store\n')
        self.assertEqual(self.codes(text), [])

    def test_findings(self):
        text = "flowchart TB\n subgraph S\n  a[Peer (x)] -->|f| b[B]\n  b[Other]\n  c:::nope\n"
        self.assertEqual(self.codes(text), ["DUP_ID", "UNBALANCED", "UNKNOWN_CLASS", "UNQUOTED_CHARS"])

    def test_label_text_not_parsed_as_node(self):
        self.assertEqual(self.codes('flowchart TB\n a["see b[x]"] -->|f| b[B]\n'), [])

    def test_edge_lints(self):
        text = ('flowchart TB\n subgraph UP["Up"]\n  op(["Operator"])\n end\n'
                ' subgraph SVC["Svc"]\n  api["API"]\n end\n'
                '  op -->|CLI| SVC\n'          # edge into a subgraph
                '  api --> db[(DB)]\n'          # no label
                '  api --- job["Job"]\n'        # containment link
                '  ghost["Peer"] -.->|x| api\n'
                '  classDef inferred fill:#fee\n class ghost inferred\n')
        self.assertEqual(self.codes(text),
                         ["EDGE_TO_SUBGRAPH", "INFERRED_UNMARKED", "UNDIRECTED_EDGE", "UNLABELLED_EDGE"])

    def test_edge_lints_clean_forms(self):
        text = ('flowchart TB\n  a["A"] -- text label --> b["B"]\n'
                '  a -. dotted text .-> c["C"]\n'
                '  a & b -->|"x.(p|q)"| d[("D")]\n'
                '  e["⚠ Maybe"]:::inferred -.->|clue| a\n'
                '  f["⚠ Other"] -->|y| a\n'
                '  classDef inferred fill:#fee\n class f inferred\n')
        self.assertEqual(self.codes(text), [])


if __name__ == "__main__":
    unittest.main()
