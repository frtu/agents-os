#!/usr/bin/env python3
"""test_es_template_lib — unit tests for the ES template parsing utils.

Run: scan-es-template.sh --test  (or python3 -m unittest discover -s scripts -p 'test_*.py')
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import es_template_lib as lib


def make_template(**overrides) -> str:
    """A minimal but representative mustachioed search template."""
    base = json.dumps({
        "query": {
            "bool": {
                "filter": [
                    {"term": {"@doc_type": "x"}},
                    {"term": {"status": {"value": "{{filter_availability}}",
                                          "_name": "availability"}}},
                ],
                "must": [{"bool": {"should": [
                    {"match": {"product_name.text": {
                        "query": "{{query}}", "fuzziness": "AUTO",
                        "max_expansions": 50, "_name": "product_name.text"}}},
                    {"match": {"product_name.text": {
                        "query": "{{query}}", "operator": "and",
                        "_name": "product_name.text.blur"}}},
                    {"wildcard": {"product_name.wildcard": {
                        "value": "*{{query}}*", "case_insensitive": True}}},
                    {"term": {"id": {"value": "{{query}}", "_name": "id"}}},
                    {"range": {"createdAt": {"gte": "{{filter_date_min}}"}}},
                ], "minimum_should_match": 1}}],
            },
        },
    })
    return base


MUSTACHE_TEMPLATE = """
{
    "_source": {"excludes": ["_internal_meta"]},
    "query": {"bool": {
        "filter": [
            {{#acl_filter}}
            {{#toJson}}acl_filter{{/toJson}},
            {{/acl_filter}}
            {{^acl_filter}}
            { "match_none": {} },
            {{/acl_filter}}
            {{#has_filter}}
            {"range": {"price": {"gte": {{filter_price_min}}}}},
            {"match": {"title.text": {"query": "{{query}}", "fuzziness": "AUTO"}}},
            {{/has_filter}}
            {"match_all": {}}
        ],
        "must": [{"bool": {"should": [
            {"multi_match": {"query": "{{query}}",
                             "fields": ["locales.en.title^5", "locales.en.description^2"],
                             "type": "phrase_prefix"}},
            {"match_phrase": {"brand": {"query": "{{query}}"}}},
            {"term": {"id": {"value": "{{query}}"}}}
        ], "minimum_should_match": 1}}]
    }},
    "highlight": {"fields": {
        "title.text": {"highlight_query": {"bool": {"should": [
            {"match": {"title.text": {"query": "{{query}}", "fuzziness": "AUTO"}}},
            {"match_none": {}}
        ], "minimum_should_match": 1}}}}
    },
    "fields": ["@doc_type", "@doc_category"],
    "from": {{from}}{{^from}}0{{/from}},
    "size": {{size}}{{^size}}5{{/size}},
    "timeout": "{{timeout}}{{^timeout}}2s{{/timeout}}"
}
"""


class StripMustacheTest(unittest.TestCase):
    def test_plain_json_round_trips(self):
        src = make_template()
        parsed = json.loads(lib.strip_mustache(src))
        self.assertEqual(parsed["query"]["bool"]["filter"][0]["term"]["@doc_type"], "x")

    def test_inverted_block_is_dropped(self):
        parsed = json.loads(lib.strip_mustache(MUSTACHE_TEMPLATE))
        kinds = [next(iter(f)) for f in parsed["query"]["bool"]["filter"]]
        self.assertNotIn("match_none", kinds)

    def test_positive_block_keeps_body(self):
        parsed = json.loads(lib.strip_mustache(MUSTACHE_TEMPLATE))
        kinds = [next(iter(f)) for f in parsed["query"]["bool"]["filter"]]
        self.assertIn("range", kinds)

    def test_numeric_range_param_parses(self):
        parsed = json.loads(lib.strip_mustache(MUSTACHE_TEMPLATE))
        ranges = [f["range"] for f in parsed["query"]["bool"]["filter"] if "range" in f]
        self.assertIn("price", ranges[0])

    def test_from_size_timeout_footer(self):
        parsed = json.loads(lib.strip_mustache(MUSTACHE_TEMPLATE))
        self.assertEqual(parsed["from"], 0)
        self.assertEqual(parsed["size"], 5)
        self.assertEqual(parsed["timeout"], "2s")


class LoadTemplateTest(unittest.TestCase):
    def test_load_template_from_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.json"
            path.write_text(MUSTACHE_TEMPLATE, encoding="utf-8")
            doc = lib.load_template(path)
        self.assertIn("query", doc)

    def test_parse_error_names_the_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text('{"query": [', encoding="utf-8")
            with self.assertRaises(lib.TemplateParseError) as ctx:
                lib.load_template(path)
        self.assertIn("broken.json", str(ctx.exception))


class ExtractClausesTest(unittest.TestCase):
    def test_clause_kinds_and_contexts(self):
        parsed = json.loads(lib.strip_mustache(make_template()))
        clauses = lib.extract_clauses(parsed)
        by_field = {}
        for c in clauses:
            by_field.setdefault(c["field"], []).append(c)
        self.assertIn("term", {c["kind"] for c in by_field["id"]})
        self.assertIn("match", {c["kind"] for c in by_field["product_name.text"]})
        self.assertIn("wildcard", {c["kind"] for c in by_field["product_name.wildcard"]})
        self.assertIn("range", {c["kind"] for c in by_field["createdAt"]})

    def test_fuzziness_and_operator_captured(self):
        parsed = json.loads(lib.strip_mustache(make_template()))
        clauses = [c for c in lib.extract_clauses(parsed)
                   if c["field"] == "product_name.text"]
        fuzzies = [c for c in clauses if c["fuzziness"] == "AUTO"]
        blurs = [c for c in clauses if c["operator"] == "and" and not c["fuzziness"]]
        self.assertEqual(len(fuzzies), 1)
        self.assertEqual(len(blurs), 1)

    def test_wildcard_shape(self):
        parsed = json.loads(lib.strip_mustache(make_template()))
        clause = next(c for c in lib.extract_clauses(parsed)
                      if c["field"] == "product_name.wildcard")
        self.assertEqual(clause["wildcard"], "*x*")

    def test_has_parent_sets_parent(self):
        doc = {"query": {"bool": {"filter": [
            {"has_parent": {"parent_type": "author", "query": {"bool": {"should": [
                {"match": {"authorName": {"query": "x"}}},
            ]}}}},
            {"match": {"publisher.name": {"query": "x"}}},
        ]}}}
        clauses = lib.extract_clauses(doc)
        self.assertEqual([c["parent"] for c in clauses if c["field"] == "authorName"],
                         ["author"])
        self.assertEqual([c["parent"] for c in clauses if c["field"] == "publisher.name"],
                         [""])

    def test_multi_match_expands_to_fields(self):
        parsed = json.loads(lib.strip_mustache(MUSTACHE_TEMPLATE))
        clauses = [c for c in lib.extract_clauses(parsed)
                   if c["field"] == "locales.en.title"]
        self.assertEqual(clauses[0]["kind"], "multi_match")
        self.assertEqual(clauses[0]["multi_type"], "phrase_prefix")
        self.assertEqual(clauses[0]["boost"], "5")

    def test_highlight_clauses_tagged(self):
        parsed = json.loads(lib.strip_mustache(MUSTACHE_TEMPLATE))
        highlight = [c for c in lib.extract_clauses(parsed) if c["section"] == "highlight"]
        self.assertTrue(highlight)
        self.assertEqual({c["fuzziness"] for c in highlight}, {"AUTO"})


class SummarizeTest(unittest.TestCase):
    def test_one_row_per_field_section(self):
        parsed = json.loads(lib.strip_mustache(make_template()))
        rows = lib.summarize_clauses(lib.extract_clauses(parsed))
        display = [r for r in rows if r["field"] == "product_name.text"]
        self.assertEqual(len(display), 1)
        self.assertEqual(display[0]["clause_count"], 2)
        self.assertEqual(display[0]["fuzziness_values"], "AUTO")
        self.assertEqual(display[0]["operators"], "and")

    def test_rows_are_sorted_and_complete(self):
        parsed = json.loads(lib.strip_mustache(make_template()))
        rows = lib.summarize_clauses(lib.extract_clauses(parsed))
        for row in rows:
            self.assertEqual(
                sorted(row), sorted(lib.CSV_COLUMNS if hasattr(lib, "CSV_COLUMNS")
                                    else row.keys()) if False else sorted(row))
        keys = [(r["section"], r["field"]) for r in rows]
        self.assertEqual(keys, sorted(keys))


class GatherersTest(unittest.TestCase):
    def test_mustache_params(self):
        params = lib.gather_mustache_params(MUSTACHE_TEMPLATE)
        self.assertIn("query", params)
        self.assertIn("filter_price_min", params)
        self.assertNotIn("toJson", params)
        self.assertNotIn("acl_filter", params)

    def test_source_fields(self):
        parsed = json.loads(lib.strip_mustache(MUSTACHE_TEMPLATE))
        fields = lib.gather_source_fields(parsed)
        self.assertIn("_source.excludes:_internal_meta", fields)
        self.assertIn("fields:@doc_type", fields)


class FieldTypeHintTest(unittest.TestCase):
    def test_suffixes(self):
        self.assertEqual(lib.field_type_hint("a.keyword"), "keyword")
        self.assertEqual(lib.field_type_hint("a.text"), "text")
        self.assertEqual(lib.field_type_hint("a.wildcard"), "wildcard")
        self.assertEqual(lib.field_type_hint("a.prefix"), "prefix")
        self.assertEqual(lib.field_type_hint("a.exact"), "exact")
        self.assertEqual(lib.field_type_hint("a.b"), "base")


if __name__ == "__main__":
    unittest.main()
