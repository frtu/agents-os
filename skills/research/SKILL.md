---
name: research
description: >
  Run an incremental, stoppable investigation that answers a list of questions by layers:
  restructure the questions into sequential themes (simple → complex, each reusing the previous
  theme's concepts), capture that structure in an output doc, then answer using prior context
  first and the wiki vault second, always flagging missing info so high-level gaps break into
  lower-level ones iteratively. Use when the user says "investigate these questions", "answer
  the questions in {file}", "run an investigation", "dig into X", or shares a question list with
  a "Potential answers" section, or wants missing-info-driven research that can stop anytime
  without losing progress. Differs from /second-brain-query (single Q&A against the wiki, no
  question restructuring, no gap tracking) and /second-brain-ingest (turns sources into wiki
  pages — this skill feeds it sources to close flagged gaps).
allowed-tools: Bash Read Write Edit Glob Grep Task Skill
version: 0.1.0
---

# Research — incremental, stoppable question investigation

A good run ends with three artifacts: an output doc that answers every question factually
(answer → evidence, nothing else), a log doc holding the reasoning and superseded claims,
and a TBD doc where every gap is an explicit, checkable `- [ ]` item. Together they record
enough state that the run can stop here and resume next time with zero re-derivation.

Two invariants:

1. **Nothing is answered from memory alone.** Every claim is tagged with where it came from:
   `[A·claim]` user-provided seed, `[B·wiki]` an existing wiki page, `[C·code]` a checked-out
   source, `[D·external]` a source the user pointed at. Untagged prose is treated as a gap.
2. **The output doc is the single state object.** Stopping at any step is safe because the doc
   holds the question structure, the partial answers, the confidence table and the gap list.

## Files: load when needed

| File                                           | Load when                                                                                                                          |
| ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| `references/templates/investigation-output.md` | **Step 3 onward, always.** The output doc format — read before writing any answer                                                  |
| `references/templates/investigation-tbd.md`    | **Step 5** (or when the user says stop). The `-tbd.md` companion format                                                            |
| `references/templates/investigation-log.md`    | **Whenever a claim is revised, a consideration arises, or content is removed from the output doc.** The `-log.md` companion format |
| `references/templates/source-intake.md`        | **Step 6** (external sources round). How to consolidate an external source before touching the wiki                                |
| `references/cases/README.md`                   | Step 1. If a case matches the domain, load only that case as a worked model                                                        |

No scripts: the deterministic parts are ordinary `grep`/`find`/`python3` one-offs on files the
user names; templating them would not survive the first vault with a different shape.

## Determine the mode

| Mode                       | Signal                                                                                 | Do                                                                       |
| -------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| **New investigation**      | A question list exists (file path, pasted text, or message), no output doc yet         | Steps 1–5                                                                |
| **Resume**                 | An output doc from this skill already exists for the theme (`investigation-{slug}.md`) | Skip to step 4 with `Source links` from its frontmatter; never re-answer |
| **External sources round** | The user gives path(s)/repo(s) "to continue digging"                                   | Step 6, using the gap list in the doc                                    |

Ask one question only if the theme is missing: "what is this investigation about, in one line?"

## Process

### 0. The three-artifact contract

An investigation maintains exactly three files; each has one job:

| File                                 | Job                                                                                                          | Voice                                                                                                                                                                                                      |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `output/investigation-{slug}.md`     | **The answers.** Question → answer → evidence (`file:line`).                                                 | Factual only. No method notes, no provenance tags in prose, no "the claim is wrong/confirmed" commentary, no pointers to other docs, no workflow steps. A stranger reads it standalone and gets the facts. |
| `output/investigation-{slug}-log.md` | **The reasoning.** Why answers changed, superseded claims, trade-offs, method notes, removed considerations. | Historical. Every entry dated; nothing here is current evidence.                                                                                                                                           |
| `output/investigation-{slug}-tbd.md` | **The open items.** Missing info, next questions, ideas — as checkbox items (`- [ ]`).                       | Actionable. Check off when grounded; update the main doc at the same time.                                                                                                                                 |

**Writer's test for the main doc:** if a sentence explains *how you know*, *why you wrote it
that way*, *what changed*, or *what to read next* — it belongs in the log or the TBD, not
the main doc. Reasoning about evidence belongs in `-log.md`; the absence of evidence belongs
in `-tbd.md`; only grounded facts belong in the main doc.

When a claim is revised (new evidence contradicts an earlier answer), move the superseded
answer **plus its evidence** into the log with a date heading — the main doc silently keeps
only the current truth.

### 1. Collect the input

Gather, in order of authority: the question list (file or pasted), the user's `Potential
answers` / claims section, prior conversation context, and pointers to vault or repos. If the
file lives outside the workspace, copy it into `raw/` (e.g. `raw/notes/Ingestion/`) so the run
is reproducible, and cite the copied path.

### 2. Restructure the questions into incremental themes

Rewrite the raw question list into **sequential themes that build on each other**:

- **Ordering rule:** each theme may only use concepts defined by earlier themes. Simple/base
  first (modeling, inventory), mechanism next (ingestion, pipelines), composition last (joins,
  cross-system behaviour, cost).
- **Merge duplicates**, split compound questions (a question with two parts becomes two rows),
  and turn assertions in `Potential answers` into claims attached to the theme they support.
- Number themes and questions (`T1.Q1`) — these ids are how the output doc, the gap list and
  later rounds reference each other without restating anything.

Present the restructured list to the user for confirmation before writing (one short message,
not a meeting).

### 3. Capture the structure into the output doc

Create `output/investigation-{slug}.md` (or the workspace's output folder) from
`references/templates/investigation-output.md`. Fill now: the theme table with `T1.Q1` ids,
status `pending`, and the `Source links` frontmatter (the raw question file, seed claims).
This doc is created **before** any answering — it is the state object the user can stop and
resume against. The theme/question structure itself lives in the main doc (it *is* the
answer structure); the log references it by id, never restates it.

### 4. Answer in waves, flag gaps, stop on dry material

Answer theme by theme, in order. For each question:

1. **Context first** — reuse what earlier waves and themes already established; never re-derive.
2. **Wiki second** — read the matching wiki pages (`[[wikilinks]]` into the answer; one page
   per claim).
3. **Checked-out sources third** — only if the wiki lacks the answer and a local checkout can
   provide it. Every number or quote carries `file:line`.
4. **Flag every gap** as a checkbox in the `-tbd.md`: what is missing, why it blocks, where
   it could plausibly be found. A high-level gap is **decomposed**: what would answer it,
   what would that need, recursively — so the gap list stays concrete.
5. **Confidence per answer**: High (code/measured) · Medium (partial evidence + inference) ·
   Low (single claim) · None (unanswered). Confidence lives in the TBD table only — the
   main doc states facts and their evidence, not how sure you are.

Reasoning that shaped an answer (why interpretation A beats B, what a claim's mechanism
really is, caveats like "absence of evidence is not proof") goes to the log, phrased as
considerations — never into the main doc.

Parallel research sub-agents (read-only, one per source, the agent stays sole writer) are
appropriate when a wave needs several independent sources. Brief each with the theme's
questions, the already-established facts, and a word budget.

**Stop when a full wave produces no new grounded answer** — i.e. only ungrounded claims
remain and every gap needs material not in the workspace. Stopping at any point keeps all
progress: the doc marks themes `answered / partial / pending` and the TBD list is the resume
pointer.

### 5. Emit the TBD summary

When stopping (dry material or user says stop), write `output/investigation-{slug}-tbd.md`
from `references/templates/investigation-tbd.md`: a confidence table for every answered
question, all missing/ungrounded information as `- [ ]` checkboxes (grouped: missing
information / next questions / ideas), each item saying what closes it. This is the hand-off
doc — the next round starts from it, checking boxes as gaps close.

### 6. External sources round (repeatable)

The user proposes path(s) or repo(s) to fill flagged gaps:

1. **Intake** — follow `references/templates/source-intake.md`: read the external source
   read-only, extract only what maps to a `T#.#` gap, and write an intake section into the
   output doc's external-sources table (path, what it covered, which gaps it closed).
2. **Consolidate raw → source page** — persist durable findings into the vault first: a source
   summary page (`wiki/sources/source-{slug}.md`, factual only) via `/second-brain-ingest`
   rules. The wiki is the only place later rounds read from — not the external path.
3. **Wiki second** — update or create wiki pages from that source (the ingest skill owns page
   shapes and categorization).
4. **Answer with double citation** — re-answer the targeted `T#.#`s: reference the wiki page
   AND **inline the key info** in the output doc (quote the number/fact verbatim), because the
   wiki may be modified later while the doc must show what the answer was based on. If the
   new evidence **contradicts** the earlier answer, log the superseded answer + evidence in
   the `-log.md` (dated) before correcting the main doc. Bump confidence in the TBD table,
   check off the gap, add new lower-level gaps the new material surfaced.
5. **Loop or stop** — if new gaps appeared and the user supplies more sources, repeat. Any
   stop point regenerates the `-tbd.md` so it stays the current truth.

## Rules & boundaries

- Never invent facts to close a gap; a gap stays open until grounded.
- Never modify external sources; findings land in the vault, never in the checkout.
- The vault is the knowledge boundary: if a claim isn't in the wiki or a raw source, it is a
  gap, not an answer.
- One owner per artifact: answers live in the output doc (factual only); reasoning,
  superseded content and method notes live in the `-log.md`; open items live in the
  `-tbd.md` as checkboxes; durable facts live in the wiki. The `-tbd.md` summarizes and
  never re-answers; the `-log.md` never holds current evidence.
- Large sources: fan out read-only sub-agents; the main agent writes.

## Chaining

- Closing gaps with a real source → `/second-brain-ingest` (source page + wiki pages).
- Staging the run's files → `/change-management-1-stage` → `/change-management-9-log`.
- A wiki-wide check after many rounds → `/second-brain-lint`.
