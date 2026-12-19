# Case B — Hiring interview (Q&A note `3a`)

**Shape:** one interview step with one candidate. The interviewer probes; the candidate answers. The Q&A note is the raw-signal layer that a later candidate evaluation scores against. It never scores and never makes the hire call.

**Invoked by** `/interview-2-capture-interview-q-a`, which resolves the placeholders below, passes the output path and link targets, and owns everything after the write (the `3b` report, dossier links, log, staging). Run standalone only if the user insists. Otherwise point them to that skill.

Fill [`../templates/minutes-qa.md`](../templates/minutes-qa.md) with the overrides below. Every rule not overridden here (themed not chronological, verbatim questions, atomic bullets, `↳` follow-ups, optional `**In short:**`, Notable Quotes, Open Threads, write TL;DR last) applies unchanged.

## What this is — and is NOT

| | Interview Q&A note (this case) | Candidate evaluation |
|---|---|---|
| **Answers** | *"What was asked and what did they say?"* | *"How good was it, and do we hire?"* |
| **Voice** | Neutral capture of the candidate's answers | Judgment: scores, verdict, level calibration |
| **Bias** | Record everything relevant, even ambiguous | Take a position |

If you are writing sentences of judgment, they belong in the evaluation (`/interview-3-post-review`), not here.

## Overrides to `minutes-qa.md`

### Output path

`wiki/projects/product-{product}/_interviews_/candidate-{slug}/3a-{step}-qa-{slug}.md`, given by the caller.

### Frontmatter

```markdown
---
Category: projects
Tags: [hiring, interview-qa, candidate, {slug}, {product}, {level}, {step}]
Source links:
  - "[[source-{slug}]]"
  - "[[1-candidate-{slug}]]"
Created: {YYYY-MM-DD}
Last Updated: {YYYY-MM-DD}
---
```

Tags always lead with `hiring, interview-qa`, so the note sits next to the candidate's other pages.

### Title and header block

Replaces the generic title, **Purpose** and **Participants**:

```markdown
# Interview Q&A: {Full Name}

**Role:** {Title} ({Level})
**Team:** {Product}
**Interview Step:** [[step-hire-{n}-{step}|{Step Name}]]
**Interviewer:** {Name}
**Date:** {YYYY-MM-DD}
**Source:** {Transcript / interviewer notes / AI summary}
```

An AI summary is already condensed and may have dropped hedges: say so on the **Source** line.

### TL;DR

2-4 sentences on the *shape* of the conversation and the headline signals: what stood out, what wobbled. Describe, don't score ("strong on pipeline architecture, wobbled on queue internals", never "3.5/5 on system design").

### Default themes

| # | Theme | Extract |
|---|---|---|
| 1 | Intro & Motivation | Why this role, why now |
| 2 | Technical Deep-Dive | Mechanism, then the follow-ups: that is where understanding vs recall shows. Capture corrections and "I don't know"s close to verbatim |
| 3 | Impact & Achievements | The claimed outcome **with the number as stated**, the mechanism, and what was theirs vs the team's |
| 4 | Behavioral & Ownership | Situation → what they did → outcome / learning |
| 5 | Candidate's Questions | Flat list, see below |

Rename, add or drop themes to fit the round. A system-design round may split *Requirements*, *High-Level Design*, *Distributed Systems*.

**Step `engineering-screen`:** this stage is retrospective, so the transcript is a sequence of **system deep dives**, not a themed Q&A. Use one theme per system discussed, named after the system (e.g. *Query router*, *Ingestion backfill*), plus *Background & Motivation*, *Roadmap Mapping* and *Candidate's Questions*. Inside each deep dive capture the mechanism, the scale numbers, and the point where it broke. AI-mindset signal usually appears **inside** a deep dive: tag it where it occurred so the `3b` report can pick it up.

### Candidate's Questions section

Never skip it: it is often the cheapest read on motivation and seniority.

```markdown
## 5. Candidate's Questions

- "{Question the candidate asked}" — {what it reveals about their priorities}
```

### Signal tags

Replace the generic legend with: `✅ strong / ⚠️ mixed / ❌ weak / ➖ neutral`. The tag may be skipped when the answer is plainly strong. Tags are bookmarks for the evaluation author, never scores.

### Notable Quotes and Open Threads

- **Quotes:** 2-5 verbatim lines: a crisp trade-off, a red flag, a strong ownership statement. No attribution needed (it is the candidate unless marked).
- **Open Threads:** planned topics that time or tech issues cut off, and answers too ambiguous to score: they tell the next interviewer what to probe.

### Related

```markdown
## Related

- [[3b-{step}-report-{slug}|Interview Report]] — the condensed synthesis of this note
- [[1-candidate-{slug}|Candidate Evaluation (Pre-Interview)]]
- [[{n}-evaluation-{slug}|Post-Interview Evaluation]] — scores this note feeds
- [[source-{slug}|Source Profile]]
- [[interviews-{product}|{Product} Hiring]]
```

Leave any link plain text if its target page doesn't exist yet.

### Minimal variant

For a short screen: drop the Themes table, Notable Quotes and theme grouping, as in the generic minimal variant, with this header line instead:

```markdown
**Step:** {Step} · **Interviewer:** {Name} · **Date:** {YYYY-MM-DD} · **Source:** {Transcript / notes}
```

Related keeps only the source profile and the hiring page.

## Edge cases

- **No clear questions in the transcript:** use `### Q: "{topic}"` from topic shifts.
- **Multiple interviewers:** note the interviewer per question.
- **Screenshot with partial text:** mark unclear spans `[unclear]` and say so on the **Source** line.

## Synthetic mini-example (illustrative values only)

```markdown
### Q: "Walk me through how the backfill job stayed idempotent."
- Each batch keyed by source offset; re-runs overwrite, never append
- Initially said retries were at-least-once, then corrected to exactly-once per partition

  ↳ **Follow-up: "What happens if two workers claim the same partition?"**
  - "I'd have to check — I think the lease prevents it, but I don't remember the timeout."

**In short:** solid on the keying scheme; lease semantics recalled, not understood. · *Signal:* ⚠️
```
