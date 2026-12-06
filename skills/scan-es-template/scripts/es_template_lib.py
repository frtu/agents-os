#!/usr/bin/env python3
"""
es_template_lib — atomic utils for parsing Elasticsearch search templates.

Each function does one action:

- strip_mustache(src)          mustache block/variable handling -> pure JSON text
- load_template(path)          template file -> parsed dict (raises TemplateParseError)
- extract_clauses(doc)         parsed template -> list of clause dicts (field, kind, ...)
- summarize_clauses(clauses)   clause list -> one row per field (query_section, kinds, ...)
- gather_mustache_params(src)  raw source -> sorted list of mustache parameter names
- gather_source_fields(doc)    parsed template -> fields the consumer reads back (_source/fields)

Pure functions: text/dict in, text/dict out. No I/O except load_template.
Utils raise; the orchestrator turns errors into statuses.

Types are inferred ONLY from clause shape and subfield suffixes (keyword, text,
wildcard, prefix, exact), never from a producer mapping: this scanner reads the
query-side template alone.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

# Query clause kinds this scanner recognises, mapped to a short type hint.
CLAUSE_KINDS = (
    "match",
    "match_phrase",
    "match_bool_prefix",
    "multi_match",
    "wildcard",
    "prefix",
    "fuzzy",
    "term",
    "terms",
    "query_string",
    "distance_feature",
    "exists",
    "ids",
    "range",
    "has_child",
    "has_parent",
    "nested",
)

# multi_match `type` values that behave like phrase queries.
PHRASE_TYPES = {"phrase", "phrase_prefix"}

_VAR_TOKEN = re.compile(r"\{\{[^}]*\}\}")
_BLOCK_TOKEN = re.compile(r"\{\{(\^|#|/)?([^}]*?)\}\}")


class TemplateParseError(ValueError):
    """Raised when a template cannot be reduced to valid JSON."""


# --------------------------------------------------------------------------- #
# Mustache handling
# --------------------------------------------------------------------------- #


def strip_mustache(src: str) -> str:
    """Return template source with mustache sections resolved to valid JSON.

    Inverted sections ({{^x}}...{{/x}}) are dropped; positive sections
    ({{#x}}...{{/x}}) keep their body (the renderer may emit it). Remaining
    variables become neutral literals so the JSON parses.
    """
    src = re.sub(r"\{\{#toJson\}\}[\w.]+\{\{/toJson\}\}", '{"exists": {"field": "x"}}', src)
    src = _preresolve_known_params(src)
    out: list[str] = []
    stack: list[tuple[int, bool, str]] = []  # (out_pos, positive, name)
    i, n = 0, len(src)
    while i < n:
        m = _BLOCK_TOKEN.match(src, i)
        if not m:
            out.append(src[i])
            i += 1
            continue
        tag, name = m.group(1), m.group(2).strip()
        if tag == "^":
            stack.append((len(out), False, name))
        elif tag == "#":
            stack.append((len(out), True, name))
        else:  # closing tag
            if stack and stack[-1][2] == name:
                pos, positive, _ = stack.pop()
                if not positive:
                    del out[pos:]
            # unmatched close: drop the token
        i = m.end()
    src = "".join(out)
    src = _QUOTE_VAR.sub(lambda m: '"' + m.group(1) + "X" + m.group(2) + '"', src)
    src = _VALUE_VAR.sub(lambda m: ": 0", src)     # ": {{var}}" -> ": 0"
    src = _BARE_VAR.sub(r"0", src)                 # leftovers -> 0
    src = re.sub(r",\s*([}\]])", r"\1", src)       # trailing commas
    src = re.sub(r"\[\s*,", "[", src)              # leading commas in arrays
    return src


_PRESET_PARAMS = (
    # "value or default" idiom: {{x}}{{^x}}default{{/x}} -> default
    # (e.g. "size": {{size}}{{^size}}10{{/size}} -> "size": 10)
    (re.compile(r"\{\{\s*([\w.]+)\s*\}\}\{\{\^\s*\1\s*\}\}([^{}]*)\{\{/\s*\1\s*\}\}"), r"\2"),
    # numeric range bounds: quoted or bare, with or without a trailing comma
    (re.compile(r'"(gte|gt|lte|lt)":\s*"?\{\{[^}]*\}\}"?'), '"0": 0'),
    # bare mustache as a whole object value after "value": (booleans, lists)
    (re.compile(r'"value":\s*\{\{[^}]*\}\}'), '"value": 0'),
    # any other bare mustache as a whole value: ": {{var}}" or "[ {{var}} ]"
    (re.compile(r":\s*\{\{[^}]*\}\}"), ": 0"),
)

_QUOTE_VAR = re.compile(r'"([^"]*)\{\{[^}]*\}\}([^"]*)"')
_VALUE_VAR = re.compile(r":\s*\{\{[^}]*\}\}")
_BARE_VAR = re.compile(r"\{\{[^}]*\}\}")


def _preresolve_known_params(src: str) -> str:
    """Resolve value-or-default params, range bounds and bare values before block stripping."""
    for pattern, replacement in _PRESET_PARAMS:
        src = pattern.sub(replacement, src)
    return src


def load_template(path: Path | str) -> dict:
    """Read a template file and return the parsed JSON dict.

    `a.json` -> dict. Raises TemplateParseError (with file and position) on
    invalid JSON, FileNotFoundError on a missing path.
    """
    path = Path(path)
    src = path.read_text(encoding="utf-8")
    try:
        return json.loads(strip_mustache(src))
    except json.JSONDecodeError as exc:
        raise TemplateParseError(f"{path.name}: {exc}") from exc


# --------------------------------------------------------------------------- #
# Clause extraction
# --------------------------------------------------------------------------- #


def extract_clauses(doc: dict) -> list[dict]:
    """Walk a parsed template query and return one dict per clause on a field.

    Each dict carries raw evidence only:
      field        the ES field path exactly as written (e.g. sku.keyword)
      kind         clause kind (match, term, wildcard, multi_match, ...)
      context      should | must | filter | must_not
      parent       has_parent type when the clause runs inside one, else ""
      fuzziness    the fuzziness value when the clause sets one, else ""
      operator     the match operator when set ("and"/"or"), else ""
      msm          minimum_should_match when set, else ""
      wildcard     wildcard pattern shape ("*x*", "*x", "x*") when the value
                   or the clause kind is a wildcard, else ""
      multi_type   multi_match `type` when set, else ""
      boost        boost value when set, else ""
      clause_name  the _name attribute when set, else ""
      section      "query" | "highlight" (highlight_query clauses are evidence too)
    """
    clauses: list[dict] = []
    _walk(doc.get("query", {}), "should", "", "query", clauses)
    highlight = doc.get("highlight")
    if isinstance(highlight, dict) and isinstance(highlight.get("fields"), dict):
        for spec in highlight["fields"].values():
            if isinstance(spec, dict) and "highlight_query" in spec:
                _walk(spec["highlight_query"], "highlight_query", "", "highlight", clauses)
    return clauses


def _walk(node, ctx: str, parent: str, section: str, clauses: list[dict]) -> None:
    if isinstance(node, dict):
        for key, val in node.items():
            next_parent, next_ctx, next_section = parent, ctx, section
            if key in ("has_parent", "has_child") and isinstance(val, dict):
                # the inner query runs against the parent/child document
                inner_ctx = None  # markers kept for readability; not used further
                inner_type = str(val.get("parent_type") or val.get("child_type") or "")
                if isinstance(val.get("query"), (dict, list)):
                    _walk(val["query"], ctx, inner_type, section, clauses)
                continue
            if key in ("should", "must", "filter", "must_not") and isinstance(val, list):
                next_ctx = key
            if key == "highlight" and isinstance(val, dict):
                next_section = "highlight"
            if key in CLAUSE_KINDS and key not in ("has_parent", "has_child") \
                    and isinstance(val, dict):
                _record_clauses(key, val, ctx, parent, section, clauses)
            if isinstance(val, (dict, list)):
                _walk(val, next_ctx, next_parent, next_section, clauses)
    elif isinstance(node, list):
        for item in node:
            _walk(item, ctx, parent, section, clauses)


def _record_clauses(kind: str, spec: dict, ctx: str, parent: str,
                    section: str, clauses: list[dict]) -> None:
    """Append one clause dict per field inside a single clause spec."""
    if kind == "multi_match":
        for entry in spec.get("fields", []):
            if not isinstance(entry, str):
                continue
            field, _, caret_boost = entry.partition("^")
            clause = _clause_dict(field, kind, ctx, parent, section, spec)
            if caret_boost:
                clause["boost"] = caret_boost
            clauses.append(clause)
        return
    # distance_feature/exists name a `field`, not a query on it
    if kind in ("distance_feature", "exists"):
        field = spec.get("field", "")
        if field:
            clauses.append(_clause_dict(field, kind, ctx, parent, section, spec))
        return
    for field, sub in spec.items():
        if field.startswith("_") or not isinstance(sub, dict):
            continue
        clauses.append(_clause_dict(field, kind, ctx, parent, section, sub))


def _clause_dict(field: str, kind: str, ctx: str, parent: str, section: str,
                 spec: dict) -> dict:
    value = spec.get("value")
    wildcard = ""
    if kind == "wildcard":
        pattern = value if isinstance(value, str) else ""
        if pattern.startswith("*") and pattern.endswith("*") and len(pattern) >= 2:
            wildcard = "*x*"
        elif pattern.startswith("*"):
            wildcard = "*x"
        elif pattern.endswith("*"):
            wildcard = "x*"
        else:
            wildcard = "x"
    elif isinstance(value, str) and "*" in value:
        wildcard = "literal-*"
    fuzziness = spec.get("fuzziness")
    return {
        "field": field,
        "kind": kind,
        "context": ctx,
        "parent": parent,
        "fuzziness": str(fuzziness) if fuzziness is not None else "",
        "operator": str(spec.get("operator", "")),
        "msm": str(spec.get("minimum_should_match", "")),
        "wildcard": wildcard,
        "multi_type": str(spec.get("type", "")),
        "boost": str(spec.get("boost", "")),
        "clause_name": str(spec.get("_name", "")),
        "section": section,
    }


# --------------------------------------------------------------------------- #
# Summaries
# --------------------------------------------------------------------------- #


def summarize_clauses(clauses: list[dict]) -> list[dict]:
    """Collapse clause dicts into one row per field+section, evidence merged.

    One row per (field, section) with:
      field, section, contexts, kinds, fuzziness_values, operators, msm_values,
      wildcards, multi_types, boosts, parents, clause_names, clause_count.
    Every value is the sorted, de-duplicated set of raw evidence from the
    clauses — the caller decides what to conclude from it.
    """
    merged: dict[tuple[str, str], dict] = {}
    for clause in clauses:
        key = (clause["field"], clause["section"])
        row = merged.setdefault(key, {
            "field": clause["field"],
            "section": clause["section"],
            "contexts": set(), "kinds": set(), "fuzziness_values": set(),
            "operators": set(), "msm_values": set(), "wildcards": set(),
            "multi_types": set(), "boosts": set(), "parents": set(),
            "clause_names": set(), "clause_count": 0,
        })
        row["clause_count"] += 1
        row["contexts"].add(clause["context"])
        row["kinds"].add(clause["kind"])
        if clause["fuzziness"]:
            row["fuzziness_values"].add(clause["fuzziness"])
        if clause["operator"]:
            row["operators"].add(clause["operator"])
        if clause["msm"]:
            row["msm_values"].add(clause["msm"])
        if clause["wildcard"]:
            row["wildcards"].add(clause["wildcard"])
        if clause["multi_type"]:
            row["multi_types"].add(clause["multi_type"])
        if clause["boost"]:
            row["boosts"].add(clause["boost"])
        if clause["parent"]:
            row["parents"].add(clause["parent"])
        if clause["clause_name"]:
            row["clause_names"].add(clause["clause_name"])
    result = []
    for row in merged.values():
        result.append({
            "field": row["field"],
            "section": row["section"],
            "contexts": ",".join(sorted(row["contexts"])),
            "kinds": ",".join(sorted(row["kinds"])),
            "fuzziness_values": ",".join(sorted(row["fuzziness_values"])),
            "operators": ",".join(sorted(row["operators"])),
            "msm_values": ",".join(sorted(row["msm_values"])),
            "wildcards": ",".join(sorted(row["wildcards"])),
            "multi_types": ",".join(sorted(row["multi_types"])),
            "boosts": ",".join(sorted(row["boosts"])),
            "parents": ",".join(sorted(row["parents"])),
            "clause_names": ",".join(sorted(row["clause_names"])),
            "clause_count": row["clause_count"],
        })
    result.sort(key=lambda r: (r["section"], r["field"]))
    return result


def field_type_hint(field: str) -> str:
    """Infer a coarse type from the field path's subfield suffix.

    `x.keyword` -> keyword, `x.text` -> text, `x.wildcard` -> wildcard,
    `x.prefix` -> prefix, `x.exact` -> exact. Base field -> base.
    """
    suffix = field.rsplit(".", 1)[-1]
    if suffix in ("keyword", "text", "wildcard", "prefix", "exact"):
        return suffix
    return "base"


def gather_mustache_params(src: str) -> list[str]:
    """Return the sorted unique mustache variable names the template consumes.

    Block/section tags ({{#x}}, {{^x}}, {{/x}}) are not parameters; neither is
    the {{#toJson}}...{{/toJson}} wrapper.
    """
    names = set()
    for m in re.finditer(r"\{\{(#|\^|/)?([^}]+)\}\}", src):
        if m.group(1):
            continue
        name = m.group(2).strip()
        if name and name != "toJson":
            names.add(name)
    return sorted(names)


def gather_source_fields(doc: dict) -> list[str]:
    """Return fields the template reads back: _source includes/excludes + fields."""
    fields: set[str] = set()
    source = doc.get("_source", {})
    for key in ("includes", "excludes"):
        for entry in source.get(key, []) if isinstance(source, dict) else []:
            fields.add(f"_source.{key}:{entry}")
    if isinstance(doc.get("fields"), list):
        for entry in doc["fields"]:
            if isinstance(entry, str):
                fields.add(f"fields:{entry}")
    return sorted(fields)
