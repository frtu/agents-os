# scan-es-template — usage

## Quick start

```bash
S=<skills-dir>/scan-es-template/scripts

# Scan a folder of ES templates; CSVs land in ./vault/raw/data/
$S/scan-es-template.sh <template-folder>

# Custom output folder
$S/scan-es-template.sh <template-folder> -o /tmp/out

# See what would be written, touch nothing
$S/scan-es-template.sh <template-folder> -o /tmp/out --dry-run

# Agent-readable report
$S/scan-es-template.sh <template-folder> -o /tmp/out --json

# Skip JSON files that are not templates (repeatable glob)
$S/scan-es-template.sh <template-folder> -o /tmp/out --exclude '*_sample.json'

# Rewrite even when the CSV is newer than the template
$S/scan-es-template.sh <template-folder> -o /tmp/out --force

# Run the unit tests
$S/scan-es-template.sh --test
```

## Options

| Option | Effect |
| --- | --- |
| `<template-folder>` | Folder containing `*.json` search templates. Required |
| `-o, --output-dir <dir>` | CSV output folder. Default `vault/raw/data` (relative to the current directory). Created if missing |
| `-x, --exclude <glob>` | Skip files whose name matches the glob (repeatable) |
| `-n, --dry-run` | Report only; writes nothing |
| `-f, --force` | Rewrite CSVs even when up to date |
| `--json` | Machine report on stdout: `{"summary": {...}, "results": [...], "output_dir": "..."}` |
| `-q, --quiet` | Suppress per-file progress lines (stderr) |

Environment: `SCAN_ES_TEMPLATE_OUTPUT` (default output folder, used when `-o` is not
passed), `SCAN_ES_TEMPLATE_PYTHON` (base interpreter, default `python3`).

## Output format

One CSV per template, named after the template file stem (`product_search.json` →
`product_search.csv`). Discovery reads every `*.json` in the folder minus `--exclude`
globs; a file that parses but has no top-level `query` (metadata, parameter samples)
is skipped as `skipped-not-template`. One row per (field × section) with the raw evidence merged from all clauses:

| Column | Meaning |
| --- | --- |
| `template_file` | Source template file name |
| `field` | ES field path exactly as written (`sku.keyword`, `locales.en.title`) |
| `field_type_hint` | Coarse type from the subfield suffix: `keyword` / `text` / `wildcard` / `prefix` / `exact` / `base` |
| `section` | `query` or `highlight` (clauses inside `highlight_query`) |
| `contexts` | where the clause sits: `should` / `must` / `filter` / `must_not` (comma-joined) |
| `kinds` | clause kinds on this field: `match`, `match_phrase`, `wildcard`, `term`, `terms`, `range`, `multi_match`, `distance_feature`, … |
| `fuzziness_values` | raw `fuzziness` values (`AUTO`, `1`, …) — empty when the clause never sets one |
| `operators` | match `operator` values (`and`, `or`) |
| `msm_values` | `minimum_should_match` values (`2<75%`, …) |
| `wildcards` | wildcard pattern shape: `*x*` (contains), `x*` (prefix), `*x` (suffix), `x` (exact pattern), `literal-*` (literal `*` inside a non-wildcard clause) |
| `multi_types` | `multi_match` `type` (`best_fields`, `phrase`, `phrase_prefix`, …) |
| `boosts` | boost values, including per-field `^N` boosts from multi_match |
| `parents` | `has_parent`/`has_child` type when the clause runs inside one |
| `clause_names` | the `_name` attributes (some repos tag clauses there, e.g. `.fuzzy` / `.blur`) |
| `clause_count` | how many clauses merged into this row |
| `mustache_params` | mustache variables the template consumes (query params, filters) |

The CSV holds **raw evidence only**. It deliberately does NOT contain a blur/fuzzy
verdict — an agent (or human) concludes that afterwards, e.g. "fuzzy" =
`fuzziness_values` non-empty; "blur" = `kinds` has `match`/`match_phrase` without
fuzziness; "wildcard" = `kinds` has `wildcard`.

## Statuses and exit codes

Per-file status (in the JSON report and the summary line):

| Status | Meaning | Follow-up |
| --- | --- | --- |
| `written` | CSV created/refreshed | none |
| `skipped-up-to-date` | CSV exists and is not older than the template | none; use `--force` to rewrite |
| `parse-error` | The template could not be reduced to valid JSON | Open the file; the JSON error names the position. Check for a mustache shape `es_template_lib` does not model yet, then extend the lib |
| `skipped-not-template` | Valid JSON without a top-level `query` (metadata, parameter sample) | none; add `--exclude` if a non-template has a `query` |

Exit codes: `0` = all templates scanned (skips allowed), `1` = at least one
parse-error, `2` = bad arguments (folder missing, no templates found).

## Reuse as a library

Other skills may import the atomic utils (README reuse option 4 — point at this
skill, do not copy):

```python
import sys; sys.path.insert(0, "<skills-dir>/scan-es-template/scripts")
import es_template_lib as lib

doc = lib.load_template("t.json")            # mustache-aware JSON load
clauses = lib.extract_clauses(doc)           # one dict per clause
rows = lib.summarize_clauses(clauses)        # one row per field × section
params = lib.gather_mustache_params(src)     # consumed template variables
```

Contracts worth knowing: `extract_clauses` returns only raw clause evidence (no
conclusions); `summarize_clauses` merges on (field, section); utils raise
`TemplateParseError` instead of exiting.
