# Source intake — external round

Use for: step 6, when the user proposes path(s) or repo(s) to fill flagged gaps. The intake
decides what enters the vault and what stays out; the output doc records the round.

Per section: the insight to deliver, the style & format, the questions to answer.

---

## Rules

1. **Read-only on the external source.** Findings land in the vault; the checkout is never
   modified. Record the exact path, the **source class** (`SKILL.md` step 1 register) and,
   for git repos, the remote URL and HEAD commit verified at intake — later rounds and the
   *Source revisions* table must be able to pin what was seen.
2. **Gap-driven reading.** Read for the flagged `§x.y` gaps only. Everything else is noted as
   "available if needed", not extracted — the intake is not an ingest.
3. **Consolidate → source page → wiki → answer.** Durable findings land first in a factual
   source summary page (`wiki/sources/source-{slug}.md`, per `/second-brain-ingest` rules),
   then into topic wiki pages, then the output doc re-answers with double citation
   (wikilink + inlined fact). Skipping straight to the output doc loses the knowledge.
4. **Intake section in the output doc.** Each round appends one row to the external-sources
   table: source, gaps targeted, gaps closed, new gaps surfaced. New lower-level gaps the
   material revealed are added to the targeted questions' `Missing references`.

## Intake checklist (per source)

- [ ] Path verified readable; class assigned; remote URL + HEAD commit noted (repos) or file size/date noted (files)
- [ ] Mapped to `§x.y` gaps (explicit list; a source matching no gap is reported, not read)
- [ ] Extracted findings drafted with `file:line` provenance
- [ ] `wiki/sources/source-{slug}.md` written (factual, no interpretation)
- [ ] Wiki pages created/updated (ingest skill rules; `Last Updated` bumped)
- [ ] Output doc re-answered: maturity raised per fact, gaps cleared, new gaps added
- [ ] `-tbd.md` regenerated

## Anti-patterns

- Reading the whole external source "for completeness" — the gap list is the scope.
- Inlining findings in the output doc without a wiki page — the next round can't cite it.
- Trusting the source's own claims as facts — a design doc is **Documented**, an interview
  **Reported**, even when the source looks authoritative; only reproducible code/config/data
  is **Proven**.
- Treating "not in this source" as "false" — it stays **Unverified** and the next place to
  look goes in the TBD.
