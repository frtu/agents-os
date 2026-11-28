# Output doc — investigation-{slug}.md

Use for: the factual answers of one investigation. Created at step 3, filled through step 4
waves, re-touched at each external-sources round. Companions: `-log.md` holds the reasoning
and superseded content; `-tbd.md` holds open items as checkboxes.

**The doc is factual only.** No method notes, no provenance tags in prose, no confidence
statements, no "this supersedes/corrects" commentary, no pointers to companion docs. A
reader with zero prior knowledge gets the facts and their evidence — nothing else. When a
sentence explains *why you know*, *why it changed*, or *what to read next*, move it to the
log or TBD.

---

```markdown
---
Category: investigation
Tags: [investigation, {theme-tags}]
Status: {IN PROGRESS | ANSWERED}
Source links:
- [{checkout-root}](file://{absolute-path}) — {what lives there}
Created: {date}
Last Updated: {date}
---

# {One-line theme, phrased as the answer domain}

Code references resolve under {root-of-checkouts}.

## {Reference table, if code repos are the evidence}

| {Entity} | Repo | URL |
|----------|------|-----|
| {name} | `{repo}` | [{group/project}](https://…) |

---

## Q1. {question, phrased plainly}

{Answer paragraph or table. Earlier themes' facts reused by reference, not restated.
Wiki claims cite [[page|page]]; code claims cite `path/file.ext:line`. Numbers and quotes
are inlined verbatim so later wiki edits can be diffed against this doc.}

## Q2. {…}

## Related

- [[{pages actually cited above}]] — {what for}
```

Self-review (one minute):
- Does every claim carry `file:line` or a `[[wikilink]]`?
- Would a stranger understand it with no other doc open?
- Is there any sentence about method, confidence, history or companion docs? → move it out.
- Has any answer been contradicted elsewhere? → superseded content must be in the `-log.md`.
