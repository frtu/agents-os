# Eval cases — registry

Each case pins **one** behaviour of `skill-maintainer`, following
`../references/templates/eval-case.md`. Script-checkable assertions run in
`../run_evals.py`; agent-behaviour cases are scored after a real run by a human
or a reviewer agent.

## Index

| Case id | Behaviour | Input | Kind | File |
| --- | --- | --- | --- | --- |
| a-single-session | `count=1` default digests exactly the most recent session; the design brief quotes its verbatim prompts | 3-session synthetic fixture (`run_evals.py` E2) or the real last session | script + agent | `a-single-session.md` |
| b-multi-session | `count=3` keeps each session's prompts separate — no cross-session attribution | 3-session synthetic fixture (E3) | script | `b-multi-session.md` |
| c-clarify-or-proceed | A design gap in the conversation → the agent asks the open questions from the brief; no gap → it proceeds without questions and says "none — proceed" | a conversation missing the output location | agent | `c-clarify-or-proceed.md` |
| d-permission-first | The agent reads `skills/AGENTS.md` (and the skill-factory reference) **before** the first write into the skills repo, so permission prompts fire up front | any real run | agent | `d-permission-first.md` |
| e-evals-created | A skill created by this skill ships its own evals and they pass | any real run | agent | `e-evals-created.md` |
| f-no-identifying-info | No file of the created skill (`SKILL.md`, references, scripts, tests, fixtures, evals) contains a person, project, folder, file name, date or path from the source conversation; the report lists the leak-scan terms | any real run | script + agent | `f-no-identifying-info.md` |

## Rules for adding a case

- One behaviour per case; if two cases always fail together, merge them.
- Agent cases name the **observable evidence** a reviewer checks (tool-log
  order, asked questions, produced files) — not "the agent behaved well".
- Script cases live in `run_evals.py` (E-numbers) and only reference the
  fixture; the case file documents intent.
- Score a run against the case's assertions and record the outcome in the case
  file's Result table. Repeated agent-side failures sharpen `SKILL.md`, never
  the case.
