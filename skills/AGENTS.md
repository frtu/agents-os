# AGENTS.md — Skills library

Instructions for any LLM coding agent working in `skills/`, whatever the vendor or harness.

## Stay agent-agnostic

Any LLM must be able to use and maintain these skills. When you write or edit a skill or these docs:

- **Describe actions, not one vendor's tools.** Write "read the file", "run the script", "ask the user" rather than a harness-specific tool name. Shell commands and scripts are the portable layer.
- **Keep the portable core in `SKILL.md`.** `name` + `description` + the Markdown process must be enough on their own. Harness-specific frontmatter (`allowed-tools`, …) is an optional hint other agents ignore; never put rules there.
- **No vendor names or vendor paths** in `SKILL.md`, templates or these docs. Use `<skills-dir>` for the skills directory. Harness-specific paths and behaviour live only in README → *Agent-Specific Setup* and in `link-skills.sh`.
- **`/skill-name` is a convention**, meaning "invoke that skill" (or "follow `skill-name/SKILL.md`" for agents without skill loading).
- A skill whose **subject** is a specific harness (e.g. `claude-permissions-compress`) is fine; say so in its `description`.

## No identifying information

Skills are shared and published. Nothing in a skill may point back to the user, their organisation or their data. This covers **every file**: `SKILL.md`, references, templates, config, scripts, **tests, fixtures and evals**.

- **Never:** names of people (including first names and initials), emails, user or machine paths (`/Users/…`, `~/…` with a real layout), real project, team, product, customer or vendor names, internal systems, hostnames or URLs, ticket and meeting ids, real dates, real file and folder names copied from the user's workspace, real figures, or quoted conversation text.
- **Replace, in this order.** First choose an **illustrative** substitute: a realistic, made-up value of the same kind, so examples and tests still read naturally. Fall back to a **generic** label only when no good illustrative value fits (it would be ambiguous, misleading or still identifying).

  | Real value | 1. Illustrative (preferred) | 2. Generic (fallback) |
  | --- | --- | --- |
  | Person's name | `Fred`, `Alice` | `Person A` |
  | Project or product | `retrieval`, `billing` | `Project A` |
  | Team or org | `platform-team`, `Acme` | `team-a`, `Company A` |
  | File or folder | `interviews/Interview Fred.md` | `docs/Note A.md` |
  | Date | a plausible made-up date, e.g. `2025-03-14` | `2000-01-01` |
  | Host, URL or email | `search.example.com`, `fred@example.com` | `host-a.example.com` |

  An illustrative value must not be the real one, nor another real value from the same source (no swapping two real colleagues' names). A fixture keeps the **shape** of the real case (how many files, which statuses, spaces in names), never its values.
- **Case files** (`references/cases/`) may name the **subject** (a team, a system, a document type) because that is their job. They still never carry personal names, emails, user paths or private URLs.
- **Before you finish, scan for leaks.** Run the check in [`_references_/skill-factory.md`](./_references_/skill-factory.md) step 7. A hit blocks "done".

## Read first

**Before any change, read [`README.md`](./README.md).** It is the source of truth for:

- **Skills Library** — the catalog: what exists and what each skill does.
- **Skill Dependencies** — the tree + Mermaid graph of which skill invokes or feeds which.
- **Skill Internal Structure & Composition** — folder layout, frontmatter, generic-vs-specific (template + case registry), reuse mechanisms, naming.

Don't duplicate those conventions here or in a skill. If a convention changes, update the README.

## Read mode vs write mode

| Mode | When | Load |
| --- | --- | --- |
| **Read** | You use, run, explain or review a skill without changing it | Its `SKILL.md`, and only the references it says to load. [`_references_/skill-factory.md`](./_references_/skill-factory.md) is optional |
| **Write** | You create a skill, or edit a skill's `SKILL.md`, references, scripts or config | **Required:** [`_references_/skill-factory.md`](./_references_/skill-factory.md) before any change. It holds the step-by-step rules (catalog search, structure, script layering, compose-don't-copy, generic vs specific, README registration, verify, stage) |

In write mode, `skill-factory.md` tells you when to load a design concept from [`_references_/README.md`](./_references_/README.md) (e.g. extensible dictionary, case studies) and, for `scripts/`, the rules in [`_references_/skill-factory-scripts/`](./_references_/skill-factory-scripts/README.md). Load **only** the concept whose symptom matches.

**Two-pass mode** (dry run that captures every task, then a real run that executes them) is opt-in: use it only when the user explicitly asks while creating or refactoring a skill. It lives in [`_references_/skill-factory-two-pass.md`](./_references_/skill-factory-two-pass.md); the regular run never loads it.

## Known debt

- `second-brain/scripts/relink-wiki.py` and `lint-unformat/scripts/relink-wiki.py` are copies that have drifted apart (`fix-table-wikilinks.py` is still identical). Give each script one owner before changing either.
- `unformat/` is an empty folder with no `SKILL.md`.
