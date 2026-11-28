# TBD companion — investigation-{slug}-tbd.md

Use for: the summary written when stopping (dry material or user says stop), and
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

# TBD — {theme}

Open items behind [[{main-output-doc}]]. Check off when grounded; the main doc gets
updated at the same time.

## Missing information

- [ ] **{gap, one bolded line}** — {what is missing · which T#.# it blocks · what material
      would close it (repo, dataset, credentials, an interview)}. {Status if attempted:
      "access denied", "swept X repos, zero hits", …}

## Next questions

- [ ] **Q{n} — {name}**: {one-line scope}.

## Ideas & recommendations

- [ ] **{action}**: {what to build/request/schedule · which gaps it retires}.
```

Confidence table (keep in this file, above the checkboxes) for every answered question:

| Q | Answer in one line | Confidence | Basis |
|---|--------------------|------------|-------|
| T1.Q1 | {one line} | High | {measured · code file:line · wiki page} |
| T1.Q2 | {unanswered → "None"} | None | {what blocks it} |

Self-review (one minute):
- Is every answered question present with a confidence that matches the main doc?
- Is every ungrounded claim listed as an unchecked box (not silently answered)?
- Would a user reading only this file know exactly what to provide next?
