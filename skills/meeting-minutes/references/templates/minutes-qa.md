# Template: Q&A Meeting Minutes

Copy this template to the meeting's project folder (or the source's folder) as `{n}-minutes-{subject}.md` and fill in the placeholders.

Use this to **capture what was actually said in a meeting** — a faithful, themed record of the questions raised and the answers given. It is the fidelity layer: it feeds decision follow-ups, risk documents and later "what did we decide?" lookups. Produce it from a transcript, chat thread, notes, or a recording transcript.

## What this is — and is NOT

| | Q&A Minutes (this template) | Key-points recap |
|---|---|---|
| **Answers** | *"What was asked and what was said?"* | *"What did we agree on?"* |
| **Voice** | Neutral capture — participants' points, minimally editorialized | Distilled agreements, ready to post |
| **Bias** | Record everything relevant, including disagreements and open items | Only settled things, plus explicit open items |

Keep judgment out. A one-glyph **signal tag** per theme is allowed as a bookmark, nothing more.

## Design principle: faithful, themed, dual-layer

- **Faithful** — capture the substance of each answer, including corrections, hedges, objections and "unknowns". Those are signal; never smooth them away.
- **Themed, not chronological** — group questions by theme (background, the contested design point, infra concerns, governance…) so a reader can find the disagreement without scrubbing the timeline. Follow-ups stay nested under their parent.
- **Dual-layer** — each answer is captured as **atomic bullets** (close to what was said) and, where it earns its keep, a one-line **prose synthesis** (`**In short:**`). Bullets preserve detail; prose gives the gist in one pass.

---

## The template

```markdown
---
Category: {projects | wiki}
Tags: [minutes, meeting-qa, {subject}, {theme-tags}…]
Source links:
  - "[[{source-page}]]"
Created: {YYYY-MM-DD}
Last Updated: {YYYY-MM-DD}
---

# Meeting Minutes Q&A: {Meeting Subject}

**Purpose:** {one line — what the meeting was for}
**Participants:** {Name (role)} · {Name (role)} · …
**Date:** {YYYY-MM-DD}
**Source:** {Transcript / thread / notes — note if it is a second-hand capture}

## TL;DR

{3-5 sentences: why the meeting happened, the positions taken, and where it landed. Describe, don't judge.}

## Themes at a Glance

| Theme | Questions | Headline signal |
|-------|:---------:|-----------------|
| {Theme 1} | {n} | {one phrase} |
| {Theme 2} | {n} | {one phrase} |

---

## 1. {Theme}

### Q: "{Question as asked}"
- {Answer point — atomic, attributed where it matters}
- {Answer point}

  ↳ **Follow-up: "{Probing follow-up}"**
  - {How it was resolved — or that it wasn't}

**In short:** {optional one-line synthesis.} · *Signal:* { ✅ agreed / ⚠️ open / ❌ unresolved / ➖ informational}

---

## Notable Quotes

> "{Verbatim line worth preserving — a crisp trade-off, a position, a commitment.}" — {Name}

## Open Threads / Not Covered

- {Item explicitly deferred, with its owner if known}
- {Question the meeting couldn't answer}

## Related

- [[{source-page}|Source]] · [[{sibling-capture}|Key-points recap]] — the distilled layer
- [[{related-project-or-note}]] — what these minutes feed
```

---

## How to fill it correctly

### Frontmatter
- **`Tags`** — lead with `minutes, meeting-qa`; then the subject and 2-4 theme tags. Match the vault's tag register when one exists.
- **`Source links`** — link the transcript, thread or notes. Leave a link plain text if the target page doesn't exist yet.
- **`Last Updated`** — bump when you add or correct capture (e.g. a second pass over the transcript).

### Header block
State **Date** and **Source** explicitly. If the source is a Whisper/Zoom transcript or a paraphrased thread, say so — a reader should know whether hedges were preserved or already smoothed by the capture layer.

### TL;DR
*Write this last.* Why the meeting happened, the positions, the landing point. If you can't summarize it without inventing agreement, check the source again — drifting into the key-points layer is the failure mode.

### Themes at a Glance
A scannable index. Rename, add or drop themes to fit the actual meeting; a 15-minute sync may need only one theme.

### Q&A sections (the spine)
- **Group by theme, not time.** Themes are the reader's map; chronology is the transcript's.
- **Quote questions verbatim (or close).** The framing shapes the answer.
- **Answers as atomic bullets, one point each.** Preserve numbers as stated, preserve who said what when attribution carries the argument, and preserve corrections and hedges — "initially said X, then corrected to Y" is high-value record.
- **Nest follow-ups** with `↳`. Depth lives in the follow-ups.
- **Signal tags are one glyph.** `✅ agreed / ⚠️ open / ❌ unresolved / ➖ informational`. Navigational, not judgmental.

### Notable Quotes
2-5 verbatim lines that carry a trade-off, a position or a commitment. These are the evidence later decisions will cite.

### Open Threads / Not Covered
Honesty section. Explicitly deferred items and questions the meeting could not answer — this stops the key-points layer from over-claiming consensus.

### Related
Link the source, the sibling key-points recap (if one exists), and the project or note these minutes feed. Resolve concept links against the existing wiki before adding them; unresolved names stay plain text.

---

## Minimal Q&A Minutes

For a short sync — drop the Themes table and Notable Quotes. Keep the header, a flat Q&A list, and open threads.

```markdown
---
Category: {projects | wiki}
Tags: [minutes, meeting-qa, {subject}]
Source links:
  - "[[{source-page}]]"
Created: {YYYY-MM-DD}
Last Updated: {YYYY-MM-DD}
---

# Meeting Minutes Q&A: {Subject}

**Date:** {YYYY-MM-DD} · **Source:** {Transcript / notes}

## TL;DR

{2-3 sentences, neutral.}

## Q&A

### Q: "{Question}"
- {Answer point}
- {Answer point}

*Signal:* {✅ / ⚠️ / ❌ / ➖}

## Open Threads

- {What wasn't covered / needs follow-up}

## Related

- [[{source-page}|Source]]
```
