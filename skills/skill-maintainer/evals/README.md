# Evals — testing this skill

Evals pin the two halves of this skill: the **script half** (conversation
discovery + digest) is checked by unit tests and a deterministic eval runner;
the **agent half** (reading the skill-factory rules, producing a design brief
and a skill) is checked by reviewable eval cases.

## Layers

| Layer | What | How to run |
| --- | --- | --- |
| Unit tests | `scripts/test_*.py`: readers, digest builder, orchestrator exit codes — against synthetic fixtures, never real conversations | `skill-maintainer.sh --test` |
| Script eval | `evals/run_evals.py`: a small end-to-end pass over a synthetic db/jsonl pair, asserting the digest contract (exit codes, JSON keys, statuses) | `skill-maintainer.sh --eval` |
| Agent eval cases | `evals/cases/*.md`: input → expected skill behaviour, reviewed by a human or a reviewer agent after a real run | trigger the skill, then score the case |

## Eval cases

| Case id | Behaviour | Input | Checks |
| --- | --- | --- | --- |
| a-single-session | `count=1` default: digest the most recent session only, brief names one skill from one prompt | the fixture session in `scripts/test_conversation_lib.py` (via `--eval`) or the real last session | digest has exactly 1 session; design brief §1 quotes ≥1 verbatim prompt |
| b-multi-session | `count=3`: prompts across three sessions are kept apart; no prompt from session N is attributed to N+1 | synthetic db with 3 sessions | digest lists 3 sessions, each with its own prompts |
| c-clarify-or-proceed | When the conversation leaves a design gap (no trigger phrases, ambiguous output) the agent asks ≤ the open questions; when there is no gap it proceeds without questions | a conversation that omits the output location | brief §5 lists the gap; the agent asks before creating — or proceeds when §5 is "none — proceed" |
| d-permission-first | Before writing into the skills repo the agent accesses it (read `skills/AGENTS.md`), so harness permission prompts fire before work starts | any run | tool log shows the AGENTS.md read before the first write |
| e-evals-created | The created skill ships evals: `evals/` (or `scripts/test_*.py`) exists and runs green for the new skill | any run | the new skill's own eval command exits 0 |

## Adding a case

1. Copy `../references/templates/eval-case.md` to `cases/{letter}-{slug}.md`.
2. Register it in the table above with one behaviour per case.
3. If the case is script-checkable, extend `run_evals.py` (assertions live in
   code; the case file documents them).
4. Run `skill-maintainer.sh --eval` and record the outcome in the case file.

## When evals fail

- Digest contract broken (missing keys, wrong exit codes) → fix
  `scripts/conversation_lib.py` or `conversation_digest.py`, keep tests green.
- Agent behaviour drift (asked when it should proceed, skipped permission
  access) → sharpen the process step in `SKILL.md`, or add a rule; do not edit
  eval cases to match the drift.
