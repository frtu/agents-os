---
name: skill-maintainer
description: >
  Create a skill from past agent conversations: reads the previous N
  conversations (default 1) from the agent's session storage (OpenCode SQLite
  or Claude Code JSONL), digests them into prompts / plan / work evidence /
  clarifications, reads the skills folder's AGENTS.md and the skill-factory
  rules, then creates the skill following those rules. Accesses the skills
  folder first so harness permission approvals fire before work starts. Asks
  clarifying questions only when the conversation leaves a real design gap;
  otherwise creates the skill without asking. Makes sure the created skill
  ships evals, and runs them. Use when the user says "create a skill from this
  conversation", "turn what we just did into a skill", "skill-maintainer",
  "make a skill from the last session", or "capture this as a skill". Differs
  from reading a single SKILL.md for use (read mode): this creates new skills
  in write mode, grounded in conversation evidence.
allowed-tools: Bash(*skill-maintainer/scripts/skill-maintainer.sh*) Bash Read Write Edit Glob Grep Skill
version: 0.1.0
---

# Skill Maintainer — from conversations to skills

Turn "what we just did" into a skill: evidence first, rules second, creation
third. A good run produces a skill whose `SKILL.md` process is grounded in what
the conversation actually did (deterministic steps become scripts, judgement
stays prose), registered in the library, with evals that run green — and it
asks the user nothing that the conversation already answered.

## Files

| File | Load when |
| --- | --- |
| `skills/AGENTS.md` (in the target skills folder) | Always, **first**: the write-mode rule — it says to load the skill-factory reference |
| `<skills-dir>/_references_/skill-factory.md` | Always, second: the step-by-step creation rules this skill follows |
| `references/templates/design-brief.md` | Step 3: the brief skeleton that structures what the conversation proved |
| `references/templates/eval-case.md` | Step 6: the eval-case skeleton for the created skill's evals |
| `skill-maintainer/evals/cases/README.md` | Step 6: the registry of this skill's own eval cases (what good looks like) |
| `references/usage.md` | Only for the digest JSON schema, exit codes, or library reuse |
| `<skills-dir>/_references_/skill-factory-two-pass.md` | **Only** if the user explicitly asks for two-pass mode (dry run, then real run): it wraps steps 1–8 below |

## Access first — before any work

**Read the target skills folder's `AGENTS.md` and
`_references_/skill-factory.md` as the first actions**, before reading the
conversation in full and before drafting anything. This is deliberate: the
read triggers the harness's permission approval for the skills folder, so a
denied permission costs seconds, not a finished draft. Also read the skills
folder's `README.md` catalog (step 2 of the factory rules needs it). If the
read is denied, stop and report; do not work around it.

## Determine the input

- **Session count**: the user said how many (`x conversations`), else 1.
- **Scope**: the current working directory's sessions when the conversation
  tool supports it; otherwise all sessions, newest first.
- Ask nothing at this stage — the digest decides what matters.

## Process

1. **Access the skills folder** (see *Access first*). Record the target
   `<skills-dir>` — the folder whose `AGENTS.md` you read.

2. **Digest the conversations.**

   ```bash
   <skills-dir>/skill-maintainer/scripts/skill-maintainer.sh conversations digest --count {N} --json
   ```

   - Exit `0`: read `digests[].digest` — `user_prompts` (verbatim asks),
     `plan_steps` (the todo trail, final state), `narrative` (what the agent
     did and reported), `questions`/`answers` (what was already clarified),
     `files_touched`, `tool_counts`, `errors`.
   - Exit `1`: `read-error` — report the session and stop; a partial digest is
     not a basis for a skill.
   - Exit `2`: no sessions found — ask the user which conversation they mean.

3. **Write the design brief.** Read
   `references/templates/design-brief.md` and fill it from the digest: what
   was asked (verbatim), what was done, the deterministic-vs-judgement split,
   and the proposed skill (name, triggers, scripts, evals). The brief stays in
   the conversation; it is not written to disk.

4. **Clarify only on real gaps.** A gap is a design decision the conversation
   does not answer **and** the factory rules cannot default: the output
   location, a name collision with an existing skill, an ambiguous subject,
   a conflict with the user's own rules. Use the question tool once, listing
   exactly the gapped items with options. If there is no gap — **do not ask;
   create the skill now** and note "none — proceed" in the brief's Questions
   section.

5. **Create the skill** following the factory rules step 3–5 (structure,
   compose-don't-copy, generic-vs-specific): `SKILL.md` per the frontmatter
   contract, `references/` for anything the process loads, `scripts/` for
   every deterministic step the conversation proved (utils + tests, layered;
   the conversation's own steps, rebuilt with illustrative values, are the first
   test fixtures), `config/` for
   data. `allowed-tools` hint per its process.

6. **Create the evals — never skip.** For the new skill:

   - Script-backed work → `scripts/test_*.py` (stdlib `unittest`, synthetic
     fixtures in temp dirs). Keep the conversation's **shape** (counts,
     statuses, edge cases such as spaces in names) but **none of its names,
     paths, dates or people**. Replace them with illustrative values first
     (`Fred`, `retrieval`, `Interview Fred.md`), and with generic labels (`Project A`)
     only when nothing illustrative fits (`AGENTS.md` → *No identifying information*).
   - Behaviour worth pinning (a trigger, a status mapping, an output format,
     this skill's own contract) → `evals/` with `README.md` (registry) and one
     case per behaviour, following `references/templates/eval-case.md`.
   - Run them; they must exit 0 before you report. Record the run.

7. **Register, verify and scan for leaks.** Update the skills folder's `README.md` (Skills
   Library, dependency tree + Mermaid, environment variables if any) in the
   same change, then run the factory checklist (`skill-factory.md` step 7):
   frontmatter parses, referenced paths exist, `--help` exits 0, tests pass,
   README edges match real references. Then run the factory **leak scan**
   (`skill-factory.md` step 7), using terms taken from the digest (names, folders, files,
   dates, project words in `files_touched` and `user_prompts`). Fix every hit
   and re-run the tests.

8. **Report.** Give the user: the created skill's path and one-line job, the
   evals created and their result, the README registration, the leak scan
   (terms checked, hits fixed), and the open
   questions asked (or "none — proceed"). Offer `/change-management-1-stage`
   to stage.

## Rules

- **Evidence over recall.** Every claim in the brief cites digest data
  (prompts, todos, files). What the digest does not show is a question, not an
  assumption.
- **Ask only on gaps; create first otherwise.** The default is to build.
  Batch questions, never drip them.
- **The skills folder's rules win.** If its `AGENTS.md`/factory rules conflict
  with anything here, follow them and say so.
- **Read-only outside the new skill folder.** Only `skills/{new-skill}/` and
  the skills `README.md` are modified. Never commit unless asked.
- **No secrets, no identifying info.** Conversation digests carry tokens, URLs,
  people, project names, file paths and dates. None of it goes into any file of
  the skill, tests and evals included (`AGENTS.md` → *No identifying
  information*). The leak scan in step 7 is part of done.
- **Evals are part of done.** A created skill without running evals is not
  finished, whatever else is true.

## Chaining

- `/change-management-1-stage` → `/change-management-9-log`: stage and log the
  created skill when the user asks.
- `/second-brain-ingest`: ingest the conversation's artifacts into a vault if
  the user wants the knowledge kept.
