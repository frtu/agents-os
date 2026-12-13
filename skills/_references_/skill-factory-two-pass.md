# Skill factory — two-pass mode (opt-in)

**Load this file only when the user explicitly asks for two-pass mode** while creating or refactoring a skill: "two-pass", "2-pass", "dry run first, then real", "plan the skill change, then apply it". Never switch it on by yourself, not for a large change, not for a risky one. Without that ask, the regular run in [`skill-factory.md`](./skill-factory.md) applies unchanged, and this file is not read.

This file adds **no rules of its own** about what a skill contains. It only splits the run of [`skill-factory.md`](./skill-factory.md) (and of any skill that follows it, such as `skill-maintainer`) into two passes. Every step, check and rule still comes from that file.

## The two passes

| Pass | Name | Does | Writes |
| --- | --- | --- | --- |
| 1 | **Dry run** | Runs **all** the logic of the regular process: reads, searches, decisions, design, clarifying questions. Every action that would change something becomes a task in the plan instead of being done | The plan only, outside the skills folder |
| 2 | **Real run** | Executes the plan's tasks in order, exactly as written. No new design and no new decisions | The skill files, README, tests, staging |

## Pass 1 — dry run: capture every task

1. Follow [`skill-factory.md`](./skill-factory.md) steps 1–8 (or the calling skill's process) **in full**, in the same order, with the same reads, catalog search, design choices and questions. Ask the questions in this pass: pass 2 must not need to ask anything.
2. **Do anything read-only** (read files, search, list, run read-only scripts, `--help`, `--dry-run`). **Don't do anything that changes state.** Instead, write each such action as a task in the plan (fill in [`templates/skill-factory-two-pass-plan.md`](./templates/skill-factory-two-pass-plan.md)):
   - creating, editing, moving or deleting a file → the task gives the path and the exact content or edit (old → new text), never "update the README";
   - a command that writes (a script without `--dry-run`, `git mv`, `git add`, `./link-skills.sh`) → the exact command line;
   - a check that can only run once the files exist (tests, evals, `--help` on a new script, the step 7 verify and leak scan) → the exact command and its expected result.
3. Number the tasks in execution order. Each task names the `skill-factory.md` step it comes from, so pass 2 can look up the rule instead of repeating it here.
4. Save the plan **outside the skills folder** (the agent's scratch or temp folder), never inside a skill. Show the user its path and its task list.
5. **Stop.** Start pass 2 only when the user says so, unless they asked for both passes in one go.

## Pass 2 — real run: execute the plan

1. Read the plan. Check that its *Base* (git state recorded in pass 1) still matches. If the files changed since, stop and rerun pass 1.
2. Execute the tasks in order, exactly as written. Tick each one in the plan as it completes.
3. **No new logic.** If a task can't be applied as written (text not found, test fails, a new gap appears), stop at that task, record why in the plan and report. Fix the plan (rerun pass 1 for that part) rather than improvising.
4. Finish as the regular run does: [`skill-factory.md`](./skill-factory.md) step 7 (verify, leak scan) and step 8 (stage, hand off, never commit) are tasks in the plan, so they run here.

## Rules

- **Opt-in only.** Explicit user ask, for creating or refactoring a skill. Using or reading a skill is never two-pass.
- **One owner.** What to build and how to check it lives in `skill-factory.md` and the concept files. Point to their steps; don't copy them into the plan or into this file.
- **Not a script's `--dry-run`.** That flag ([`skill-factory-scripts/rules.md`](./skill-factory-scripts/rules.md)) belongs to one script. Two-pass mode is about the agent's whole run. Pass 1 may call scripts with `--dry-run`, and pass 2 calls them for real.
- **No identifying information in the plan's examples** either; the plan is a temp file, but the content it carries is what will be published ([`../AGENTS.md`](../AGENTS.md) → *No identifying information*).

## Why the passes mirror the script pattern

Two-pass mode is the same plan/execute separation that scripts follow, applied to the agent's own run — the script-side rules in [`skill-factory-scripts/script-layering.md`](./skill-factory-scripts/script-layering.md) (*stateless executors*, *inter-step contracts are documents*) explain why the passes are shaped this way:

| Script pattern | Two-pass equivalent |
| --- | --- |
| Planning step is read-only and common to every mode | Pass 1 does all reads, searches and decisions, and changes nothing |
| The plan document (JSON) is the only input the executor needs | The plan file is the only input pass 2 needs; pass 2 re-derives nothing |
| Same plan + same executor → same work; a human can inspect or edit the plan in between | The user can review or amend the plan between passes; pass 2 executes it as written |
| Executor adds no new logic; a mismatch with the plan is a stop, not an improvise | Pass 2 applies tasks exactly; a task that can't be applied stops the run (rule 3 above) |
| Base/up-to-date check before acting | Pass 2 re-checks the Base git state before task 1 (step 1 above) |

When a skill you build in two-pass mode also gains a plan/execute script pair, keep the two plans distinct: the factory plan (this file) sequences *your* file edits; the skill's own plan document (script-layering) is a runtime artifact of the skill. They share the shape, not the content.
