---
name: meeting-minutes
description: >
  Capture a meeting from a transcript, notes or a thread into minutes in two
  granularities: a faithful themed Q&A note, or a short key-points recap
  ("what we agreed on") suitable for posting back to the thread. Both are
  generated from the templates in references/. Use when the user says
  "capture meeting minutes", "meeting recap", "Q&A from this meeting",
  "key points from the meeting", "draft my response / recap for the thread",
  or "what did we agree on". Hiring interviews start at
  /interview-2-capture-interview-q-a, which invokes this skill for its Q&A
  note (case B); team retrospectives stay with /retrospective-3-report.
allowed-tools: Bash Read Write Edit Glob Grep
---

# Meeting Minutes: Q&A note + key-points recap

Turn meeting evidence (transcript, notes, chat thread, or your own minutes) into one of two captures, both driven by templates:

| Output | Template | Purpose |
|--------|----------|---------|
| **Q&A minutes** | [`references/templates/minutes-qa.md`](references/templates/minutes-qa.md) | Faithful, themed capture — question-by-question, preserves hedges, corrections and open threads |
| **Key-points recap** | [`references/templates/minutes-key-points.md`](references/templates/minutes-key-points.md) | The gist layer — only what was agreed or decided, as a short post the meeting owner can send |

The Q&A note *records*; the key-points recap *distills*. Both may live in one document — key points **on top**, full detail and references **below** (the house order for any deliverable that carries both).

## Files: load when needed

| File | Load when |
| --- | --- |
| `references/templates/minutes-qa.md` | Mode is Q&A minutes, or combined output |
| `references/templates/minutes-key-points.md` | Mode is key-points, or combined output |
| `references/cases/README.md` | Always, before extracting — then load only the matching case |

## Input when invoked by another skill

A calling skill (e.g. `/interview-2-capture-interview-q-a`) passes:

| Parameter | Meaning |
| --- | --- |
| `mode` | `qa`, `key-points` or `combined`: skip the mode question |
| `case` | the case file to apply (e.g. `b-hiring-interview`): skip the registry lookup |
| `source` | the transcript, notes or summary to capture |
| `output` | the exact path to write |
| `placeholders` | values the caller already resolved (names, step, product, slug…) |

Then run steps 1-5 only: write the file, verify it, and return its path plus counts (questions, themes). The caller owns everything after the write: sibling notes, dossier links, log and staging. Skip step 6.

## Mode determination

| User asks for | Mode |
|---|---|
| "capture the meeting", "minutes", "Q&A" | Q&A minutes |
| "key points", "what we agreed on", "draft my response", "recap for the thread" | Key-points recap |
| A deliverable for people who were *not* there, or "recap … and address specifically …" | Combined: key-points block on top, Q&A + detail below |
| Unclear | Ask once: "full minutes, key points only, or both?" |

## Workflow

1. **Read the templates** for the chosen mode. The templates own the format — never inline a structure from memory.
2. **Identify source & context.** Read the source fully. If it is an auto-generated transcript, offer `/lint-transcript-normalise` first so garbled proper nouns never become links. Resolve: meeting subject, date, participants, and the output location (same folder as the source, or as the user states — ask only if genuinely ambiguous).
3. **Check the case registry**, then extract:
   - **Q&A mode:** group by **theme, not chronology**; quote questions verbatim (or close); capture answers as atomic bullets close to what was said; nest follow-ups with `↳`; add `**In short:**` + a one-glyph `*Signal:*` tag only where the bullets need a gist. Preserve corrections, hedges and "we don't know yet" — they are signal, not noise.
   - **Key-points mode:** extract only **agreements, decisions and their owners** — not the discussion. If the user points at an existing note or message as a tone/format reference ("keep format & tone"), read it first and mirror its shape: opening line, bullet count and register. Never invent an agreement that isn't in the source.
   - **Combined mode:** build the key-points block first (it is what gets posted), then the Q&A/detail sections beneath, and cross-link them.
4. **Write the output** following the template's frontmatter and section rules exactly. Cross-link Q&A ↔ key-points and link the source. Leave a link plain text when its target page doesn't exist yet.
5. **Verify links** — every wikilink target must resolve to a real file (or stay plain text). Verify facts — every claim in a key-points recap must trace to a source line.
6. **Report results** in the shape the template's report block prescribes, then offer `/change-management-1-stage` to stage. Never commit unless asked.

## Rules & boundaries

- **Neutral capture over judgment** in Q&A mode: record what was said; synthesis lives in the optional "In short" line.
- **Agreements only** in key-points mode: open items are listed as such, never phrased as settled.
- **Fidelity beats brevity in the detail layer; brevity beats fidelity in the recap layer.**
- **Templates and output carry no identifying real-world specifics** beyond what the source itself requires — the skill's own files stay generic (specifics live in `references/cases/`).
- **Sibling skills:** hiring interviews → `/interview-2-capture-interview-q-a` (owns the interview workflow and the `3b` report; calls this skill with case B for the Q&A note); retrospectives → `/retrospective-3-report`; turning the minutes into wiki pages afterwards → `/second-brain-ingest`.

## Chaining

- `/lint-transcript-normalise` — before capture, when the source is a Whisper/Zoom transcript.
- `/second-brain-ingest` — when the user wants the minutes promoted into wiki pages.
- `/change-management-1-stage` → `/change-management-9-log` — stage and log after capture.
