# TBD companion — investigation-{slug}-tbd.md

Use for: the skeleton created at step 3 (*Question traceability* only), then the summary
written when stopping (dry material or user says stop), and
regenerated at the end of every external-sources round so it always reflects the current
truth. It summarizes — it never re-answers; the main doc owns answers.

Every open item is a checkbox (`- [ ]`). Checking a box means the gap is grounded: the main
doc is updated at the same time. Unchecked boxes are the resume pointer.

---

```markdown
---
Category: investigation
Tags: [investigation, tbd, gaps, follow-up]
Status: TBD — open items for [[{main-output-doc}]]
Source links:
- [[{main-output-doc}]]
Created: {date}
Last Updated: {date}
---

# TBD — {subject}

Open items behind [[{main-output-doc}]]. Check off when grounded; the main doc gets
updated at the same time.

## Question traceability

| Raw question (verbatim, shortened) | Concepts | Status |
|------------------------------------|----------|--------|
| {question as the user asked it}    | §1.2, §2.1 | {answered · partial · pending} |

## Ambiguities & contradictions

Facts whose value depends on a convention or where sources disagree. The main doc shows
only the proven part plus a one-line flag; the detail lives here.

- [ ] **§{x.y} — {fact}**: {reading A = value (source, rule)} · {reading B = value (source,
      rule)} · {seed/claimed value, if any}. Proven common part: {…}. Settled by: {the
      decision or source that picks one — a counting rule to agree, an owner to ask}.

## Missing information

- [ ] **{gap, one bolded line}** — {what is missing · which §x.y it blocks · what material
      would close it (repo, dataset, credentials, an interview)}. {Status if attempted:
      "access denied", "swept X repos, zero hits", …}
      Searched: {ladder rungs run — vault+peers · inventories · deploy-config · code host ·
      doc space · owner asked}. Next rung: {…}.
- [ ] **Unverified — {seed claim}** (§{x.y}): not found in {sources searched}. Look next in
      {repo / design doc / owning team}. Not a refutation.

## Next questions

- [ ] **Q{n} — {name}**: {one-line scope}.

## Ideas & recommendations

- [ ] **{action}**: {what to build/request/schedule · which gaps it retires}.
```

Maturity roll-up (keep in this file, after *Question traceability*, above the checkboxes):
one row per concept, at the maturity of its weakest load-bearing fact.

| Concept | Answer in one line | Maturity | Weakest fact / basis |
|---|--------------------|------------|-------|
| §1.1 | {one line} | Proven | {code file:line at commit · measurement} |
| §1.2 | {one line} | Reported | {fact · who/when} |
| §2.1 | {unanswered} | Unverified | {searched where · what blocks it} |

Self-review (one minute):
- Does every raw question map to ≥ 1 concept, and does every concept's status match the main doc?
- Is every concept present with a maturity that matches the weakest fact in the main doc?
- Does every main-doc ambiguity flag have a matching *Ambiguities & contradictions* item?
- Is every ungrounded claim listed as an unchecked box (not silently answered)?
- Would a user reading only this file know exactly what to provide next?
