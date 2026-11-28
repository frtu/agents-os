---
name: research
description: >
  Run an incremental, stoppable investigation that turns ad-hoc questions into a consolidated
  product doc, in any field. Reframes the questions as concentric rings of concepts (core → composed
  → peripheral), answers ring by ring from context, the vault, then sources, tags every fact with
  its maturity, and tracks gaps, ambiguities and unverified claims in a TBD doc so the run can stop
  and resume anytime. Use when the user says "investigate these questions", "answer the questions in
  {file}", "run an investigation", "dig into X", or shares a question list with a "Potential
  answers" section. Also use to "compare with the final", "run a retro" or "learn from the edits" of
  a human-edited final. Differs from /second-brain-query (single Q&A, no restructuring, no gap
  tracking) and /second-brain-ingest (turns sources into wiki pages; this skill feeds it sources to
  close gaps).
allowed-tools: Bash Read Write Edit Glob Grep Task Skill
version: 0.3.0
---

# Research — incremental, stoppable question investigation

A good run ends with three artifacts: an output doc that answers every concept with scoped,
maturity-tagged facts (fact → maturity → evidence), a log doc holding the reasoning and superseded
claims, and a TBD doc where every gap is an explicit, checkable `- [ ]` item. Together they record
enough state that the run can stop here and resume next time with zero re-derivation.

Three invariants:

1. **Every fact carries its maturity.** Nothing is answered from memory alone; each fact in
   the main doc shows how strongly it is backed, on one scale:

   | Maturity       | Backed by                                                                                   | Main-doc wording                                     |
   | -------------- | ------------------------------------------------------------------------------------------- | ---------------------------------------------------- |
   | **Proven**     | Code, config, data or a measurement a reader can reproduce (`file:line` at a commit, query) | Stated plainly                                       |
   | **Documented** | A design doc, RFC, runbook or wiki page not checked against code or runtime                 | Stated, attributed to the doc                        |
   | **Reported**   | An interview, a seed claim, "I was told" — cite who and when                                 | Attributed ("the owning team reports…", "the request states…") |
   | **Unverified** | Searched and not found yet — say where it was searched                                      | "Not found in {sources searched}"; needs investigation |

   A fact without evidence is a gap, not an answer.
2. **Absence of proof is not refutation.** Not finding something in the sources at hand makes
   it **Unverified**, kept visible and sent to the TBD for further investigation, never
   "doesn't hold" or "false". A claim is refuted only by **Proven** evidence that contradicts
   it, and the refutation is a revision (logged), not a maturity level.
3. **The output doc is the single state object.** Stopping at any step is safe because the doc
   holds the concept structure and the partial answers, and the TBD holds traceability,
   maturity roll-up and the gap list.

## Files: load when needed

| File                                           | Load when                                                                                                                          |
| ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| `references/templates/investigation-output.md` | **Step 3 onward, always.** The output doc format — read before writing any answer                                                  |
| `references/templates/investigation-tbd.md`    | **Step 5** (or when the user says stop). The `-tbd.md` companion format                                                            |
| `references/templates/investigation-log.md`    | **Whenever a claim is revised, a consideration arises, or content is removed from the output doc.** The `-log.md` companion format |
| `references/templates/source-intake.md`        | **Step 6** (external sources round). How to consolidate an external source before touching the wiki                                |
| `references/templates/investigation-retro.md`  | **Retro mode.** The `-retro.md` format: generated vs human-final diff, patterns, skill changes, missing context                     |
| `references/cases/README.md`                   | Step 2. If a case matches the domain, load only that case as a worked model of the ring mapping                                    |

No scripts: the deterministic parts are ordinary `grep`/`find`/`python3` one-offs on files the
user names; templating them would not survive the first vault with a different shape.

## Determine the mode

| Mode                       | Signal                                                                                 | Do                                                                       |
| -------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| **New investigation**      | A question list exists (file path, pasted text, or message), no output doc yet         | Steps 1–5                                                                |
| **Resume**                 | An output doc from this skill already exists for the subject (`investigation-{slug}.md`) | Skip to step 4 with `Source links` from its frontmatter; never re-answer |
| **External sources round** | The user gives path(s)/repo(s) "to continue digging"                                   | Step 6, using the gap list in the doc                                    |
| **Retro**                  | A human-edited final of an output doc exists (pasted, clipped, exported)               | Step 7                                                                   |

Ask only what is missing, in one message: the subject ("what is this investigation about, in
one line?"), the **audience** (who reads it, to decide what) and the **destination** (stays in
the vault, or published to a doc space / shared page). Audience and destination decide depth,
relevance and the evidence format (step 4).

## Process

### 0. The three-artifact contract

An investigation maintains exactly three files; each has one job:

| File                                 | Job                                                                                                          | Voice                                                                                                                                                                                                      |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `output/investigation-{slug}.md`     | **The answers.** Concept → scoped fact → maturity → evidence.                                                | Scoped facts. Each fact carries its maturity and, in ≤ 1 clause, its scope (which sample, what wasn't checked). No method narrative, no history, no workflow steps, no competing numbers. A stranger reads it standalone. |
| `output/investigation-{slug}-log.md` | **The reasoning.** Why answers changed, superseded claims, trade-offs, method notes, removed considerations. | Historical. Every entry dated; nothing here is current evidence.                                                                                                                                           |
| `output/investigation-{slug}-tbd.md` | **The open items.** Missing info, next questions, ideas — as checkbox items (`- [ ]`).                       | Actionable. Check off when grounded; update the main doc at the same time.                                                                                                                                 |

**Writer's test for the main doc:**

- *Would a reader over-generalise this fact without its qualifier?* → keep the qualifier
  inline ("in the inspected demo job", "in the 85-template census", "repo access denied").
  Scope is part of the fact.
- *Does the sentence explain how you worked, why you wrote it that way, or what changed?* →
  it belongs in the log.
- *Do two values or readings compete for the same fact?* → the main doc states only the
  proven part plus a one-line ambiguity flag ("field count depends on the counting rule");
  the values, their sources and the question that would settle it go to the TBD's
  *Ambiguities & contradictions*.

**Tone.** Neutral and attributed. No verdict openers ("No.", "Wrong."), no opinion adjectives
("stuck", "the costly kind", "the opposite of"), no superlatives ("only", "biggest", "never")
unless the scanned universe is named in the same sentence.

When a claim is revised (new evidence contradicts an earlier answer), move the superseded
answer **plus its evidence** into the log with a date heading — the main doc silently keeps
only the current truth.

### 1. Collect the input

Gather, in order of authority: the question list (file or pasted), the user's `Potential answers` /
claims section, prior conversation context, and pointers to vault or repos. If the file lives
outside the workspace, copy it into `raw/` (e.g. `raw/notes/Ingestion/`) so the run is reproducible,
and cite the copied path.

**Source register.** List every source the run may read, with its class — the class caps
what a fact from it can prove:

| Class           | Examples                                                  | Can prove                                                    |
| --------------- | --------------------------------------------------------- | ------------------------------------------------------------ |
| `production`    | the code / data that runs for real                        | production behaviour (Proven)                                |
| `deploy-config` | deployment manifests, infra-as-code, feature flags        | intended deployment (Proven as config, not as live state)    |
| `platform`      | shared libraries, SDKs, frameworks the producers use      | what is *possible*, not what is *used*                       |
| `demo`          | examples, prototypes, teaching repos                      | demo behaviour only — never production behaviour             |
| `docs`          | design docs, RFCs, runbooks, wiki pages                   | Documented at most                                           |
| `interview`     | transcripts, voice-of-customer notes, "I was told"        | Reported at most                                             |
| `data`          | metrics, dashboards, inventories, exports                 | measured values at a date (Proven, dated)                    |

For each git source record path, class, remote URL and HEAD commit (`git -C <repo> rev-parse HEAD`,
`git -C <repo> remote get-url origin`). The register lives in the log's *Method* section; its
commits feed the main doc's *Source revisions* table.

### 2. Reframe the questions into a concentric concept map

Raw questions are ad hoc: they mix levels, assume vocabulary they never define, and ask about
one case when the reader needs the general concept. Reframe them as the **concepts a
consolidated product doc on the subject would cover**, arranged in three concentric rings.
A concept may only use concepts from its own ring or a ring further in.

| Ring           | Holds                                                                                                                  | Test                                                                                  | Generic shape                                                                                   |
| -------------- | ---------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| **Core**       | Standalone, foundational concepts: what exists, how it is defined or stored, its size and shape                        | Answerable from one source, using no other concept of this doc                        | inventory of sources/entities · the model or contract and how it is stored · its complexity     |
| **Composed**   | Concepts pieced together from core concepts by one simple mechanism: how the core thing is produced, assembled, linked | Needs ≥ 1 core concept + one mechanism; usually one more source                       | how the model is built · a simple combination of two core parts                                 |
| **Peripheral** | Concepts that span systems, repos or teams, carry state or time, or concern running at scale                           | Needs composed concepts + cross-system or runtime evidence                            | stateful / cross-system combinations · operations, cost, limits · migration and evolution       |

The domain-specific version of this table (what "core" means for search indexes, for an org
process, for a product feature…) lives in `references/cases/`, never in this file.

Rules:

- **Concepts, not questions.** One question may map to several concepts; several questions
  may collapse into one concept. Split compound questions, merge duplicates.
- **Classify by dependency**, not by how hard the question feels: if concept B's
  definition uses A, B sits in A's ring or further out. Within a ring, order by dependency,
  then from inventory → shape → exceptions.
- **Name concepts, not asks.** A section title is a noun phrase naming the concept
  ("Data model complexity", "Approval workflow"), never the question. The doc title names
  the consolidated subject ("Payment data modelling use cases"), not the ad-hoc request.
- **Seed claims** (`Potential answers`, user assertions) attach to the concept they support.
- **Ids** are `{ring}.{concept}` (`1.2` = core ring, second concept), cited as `§1.2`. The
  output doc, the log and the TBD reference each other through them without restating.
- **Traceability.** Every raw question maps to ≥ 1 concept id; the mapping lives in the
  TBD doc's *Question traceability* table. A raw question no concept covers means a concept
  is missing. A concept no question asked for is allowed only when an outer-ring concept
  needs it as vocabulary.

Present for confirmation, in one short message, and wait for an OK: the ring outline
(concept titles + one-line definition + "builds on §x.y") and the question → concept
mapping.

### 3. Capture the structure into the output doc

Create `output/investigation-{slug}.md` (or the workspace's output folder) from
`references/templates/investigation-output.md`: rings as H2 groups, one H3 per concept with
its one-line definition and a `_Pending._` body, and the `Source links` frontmatter (the raw
question file, seed claims). Create the `-tbd.md` skeleton at the same time with the
*Question traceability* table (every concept `pending`). Both exist **before** any answering
— together they are the state object the user can stop and resume against. The concept
structure lives in the main doc (it *is* the answer structure); the log and TBD reference
it by id, never restate it.

### 4. Answer in waves, flag gaps, stop on dry material

Answer ring by ring, inner ring first, concepts in id order. For each concept:

1. **Context first** — reuse what earlier waves and inner-ring concepts already established; never
   re-derive.
2. **Vault second, all of it** — the wiki first, then `raw/` notes and data, earlier
   `output/` docs (inventories, orphan or registry pages, previous investigations), then the
   **peer vaults** the workspace names (AGENTS/CLAUDE pointer docs, `--vault` peers). Grep
   for the concept's identifiers (entity, artifact, job, image or index names), not only
   for wiki titles.
3. **Checked-out sources third** — only if the vault lacks the answer and a local checkout can
   provide it. Every number or quote carries `file:line` (rendered per *Evidence format*).
4. **Flag every gap** as a checkbox in the `-tbd.md`: what is missing, why it blocks, where
   it could plausibly be found. A high-level gap is **decomposed**: what would answer it,
   what would that need, recursively — so the gap list stays concrete.
5. **Maturity per fact** (invariant 1) in the main doc; the TBD's roll-up gives each concept
   the maturity of its weakest load-bearing fact.
6. **Not found ≠ false** (invariant 2): a seed claim missing from the sources at hand is
   written as *Unverified — not found in {sources}* and gets a TBD item naming where to look
   next (another repo, a design doc, the owning team).
7. **Ambiguity goes down, not out**: when sources disagree or a value depends on a
   convention, the main doc keeps the proven part and a one-line flag; the detail goes to
   the TBD's *Ambiguities & contradictions*.

**Evidence format.** Destination outside the vault → evidence must resolve for a reader
without the workspace: a permalink pinned to the recorded commit with a line **range**
covering the cited block (`{web-url}/-/blob/{sha}/{path}#L{a}-{b}` or
`{web-url}/blob/{sha}/{path}#L{a}-L{b}`), never a local absolute path or a `…/` elision;
private `[[wikilinks]]` are replaced by their public source, or dropped with the fact
inlined. Destination inside the vault → `[[wikilinks]]` and `file:line` are fine, still
pinned to a commit in *Source revisions*.

**Relevance filter.** Keep evidence that serves the audience's decision; internal wiring
the audience doesn't act on (policies, registry configs, tests that merely confirm it) goes
to the log as "available if needed".

**Decision-grade patterns.** When a concept is a pattern or option the reader may adopt,
close it with two optional blocks: *Limits to assess* (canonical vendor/standard docs +
measured thresholds from existing records) and *Validation before adoption* (what must be
demonstrated, reusing existing test plans and runbooks). When the vault defines an adoption
or maturity model, segment the observed instances by it. Name the 1–2 axes that separate a
ring's concepts in the ring's intro line.

**Visible scope.** A blocking gap that limits a fact (access denied, producer not verified)
is shown inline as a scope note next to that fact, and tracked in the TBD. Each ring ends
with one line: *Evidence checked {date}: {what was inspected}. Not performed: {benchmarks,
live inspection, reconciliation…}.*

Reasoning that shaped an answer (why interpretation A beats B, what a claim's mechanism
really is) goes to the log, phrased as considerations. Scope qualifiers are not reasoning:
they stay with the fact.

Parallel research sub-agents (read-only, one per source, the agent stays sole writer) are
appropriate when a wave needs several independent sources. Brief each with the ring's
concepts, the already-established facts, and a word budget.

**Trace before stopping.** For each gap that blocks a concept, run the tracing ladder and
log each rung as "searched: …" on the TBD item:

1. the identifier across the whole vault and peer vaults (step 4.2);
2. inventories and deployment records (who runs / owns an artifact with that name);
3. deploy-config sources for the identifier (manifests, flags, aliases);
4. code-host search across the organisation for the identifier;
5. the doc space for design docs, runbooks, RFCs naming it;
6. the owning team (an interview request is a valid TBD item).

**Stop when a full wave produces no new grounded answer** and every blocking gap has been
traced — i.e. only Unverified claims remain and every gap needs material not reachable
from the workspace. Stopping at any point keeps all
progress: the traceability table marks concepts `answered / partial / pending` and the TBD
list is the resume pointer.

### 5. Emit the TBD summary

When stopping (dry material or user says stop), write `output/investigation-{slug}-tbd.md`
from `references/templates/investigation-tbd.md`: the maturity roll-up for every concept,
the ambiguities & contradictions, all missing/unverified information as `- [ ]` checkboxes (grouped:
missing information / next questions / ideas), each item saying what closes it. This is the hand-off
doc — the next round starts from it, checking boxes as gaps close.

### 6. External sources round (repeatable)

The user proposes path(s) or repo(s) to fill flagged gaps:

1. **Intake** — follow `references/templates/source-intake.md`: read the external source
   read-only, extract only what maps to a `§#.#` gap, and write an intake section into the
   output doc's external-sources table (path, what it covered, which gaps it closed).
2. **Consolidate raw → source page** — persist durable findings into the vault first: a source
   summary page (`wiki/sources/source-{slug}.md`, factual only) via `/second-brain-ingest`
   rules. The wiki is the only place later rounds read from — not the external path.
3. **Wiki second** — update or create wiki pages from that source (the ingest skill owns page
   shapes and categorization).
4. **Answer with double citation** — re-answer the targeted `§#.#`s: reference the wiki page
   AND **inline the key info** in the output doc (quote the number/fact verbatim), because the
   wiki may be modified later while the doc must show what the answer was based on. If the
   new evidence **contradicts** the earlier answer, log the superseded answer + evidence in
   the `-log.md` (dated) before correcting the main doc. Raise the fact's maturity in the main doc
   and the TBD roll-up, check off the gap, add new lower-level gaps the new material surfaced.
5. **Loop or stop** — if new gaps appeared and the user supplies more sources, repeat. Any
   stop point regenerates the `-tbd.md` so it stays the current truth.

### 7. Retro — learn from the human-edited final

When a human reworked an output doc into a final (edited, trimmed, published), the edits are
the best signal of what the skill got wrong. Follow `references/templates/investigation-retro.md`:

1. **Normalise the final** into `output/investigation-{slug}-final.md`: strip export/clipping
   formatting (escapes, `<br>`, bold headers, long URLs → `repo/path:lines`), keep content.
2. **Diff section by section** against the generated doc: what was cut, added, reworded,
   regrouped, re-scoped, and why it matters.
3. **Name the patterns** behind the edits (2–9 lines, each with one example).
4. **Check the vault** for context that already held what the human added — the "missing
   context" list splits into *in the vault, unused* and *not in the vault, worth ingesting*.
5. **Propose skill changes** grouped by theme, prioritised; apply only on the user's OK.
6. **Feed the case:** add the ring mapping and lessons to `references/cases/` —
   anonymised (see the cases README).

Write the result to `output/investigation-{slug}-retro.md`.

## Rules & boundaries

- Never invent facts to close a gap; a gap stays open until grounded.
- Never mark a claim false for lack of evidence; Unverified until Proven evidence contradicts it.
- Never let two values for the same fact sit in the main doc; one proven value + a flag,
  the rest in the TBD.
- Never modify external sources; findings land in the vault, never in the checkout.
- The vault is the knowledge boundary: if a claim isn't in the wiki or a raw source, it is a
  gap, not an answer.
- One owner per artifact: answers live in the output doc (scoped, maturity-tagged facts); reasoning,
  superseded content and method notes live in the `-log.md`; open items live in the
  `-tbd.md` as checkboxes; durable facts live in the wiki. The `-tbd.md` summarizes and
  never re-answers; the `-log.md` never holds current evidence.
- Large sources: fan out read-only sub-agents; the main agent writes.
- A fact's maturity never exceeds what its source class can prove (`demo` code cannot prove
  production behaviour; `platform` code proves capability, not usage).
- Cases under `references/cases/` are anonymised: no internal product, team, people,
  document or niche technology names — generic roles and categories only.

## Chaining

- Closing gaps with a real source → `/second-brain-ingest` (source page + wiki pages).
- Staging the run's files → `/change-management-1-stage` → `/change-management-9-log`.
- A wiki-wide check after many rounds → `/second-brain-lint`.
