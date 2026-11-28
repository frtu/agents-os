# Case A — ES domain leverage (multi-domain platform, layers: modeling → ingestion → joins)

Context: the user shared a question file ("how do different domains leverage ES") with a
`Potential answers` section of half-verified claims. Reference checkouts existed locally; the
wiki already held dataset pages and a three-layer enablement model.

## What the workflow did

1. **Restructure:** 5 raw questions (some compound) became 3 themes — T1 modeling (sizes &
   depth), T2 ingestion complexity (dump vs selective), T3 joins (3a stateless null-check,
   3b stateful intermediate store) — T3 only answerable after T1/T2 vocabulary existed.
2. **Seed inversion:** `[A·claim]` said "Account dump entire tables, Transactions selective".
   Code evidence showed the inverse for Transaction (flatten-everything, duplicate camel/snake pairs)
   and reinterpreted Account (curated shapes via JSON-in-text blobs). The claim was kept in the
   doc, tagged, and corrected — never silently dropped.
3. **Fan-out:** 3 read-only research agents (one per source family) with a word budget and the
   already-established facts in the brief; the main agent wrote all output.
4. **Gap decomposition:** "which indexes are the biggest" had no ES stats access — decomposed
   into what would answer it (cluster metrics platform) instead of being answered from mapping
   size and passed off as index size.
5. **Stop:** a wave produced only `[A·claim]`-grounded remains (Old spark migration,
   PostgreSQL state — zero code evidence). Stopped, emitted the `-tbd.md`, and
   listed the two production repos as the next external-sources round.
6. **External round later:** the user moved the checkouts to a new root; the intake updated the
   AGENTS pointer doc with verified HEAD commits before any re-answering.

## Lessons (generalize to the template)

- **Keep seed claims visible even when wrong.** The correction is the finding; deleting the
  claim deletes the evidence trail.
- **A completeness mechanism found ≠ a mechanism used.** The null-check existed as
  caller-supplied mustache params; no consumer baked it in. "Found the capability" and "the
  capability is exercised" are different answers with different confidences.
- **Negative evidence gets Medium, not High.** "No N-way join found in two repos" is bounded
  by the repos that exist locally.
- **Inline facts, not just links** — the checkout moved between rounds; the inlined
  `file:line` quotes were the only stable record of what was seen.
