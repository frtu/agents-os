# Case A — Search domain leverage (multi-domain platform, layers: modeling → ingestion → joins)

Context: the user shared a question file ("how do different domains leverage the search
engine") with a `Potential answers` section of half-verified claims. Reference checkouts
existed locally; the wiki already held dataset pages and a three-layer enablement model.
Domains are anonymised as Domain 1–5.

## Ring mapping (search indexes)

How the generic rings of `SKILL.md` step 2 read for "how do domains use a search engine".
Titles follow the human-final doc.

| Ring       | §   | Concept                                                                                 | Builds on | Raw question it answers                                           |
| ---------- | --- | --------------------------------------------------------------------------------------- | --------- | ----------------------------------------------------------------- |
| Core       | 1.1 | Source inventory — producing repos per domain                                           | —         | (vocabulary for all)                                              |
| Core       | 1.2 | Index model complexity — depth, width, volume of mappings                               | 1.1       | "biggest / deepest (nested) indexes"                              |
| Composed   | 2.1 | Ingestion shape — CDC curated model vs full dump vs snapshot export                     | 1.1, 1.2  | "Domains 1–2 dump entire tables, Domains 3–4 selective?"          |
| Composed   | 2.2 | Join on read — parent-child in one index                                                | 1.2       | "which datasets need joins"                                       |
| Composed   | 2.3 | Stateless join on write — denormalisation, data stitching, query-time completeness      | 1.2, 2.1  | "partially joined records", "null check" seed                     |
| Peripheral | 3.1 | Stateful join on write with an external store                                           | 2.3       | "states kept for days", legacy stream library / external DB seeds |
| Peripheral | 3.2 | Stateful enrichment with stream-processor state — TTL, backend, latency vs completeness | 2.1, 2.3  | "latency vs completeness", "most complex join, how many ways"     |

Why this cut: "how the model is stored" (1.x) is readable from one templates repo; "how it is
built" (2.x) needs the ingestion repos plus 1.x vocabulary; stateful joins (3.x) need
runtime/state evidence across repos and teams.

## What the workflow did

1. **Restructure:** 5 raw questions (some compound) became 3 themes — modeling (sizes &
   depth), ingestion complexity (dump vs selective), joins. The human-final rewrite re-cut
   them into the rings above.
2. **Seed inversion:** a seed claim said "Domains 1–2 dump entire tables, Domains 3–4 ingest
   selectively". Code evidence showed the inverse for Domain 3 (flatten-everything, duplicate
   camel/snake pairs) and reinterpreted Domain 4 (curated shapes stored as opaque, unstructured data blobs). The
   claim was kept in the doc and corrected — never silently dropped.
3. **Fan-out:** 3 read-only research agents (one per source family) with a word budget and the
   already-established facts in the brief; the main agent wrote all output.
4. **Gap decomposition:** "which indexes are the biggest" had no cluster stats access —
   decomposed into what would answer it (cluster metrics platform) instead of being answered
   from mapping size and passed off as index size.
5. **Stop:** a wave produced only seed-claim remains (a legacy stream-processing migration,
   join state kept in a relational database — no code evidence). Stopped, emitted the `-tbd.md`, and listed the
   two production repos as the next external-sources round.
6. **External round later:** the user moved the checkouts to a new root; the intake updated the
   workspace pointer doc with verified HEAD commits before any re-answering.

## Lessons (generalize to the template)

- **Keep seed claims visible even when wrong.** The correction is the finding; deleting the
  claim deletes the evidence trail.
- **A completeness mechanism found ≠ a mechanism used.** The null-check existed as
  caller-supplied template params; no consumer baked it in. "Found the capability" and "the
  capability is exercised" are different answers with different maturities.
- **Not found ≠ false (reversed by the human final).** The run wrote two seed claims as
  "don't hold" (Domain 2 on a legacy stream library, Domain 5 keeping join state in a relational database) because
  two local repos had no trace. Both were real: an internal deprecation design doc and
  custom per-domain producer repos existed outside the checked-out set. The final kept them
  as known cases. They should have been **Unverified** with "look in the design docs / ask
  the owning team" as the next step.
- **One value per fact in the main doc.** The widest mapping was reported as 223 fields;
  recounts gave 132 (property nodes) or 222 (type nodes incl. multi-fields). Main doc: "the
  widest mapping in the census; field count depends on the counting rule". The three values
  and the rule to agree go in the TBD.
- **Scope stays with the fact.** The final put back inline, in one clause each, the caveats
  the run had moved to the log ("in the inspected demo", "does not establish the policy of
  every production job", "access denied, producer not verified").
- **Inline facts, not just links** — the checkout moved between rounds; the inlined
  `file:line` quotes were the only stable record of what was seen.
