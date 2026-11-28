# Cases — registry

Worked investigations that model the output template on real subjects. One file per
investigation; new cases only add a file and a row here.

| Case | Domain shape | What it demonstrates | File |
|------|--------------|----------------------|------|
| ES domain leverage | Multi-domain platform: modeling → ingestion → joins | Seed claims partially inverted by code evidence (dump-vs-selective); null-check completeness pattern found as caller-supplied; stateful join emit-partial semantics; two `[A·claim]`s confirmed ungrounded | [A-es-domain-leverage.md](./A-es-domain-leverage.md) |

Rules for adding a case (see `_references_/case-studies.md` in the skills library):
- Keep the specifics here, keep the template generic — never leak system names into templates.
- Record what the workflow did non-obviously (a correction of a seed claim, a stop decision,
  an external round), not the full transcript.
- Name the case by domain letter + slug; one paragraph of context, then the lesson list.
