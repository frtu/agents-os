# Cases — registry

Worked investigations that model the output template on real subjects. One file per
investigation; new cases only add a file and a row here.

| Case | Domain shape | What it demonstrates | File |
|------|--------------|----------------------|------|
| Search domain leverage | Multi-domain platform. Core: sources, index model · Composed: ingestion shape, join on read, stateless join on write · Peripheral: stateful joins | Seed claims partially inverted by code evidence (dump-vs-selective); null-check completeness pattern found as caller-supplied; stateful join emit-partial semantics; two seed claims wrongly refuted from absence, then confirmed by the human final | [A-search-domain-leverage.md](./A-search-domain-leverage.md) |

Rules for adding a case (see `_references_/case-studies.md` in the skills library):
- **Anonymise.** No internal product, domain, team, people, document, repo or niche
  technology names. Use generic roles ("Domain 1", "the owning team", "an internal design
  doc", "a stream processor", "a relational database"). Widely known patterns stay (TTL
  CDC, parent-child, denormalisation).
- Keep the specifics here, keep the template generic — never leak system names into templates.
- Record what the workflow did non-obviously (a correction of a seed claim, a stop decision,
  an external round), not the full transcript.
- Name the case by domain letter + slug; one paragraph of context, then the **ring mapping**
  (ring · § · concept · builds on · raw question), then the lesson list. The ring mapping is
  the domain-specific instance of the generic rings in `SKILL.md` step 2.
