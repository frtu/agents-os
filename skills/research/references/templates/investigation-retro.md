# Retro companion — investigation-{slug}-retro.md

Use for: step 7, when a human-edited final of an output doc exists. It explains what the
human changed, why, which skill rules would have produced the final directly, and what
context was available but unused. Inputs: the generated doc, its `-log.md` / `-tbd.md`, and
the final normalised into `investigation-{slug}-final.md`.

---

```markdown
---
Category: investigation
Tags: [investigation, retro, skill-improvement]
Status: RETRO — generated vs human-final comparison
Source links:
- [[investigation-{slug}]] — generated output (skill v{x.y.z}, {date})
- [[investigation-{slug}-final]] — human-edited final, formatting removed
Created: {date}
Last Updated: {date}
---

# Retro — {subject}

**In one line:** {what held up, and the 2–3 kinds of change the human made}.

| Metric | Generated | Final |
| --- | --- | --- |
| Size | {KB / lines} | {KB / lines} |
| Evidence style | {…} | {…} |
| Concepts / sections | {…} | {…} |
| Claims refuted / kept | {…} | {…} |

## 1. Section-by-section diff

| Section | What the human changed | Why it matters |
| --- | --- | --- |
| {§x.y} | {cut / added / reworded / regrouped / re-scoped — quote short examples} | {the rule it reveals} |

## 2. Patterns behind the edits

1. **{pattern}.** {one example from the diff}.

## 3. Skill changes (by theme, prioritised)

| # | Change | Where |
| --- | --- | --- |
| 1 | {rule or template change} | {SKILL.md § / template} |

## 4. Missing context — in the vault, unused

| Gap in generated output | Context that existed | Location |
| --- | --- | --- |

## 5. Missing context — not in the vault, worth ingesting

- [ ] {source} — {what it would have grounded}
```

Self-review (one minute):
- Does every pattern point to at least one concrete diff row?
- Does every proposed change name the file it touches?
- Is the case update anonymised (cases README rule) before it is written?
