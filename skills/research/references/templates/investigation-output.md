# Output doc — investigation-{slug}.md

Use for: the running state object of one investigation. Created at step 3, filled through
step 4 waves, re-touched at each external-sources round. Pairs with the `-tbd.md` companion
(step 5) and the raw question file in `Source links`.

Per section: the insight to deliver, the style & format, the questions to answer.
No real system names or numbers in this template — those belong to the run's output.

---

```markdown
---
Category: investigation
Tags: [investigation, {theme-tags}]
Status: IN PROGRESS — workflow step {1..6} (see Research skill)
Source links:
- [[{raw-question-file}]]
Created: {date}
Last Updated: {date}
---

# Investigation: {one-line theme}

One paragraph: what this investigates, for whom, and the method note — answers carry
provenance tags ([A·claim] user seed · [B·wiki] · [C·code] · [D·external]) and stopping
anytime keeps progress because this doc is the state object. Code paths resolve under
{root-of-checkouts}.

## Question structure

Sequential themes; each theme only uses concepts from earlier ones.

| # | Theme | Questions | Status |
|---|-------|-----------|--------|
| T1 | {base theme} | T1.Q1 … T1.Qn | pending |

## T1 — {theme name}

### T1.Q1 — {question, verbatim if possible}

> Seed [A·claim]: {what the user's Potential answers said, if anything}

**Answer [tag].** {the answer; earlier themes' facts reused by reference, not restated.
Wiki claims cite [[page|page]]; code claims cite `path/file.ext:line`. Numbers and quotes
are inlined verbatim so later wiki edits can be diffed against this doc.}

**Confidence:** {High · Medium · Low · None} — {one line why}

**Missing references**
- {what is missing · why it blocks · where it could plausibly be found}
- {a high-level gap is decomposed into what would answer it}

### T1.Q2 — {…}

## T{n} — {theme that builds on T{n-1}}
(…)

## External sources

| Round | Source (path/repo) | Gaps targeted | Gaps closed | New gaps surfaced |
|-------|--------------------|---------------|-------------|-------------------|
| 1 | `{path}` | T2.Q1, T3.Q1 | … | … |

## Structure for similar questions

{Queued candidates the run surfaced, in T#.# form — the next round's input.}

## Related wiki

- [[{companion-tbd}]] — confidence & gaps summary
- [[{pages actually cited above}]]
```

Self-review (one minute):
- Does every answer carry a provenance tag and a confidence?
- Is every gap actionable (what · why · where)?
- Could a fresh session resume from this doc alone?
- Are wiki claims linked AND key facts inlined?
