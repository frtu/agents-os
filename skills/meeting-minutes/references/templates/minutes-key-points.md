# Template: Key-points Recap (what we agreed on)

Use this to **distill a meeting into the few things that were actually agreed** — short enough to post back to the thread or open the follow-up doc with, written from one participant's perspective when the user asks for "my response" or "our recap". Produce it from the meeting source (or from fuller Q&A minutes — it is their distillation).

## What this is — and is NOT

| | Key-points recap (this template) | Q&A Minutes |
|---|---|---|
| **Answers** | *"What did we agree on?"* | *"What was asked and what was said?"* |
| **Length** | A screenful at most — opening line + 3-6 bullets + pointers | Full capture, one section per theme |
| **Voice** | First person, sender's perspective, thread-ready | Neutral third person |
| **Bias** | Agreements only; open items labeled as open | Everything relevant, including disagreement |

If the point is still contested, it belongs in "open" — never phrased as settled.

## Design principle: agreed-only, mirrored tone, pointers down

- **Agreed-only** — every bullet states something the meeting settled: a mechanism, a decision, a next step with an owner. If the user points at an existing note or message as a format/tone reference, mirror it: opening line style, bullet count, register (plain, no new jargon).
- **Verbatim anchors** — when the meeting settled an exact phrase or rule, keep it quoted. The recap is the message people will re-read when memories diverge.
- **Pointers down** — end with where the full detail lives (the Q&A minutes, the source). The recap earns its brevity by linking, not by compressing the evidence away.

---

## The template

```markdown
## {Sender}'s response (draft, for the {thread / doc})

Thanks {greeting-appropriate} — {one-line acknowledgment of the review/requirements}!

Addressing {core topic} specifically, recap of what we agreed on:
- {Agreement 1 — the mechanism, in one line.}
- {Agreement 2 — the fail-safe / boundary behaviour, in one line.}
- {Agreement 3 — the grouping/scoping rule, in one line.}
- {Agreement 4 — the MUST/enforcement rule, with the "why it's better" clause if the meeting framed one.}
- {Agreement 5 — the agreed next steps: who drafts what, what gets decided where.}

Full detail: [[{qa-minutes}|minutes]] · Evidence: [[{source-page}|source]]
```

---

## How to fill it correctly

### Opening line
Acknowledge the counterpart and the input ("Thanks for the review…"). Match how the sender usually opens in this channel — the tone reference, not the template, decides.

### The recap bullets
- **One agreement per bullet, one line each.** Lead with the rule, keep the mechanism clause after the comma or dash.
- **Order by the conversation's own emphasis**, not by section order of the minutes — the contested point the meeting spent longest on comes first.
- **Preserve the meeting's exact qualifiers.** "MUST", "never", "fail closed" are contracts; do not soften them.
- **Next steps are one bullet**, not a plan: who drafts, who decides, what lands first.
- **3-6 bullets.** If everything made it in, it isn't a recap — distill again or move items to "open".

### Open items (optional section)
Only when the meeting left things explicitly undecided and the sender must state them (risk acceptance, pending survey). Label them open — "still open: …" — never as agreements.

### Pointers
Link the fuller capture (Q&A minutes) and the source. Leave a link plain text if its target doesn't exist yet.

### Tone calibration
When the user names an existing note as a reference ("keep format & tone"), read it first and copy its **shape**: greeting, bullet density, sentence register, sign-off. The template gives structure; the reference gives voice.

---

## Self-review (one minute)

- [ ] Every bullet is an agreement or decision — nothing aspirational, nothing contested stated as settled
- [ ] Each bullet traces to a line in the source or the minutes
- [ ] One line per bullet; the whole recap fits one screen
- [ ] Exact qualifiers ("MUST", "fail closed", numbers) preserved
- [ ] Open items, if any, labeled open with their owner
- [ ] Detail pointer present (minutes and/or source)
