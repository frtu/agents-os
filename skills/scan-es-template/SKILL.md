---
name: scan-es-template
description: >
  Scan Elasticsearch search templates (mustache query templates) and produce 
  one CSV per template listing every queried field with its raw match evidence: 
  clause kinds (match/wildcard/term/multi_match/range), fuzziness values, operators,
  minimum_should_match, wildcard shapes, multi_match types, boosts, contexts
  (should/must/filter/must_not), _name tags and consumed mustache parameters.
  The CSV holds raw evidence only — deciding "this field is fuzzy" or "this is
  blur" from it is the caller's step. Use when the user says "scan the ES
  templates", "extract the fields from search templates", "which fields are
  fuzzy or blur", "create a field CSV per template", or hands over a folder of
  Elasticsearch templates to inventory. For producer index mappings (the index
  template's own mapping), this is not the skill — it reads query-side search
  templates.
allowed-tools: Bash(*scan-es-template/scripts/scan-es-template.sh*) Read Glob Grep
version: 0.1.0
---

# Scan ES Templates

Turn a folder of Elasticsearch search templates into one CSV per template: every
queried field, its type hint, and the **raw evidence** a reader needs to judge
the match mode (fuzzy, blur, wildcard, exact, phrase, range). The scripts never
conclude — they extract; the judgement step stays with the agent.

The scanner is mustache-aware: inverted sections are dropped, positive sections
kept, and standard parameters (`from`, `size`, `timeout`, range bounds,
`toJson` wrappers) neutralised so the JSON parses without a renderer.

## Files

| File | Load when |
| --- | --- |
| `scripts/scan-es-template.sh` | Always: the single entry point (`--test`, `--help`). Stdlib Python, nothing to install |
| `references/usage.md` | You need a column's exact meaning, the status vocabulary, exit codes, or want to reuse the utils as a library |

Don't read the Python sources to run the skill: `--help` and
`references/usage.md` are enough.

## Output

| Aspect | Value |
| --- | --- |
| Location | `-o <dir>`, default `./vault/raw/data/` (created if missing). When the caller runs from a vault workspace this lands the CSVs with the other raw data |
| Naming | One CSV per template: `product_search.json` → `product_search.csv` |
| Columns | `template_file, field, field_type_hint, section, contexts, kinds, fuzziness_values, operators, msm_values, wildcards, multi_types, boosts, parents, clause_names, clause_count, mustache_params` — see `references/usage.md` for the exact meaning of each |

## Process

1. **Resolve the template folder.** It is the folder containing the `*.json`
   search templates (e.g. `templates/search/` in a templates repo). Ask only if the user's target is ambiguous (a repo with
   several template folders).

2. **Scan.**

   ```bash
   <skills-dir>/scan-es-template/scripts/scan-es-template.sh "<template-folder>" -o "<output-dir>" --json
   ```

   - Pass `--exclude '<glob>'` (repeatable) for JSON files in that folder that
     are not templates but do carry a top-level `query`. Files without one
     are skipped on their own as `skipped-not-template`.
   - Exit `2`: not a directory or no templates found — report the stderr line and stop.
   - Exit `1`: at least one `parse-error` — the JSON report names each failing
     file and the JSON position. Open the file, check whether it is a mustache
     shape the lib does not model yet, fix forward (see Rules), then re-run.
   - Re-runs are safe: a CSV is skipped when the template has not changed
     since the last write; pass `--force` to rewrite.

3. **Report.** Give the user: the output folder, the count of CSVs written /
   skipped / not-template / failed, and one line per parse-error with its file name. Do not
   paste CSV contents.

4. **Conclude (agent step, on request).** The CSVs carry evidence, not
   verdicts. When the user wants the blur/fuzzy classification, read the CSV
   (or the summary) and apply:

   | Evidence in the row | Conclusion |
   | --- | --- |
   | `fuzziness_values` non-empty (e.g. `AUTO`) | **Fuzzy** on that field |
   | `kinds` contains `match`/`match_phrase`, `fuzziness_values` empty | **Blur** (plain analyzed match); `msm_values` shows the token tolerance (`2<75%`) |
   | both of the above on the same field (two rows or one) | **Fuzzy + Blur** pair; `clause_names` may carry `_name` tags that say so (e.g. a `.fuzzy`/`.blur` suffix) |
   | `kinds` contains `wildcard` (shape `*x*` = contains) | **Wildcard substring** |
   | `kinds` is `term`/`terms` only | **Exact** (ids, `.keyword`, value-set filters) |
   | `kinds` contains `range` | **Range filter** (dates, amounts) |
   | `multi_types` is `phrase`/`phrase_prefix` | **Phrase / phrase-prefix** |
   | `parents` non-empty | Clause runs against the parent/child document (parent-child joins) |

5. **Cross-reference (optional, on request).** Join the CSVs with a domain
   dataset that lists user-facing fields and example natural-language queries
   (e.g. a CSV with an example-query column): match its rows to
   `field` values or product-field synonyms, and add the NL example as an
   extra column in the summary table. The join is judgement — field names in
   the dataset are product names, not ES paths.

## Rules

- **Evidence, not verdicts.** The scripts never write "fuzzy" or "blur" into
  the CSV. Any classification is produced in the agent step and attributed to
  the evidence rows that support it.
- **Read-only on the templates.** The scan writes only the output CSVs.
  Never modify the template repo.
- **A parse-error is a lib gap, not noise.** Templates are hand-written
  mustache; when a new shape fails, extend `es_template_lib.strip_mustache`
  (with a test using the failing shape) rather than special-casing the file.
- **No conclusions in the skill.** Generic match-mode definitions live in the
  agent step above; per-repo conventions (e.g. `_name` suffix tags) are
  observed from the data, never hard-coded.
- **Output goes where the caller says.** `-o` wins over
  `SCAN_ES_TEMPLATE_OUTPUT`, which wins over the `vault/raw/data` default.

## Chaining

- `/second-brain-ingest`: ingest the produced CSVs as raw data sources when
  the user wants them in the vault.
- `/change-management-1-stage`: stage the CSVs if the user wants them committed.
