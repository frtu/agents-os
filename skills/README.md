# Agent Skills Library

A collection of reusable skills for LLM coding agents that extend capabilities across document processing, knowledge management, interviews, code review, and workflow automation.

## Overview

This folder contains custom skills that can be symlinked into your agent's skills directory to add specialized functionality. Each skill is self-contained with its own configuration, scripts, and documentation.

Skills are **agent-agnostic**: a skill is a folder with a `SKILL.md` (YAML frontmatter + Markdown process) plus optional references and scripts. Any agent that can read files and run commands can use one: either its harness loads `SKILL.md` natively, or you point the agent at `{skill}/SKILL.md`. In this README, `<skills-dir>` is your agent's skills directory and `/skill-name` is the conventional way to invoke a skill (some agents use another syntax, or just "follow `skill-name/SKILL.md`").

## Installation

In case bash-fwk exist, can also run `cmdcreate link ./skills/link-skills.sh`

### Quick Start

Use the included `link-skills.sh` script to symlink skills to your agent's skills directory:

```bash
# Link a single skill to the default harness's <skills-dir>
./link-skills.sh second-brain

# Link multiple skills using wildcards
./link-skills.sh "second-brain*"

# Link for a specific harness (claude, opencode, codex, gemini, cursor, agents)
./link-skills.sh "second-brain*" opencode

# Link to a custom location
./link-skills.sh lint-unformat /path/to/custom/skills

# Link a skill that lives outside this library, by its folder path
./link-skills.sh /path/to/other-repo/my-skill
```

Harness names and their skills directories are listed in [Agent-Specific Setup](#agent-specific-setup).

### Recommendation

```
# Link all change management with git
./link-skills.sh "change-management*"

# Voice capture & Transcript
./link-skills.sh "lint-unformat"
./link-skills.sh "lint-transcript-normalise"
./link-skills.sh "transcribe-voice-memo"
./link-skills.sh "transcribe-youtube"

# Writing mgmt
./link-skills.sh "rewrite-clarity"
./link-skills.sh "review-*"

# (Optional) if you need a lot of diagramming
./link-skills.sh "architecture-diagram"
```

### Manual Installation

1. Identify the skill folder you want to install (e.g., `second-brain`)

2. Create a symlink from this folder to your agent's skills directory:

   ```bash
   ln -s /path/to/agents-os-frtu/skills/second-brain <skills-dir>/second-brain
   ```

3. Verify the symlink works:

   ```bash
   ls -la <skills-dir>/  # Should show your linked skills
   ```

## Skill Dependencies

Skills are organized into workflows and interconnected pipelines. Quick reference tree:

```text
Workflows & Dependencies
├── Change Management
│   ├── change-management (Router)
│   ├── ├─ change-management-0-resume (Optional)
│   ├── ├─ change-management-1-stage (Stage)
│   │  └─ change-management-9-log (Commit)
│   ├── ├─ change-management-2-refactor (Refactor)
│   │  └─ change-management-9-log (Commit)
│   ├── ├─ change-management-3-recon (Recon moves done outside git → git mv)
│   │  ├─ change-management-2-refactor [Ambiguous pairs]
│   │  ├─ change-management-1-stage [Optional: other files]
│   │  └─ change-management-9-log (Commit)
│   ├── ├─ change-management-5-backfill-list-of-files-n-references (Backfill one section/list → commit)
│   │  ├─ change-management-1-stage [Reuse: staging rules]
│   │  └─ change-management-9-log [Reuse: message format]
│   ├── ├─ change-management-6-backfill-all-log-md (Backfill loop: every uncommitted log section)
│   │  └─ change-management-5-backfill-list-of-files-n-references (Per section)
│   ├── ├─ change-management-7-diff (Export patch)
│   └── change-management-8-apply (Apply patch)
│         └─ change-management-1-stage [Optional]
│
├── Knowledge Management (Second Brain)
│   ├── second-brain (Setup · New workspace · Refresh READMEs)
│   ├─ second-brain-ingest (Ingest)
│   │  ├─ second-brain-lint (Health check)
│   │  └─ second-brain-query (Search & synthesize)
│   ├─ research (Incremental question investigation)
│   │  ├─ second-brain-query (Context & wiki answers)
│   │  ├─ second-brain-ingest [External rounds: source → wiki]
│   │  └─ change-management-1-stage [Optional: stage the run]
│   ├─ second-brain-ingest-advanced (Orchestrated 3-phase ingest, parallel writers)
│   │  ├─ second-brain-ingest (Page shapes & categorization rules)
│   │  ├─ lint-transcript-normalise [Optional: transcript sources]
│   │  ├─ review-engineering-director / rewrite-clarity [Optional: phase-3 lens]
│   │  └─ change-management-1-stage → change-management-9-log (On request)
│   └─ second-brain-refactor (Split a folder into subcategories)
│   └─ second-brain-reorg (Reorganize: theme areas / user taxonomy / carve an area)
│   └─ project-management (Obsidian PM scaffold: project / epic / story / bug / task pages + one-big-base dashboard)
│      ├─ second-brain-ingest [Grounding: the ingested PM wiki pages]
│      └─ change-management-1-stage [Optional: stage the scaffold]
│
├── Document Processing
│   ├── transcribe-voice-memo
│   │  └─ lint-transcript-normalise (Normalize)
│   │     └─ second-brain-ingest (Ingest) [Optional]
│   ├── transcribe-youtube (YouTube captions → timestamped .md per video)
│   │  ├─ second-brain-ingest [Optional]
│   │  └─ change-management-1-stage [Optional: stage the pages]
│   ├── inbox-triage (Transcript copy status)
│   ├── transcribe-document (PDF / image → full-text .md next to each file)
│   │  ├─ second-brain-ingest [Optional]
│   │  └─ lint-unformat [Optional]
│   ├── lint-unformat (Clean formatting)
│   │  ├─ second-brain-ingest [Optional]
│   │  └─ interview-2-capture-interview-q-a [Optional]
│   ├── meeting-minutes (Meeting captures: Q&A minutes + key-points recap)
│   │  ├─ lint-transcript-normalise [Optional: transcript sources]
│   │  ├─ interview-2-capture-interview-q-a [Boundary: hiring interviews; it invokes meeting-minutes for its Q&A note]
│   │  ├─ retrospective-3-report [Boundary: retrospectives]
│   │  └─ change-management-1-stage [Optional: stage the capture]
│   └── rewrite-clarity (Polish)
│      ├─ review-engineering-director
│      ├─ review-product-strategy
│      └─ retrospective-3-report
│
├── Skill Authoring
│   └── skill-maintainer (Past conversations → new skill, grounded + evaled)
│      └─ change-management-1-stage [Optional: stage the created skill]
│
├── Interview Workflow
│   ├── interview-eval (Router)
│   ├── ├─ interview-1-preparation (Prep)
│   ├── ├─ interview-2-capture-interview-q-a (Capture)
│   ├── │  └─ meeting-minutes [Q&A note `3a`, case B: hiring interview]
│   ├── └─ interview-3-post-review (Evaluate)
│   └── people-ingest (Feeds role data to prep)
│
├── Retrospective Workflow
│   ├── retrospective (Router)
│   ├── ├─ retrospective-1-gather (Pre-meeting: dossier + carry-over)
│   ├── ├─ retrospective-2-questions (Pre-meeting: questions by theme)
│   ├── └─ retrospective-3-report (Post-meeting: report / review)
│   │      ├─ lint-transcript-normalise [Optional]
│   │      └─ review-engineering-director (Exec framing) [Optional]
│   └── change-management-1-stage (Post-process each step)
│
├── People Workflow
│   ├── people-ingest (Router)
│   ├─ people-1-structure (Ladders, competencies, processes)
│   │  └─ people-2-member-reports (Direct report → role, skills, steps)
│   └─ people-3-leaders (Leader / stakeholder profile, multi-vault)
│      └─ people-1-structure [Optional: links role/skill when relevant]
│
├── Weekly Digest
│   ├── weekly-digest (Router)
│   ├─ weekly-1-aggregate (Phase 1)
│   └─ weekly-2-consolidate (Phase 2)
│
├── Review & Analysis
│   ├── review-engineering-director (Director lens)
│   │  └─ rewrite-clarity (Delegated word-level pass)
│   └── review-product-strategy (Product lens)
│
└── Utilities
    ├── transcribe-document
    ├── claude-permissions-compress
    ├── architecture-diagram
    ├── architecture-reverse-engineering
    │  ├─ architecture-diagram [Reads: mermaid-patterns.md]
    │  └─ change-management-1-stage [Optional: stage the doc]
    ├── bootstrap-python (New uv project + Spec-Kit skeleton)
    │  └─ change-management-1-stage → change-management-9-log [Optional: in a git repo]
    ├── llm-helper (OpenAI-compatible LLM gateway: models, chat, budget)
    ├── scan-es-template (ES search templates → per-template field CSVs)
    │  ├─ second-brain-ingest [Optional: ingest the CSVs]
    │  └─ change-management-1-stage [Optional: stage the CSVs]
    ├── transcribe-voice-memo
    └── transcribe-youtube (YouTube URL → transcript page)
```

### Dependency Legend

- **→ or ├─** — Hard dependency; must run in order
- **[Optional]** — Can enhance but isn't required
- **Router** — Coordinates sub-skills in sequence
- **Feeds to** — Provides input/context to downstream skill

## Skills Library

### Change Management Workflow

A multi-step workflow for staging, refactoring, and committing changes to git repositories.

- **[change-management](./change-management/)** — Router for multi-step change workflows. Stages files, refactors paths, and logs changes.
- **[change-management-0-resume](./change-management-0-resume/)** — Optional first step. Reads recent git history to reconstruct what was previously done.
- **[change-management-1-stage](./change-management-1-stage/)** — Stage git changes via `git add`.
- **[change-management-2-refactor](./change-management-2-refactor/)** — Refactor file paths using `git mv` while preserving git history.
- **[change-management-3-recon](./change-management-3-recon/)** — Reconcile moves done outside git: pairs each unstaged deletion with a same-named untracked file, checks content is identical, and replays the move with `git mv` so git records a rename. Discovers moves already made, where `-2-refactor` performs requested ones. Never commits.
- **[change-management-5-backfill-list-of-files-n-references](./change-management-5-backfill-list-of-files-n-references/)** — Backfill one git commit for a list of modified files (typically one `wiki/log.md` section): resolves provenance via `wiki/sources/` pages and the `raw/` documents they reference, stages following `-1-stage`'s rules, commits with `-9-log`'s message format. Unlike `-1-stage`/`-9-log` it **does commit** — invoking it is the explicit commit request. Unreferenced `raw/` files are never staged.

  ```text
  /change-management-5-backfill-list-of-files-n-references log_section=27   # or: files=a.md,b.md
  ```
- **[change-management-6-backfill-all-log-md](./change-management-6-backfill-all-log-md/)** — Uber loop for recovering a session whose `wiki/log.md` ran ahead of git: lists uncommitted log sections (oldest first), calls `-5` once per section (one commit each), then one final commit of the shared wiki files (portal, log, tbd, READMEs) plus the raw files they reference. Raw/ files no source page references stay uncommitted — un-ingested.

  ```text
  /change-management-6-backfill-all-log-md             # backfill everything uncommitted
  /change-management-6-backfill-all-log-md dry_run     # plan only
  ```
- **[change-management-7-diff](./change-management-7-diff/)** — Export current changes (staged, else unstaged) to a `.patch` file; `--ext txt` (any extension) gives `.patch.txt`. See [`CHANGE_MANAGEMENT_REPO_PATH`](#patch-file-directory-change_management_repo_path).
- **[change-management-8-apply](./change-management-8-apply/)** — Apply a patch file to the local repository.
- **[change-management-9-log](./change-management-9-log/)** — Final step. Creates a structured commit message from the staged diff (the conversation only supplies the why) and appends to wiki/log.md.

### Knowledge Management (Second Brain)

Build and maintain an Obsidian-based knowledge base with LLM assistance.

- **[second-brain](./second-brain/)** — Set up and maintain Obsidian knowledge bases with the LLM Wiki pattern. Three modes: (A) interactive wizard for a single vault; (B) generate a new workspace (`README.md`, `bootstrap.sh`, `skills/`, `sessions/`, `vault/`), asking for its theme before anything else; (C) refresh the README index: one README per non-empty `wiki/product/{area}/` and `wiki/projects/{project}/` folder, the workspace README's `## Product area` / `## Projects` sections, and a managed block in every `docs/wiki-schema*.md` / `docs/wiki-architecture*.md`. Layered scripts (`readme_lib.py` utils + `refresh_readmes.py` / `scaffold_workspace.py` orchestrators + `second-brain.sh` entry point); hand-written READMEs are never overwritten. Usage: `references/usage.md`.
  ```
  /second-brain new workspace                 # asks for the theme first
  /second-brain refresh the READMEs           # all workspaces under the current folder
  ```
- **[second-brain-ingest](./second-brain-ingest/)** — Process raw source documents into wiki pages.
- **[second-brain-ingest-advanced](./second-brain-ingest-advanced/)** — Orchestrate a large multi-source ingest with parallel writer sub-agents: atomic pages → bubble-up syntheses/references → optional external deliverable (e.g. a review). A pre-assigned slug contract (`plan.json`) plus script gates (scope, links, portal/log, staging lists) keep parallel writers safe and the run deterministic.
- **[second-brain-lint](./second-brain-lint/)** — Health-check the wiki for contradictions, orphan pages, stale claims, and missing cross-references.
- **[second-brain-query](./second-brain-query/)** — Answer questions against the knowledge base wiki and explore connections between topics.
- **[research](./research/)** — Incremental, stoppable investigation: restructure a question list into sequential themes (simple → complex, each reusing prior concepts), capture the structure in an output doc, answer by provenance-tagged waves (context → wiki → checked-out code) while flagging every missing reference, then emit a `-tbd.md` companion with confidence rates and next ideas. External-source rounds consolidate findings into the wiki first (source page → wiki → double-cited answers). Stoppable at any point without losing progress.

  ```text
  /research /path/to/questions.md                 # new investigation
  /research                                       # resume: picks up the existing output doc
  /research /path/to/questions.md /path/to/repo   # external-sources round for flagged gaps
  ```
- **[second-brain-refactor](./second-brain-refactor/)** — Split a wiki folder into subcategories when a new taxonomy is needed.
- **[second-brain-reorg](./second-brain-reorg/)** — One skill for all wiki restructuring: split a flat folder into theme areas derived from the vault purpose, impose a user-defined taxonomy, or carve a cross-cutting theme into its own domain. Supersedes `second-brain-area`, `second-brain-area-creation` and `second-brain-refactor` (kept for reference).

  ```text
  /second-brain-reorg resources/artifacts      # model proposes theme areas
  /second-brain-reorg split into data, metadata, infra
  /second-brain-reorg create area relevance-ranking
  ```
- **[project-management](./project-management/)** — Scaffold a project-management system inside an Obsidian vault: one page per work item (project = initiative, epic, story, bug, task) with a shared typed-frontmatter schema and checked parents, plus the one-big-base dashboard (`.base` file) whose vault-wide `Kind` filter gathers them all, and a second base of `this.file` views embedded in parent pages, product pages and the workspace page `workspace-{slug}.md` (the Portfolio page, and the `Parent` of its projects). Pages follow the placement convention (`initiative-{slug}/`, `epic-{slug}/`, leaves next to their parent, `product-{line}/` with `--product-line`). Terms: `references/dictionary.md`. Layered scripts (`pm_lib.py` utils + `scaffold_pm.py` orchestrator + entry point) render the templates; `--product-line` records the product on every kind (children take their parent's); `--owner` records the assignee on create, linked to their `people/members/` page when there is one; existing pages change with `--set KEY=VALUE` and are soft-deleted with `--delete` (`Deleted: true`, hidden by the bases); `Kind`, `Status` and `Priority` labels come from one file, `config/labels.json`, and `--convert` brings older pages to them and to their epic's folder; statuses `written` / `skipped-exists` / `modified` / `deleted` / `unchanged` / `base-written` / `base-exists` / `error`. Differs from `second-brain-ingest` (processes existing sources; this scaffolds a running system). Usage: `references/usage.md`.

  ```text
  /project-management "Plan a Garden" "Paint a Fence"    # pages + dashboard base
  /project-management "Plan a Garden" --dry-run          # report only
  /project-management "Raised Beds" --kind epic --parent "Plan a Garden" --owner "Alice"
  /project-management "Raised Beds" --set "Status=in progress"   # change properties
  /project-management "Raised Beds" --delete             # soft delete (Deleted: true)
  /project-management --portfolio workspace-garden.md    # embed the trackers in the workspace page
  ```

### Document Linting & Formatting

Clean up and normalize various document formats and sources.

- **[lint-unformat](./lint-unformat/)** — Clean up Slack formatting, emoji images, Zoom speaker images, whitespace issues, code blocks, and missing wikilinks. Includes table alignment and auto-linking features.
- **[lint-transcript-normalise](./lint-transcript-normalise/)** — Pre-ingest cleanup for auto-generated transcripts (Whisper/Zoom). Resolves garbled proper nouns against a JSON correction dictionary. `scripts/replace_from_dictionary.py` applies the dictionary without an agent (files, folders or stdin); the skill adds the optional layer that grows it.
- **[inbox-triage](./inbox-triage/)** — Check which transcripts in the origin vault (`global-inbox`) have been copied to a destination vault across the workspace root, display an origin→target table (sub-path after `raw/transcripts` only), and propose copies for the ones not yet filed. Read-only until the user approves.

  ```text
  /inbox-triage                             # scan default root, show table + proposals
  /inbox-triage /path/to/Workspaces --origin other-inbox
  ```

- **[rewrite-clarity](./rewrite-clarity/)** — Apply Amazon-style clear writing rules to documents; deck-design rules to pitches; engagement rules (hook, takeaway, action, honest urgency) to announcements and invites. Remove weasel words and improve clarity with data-driven language. Verbose phrases come from a committed dictionary (`config/word-replacements.json`) that `scripts/replace_words.py` applies without an agent; the skill grows it as new phrases are confirmed.
- **[meeting-minutes](./meeting-minutes/)** — Capture a meeting (transcript, notes, thread) in two granularities from templates: a faithful themed Q&A note, or a short key-points recap of only what was agreed ("what did we agree on", "draft my response for the thread") that can be posted back. A combined deliverable puts key points on top and detail + references below. Hiring interviews start at `interview-2-capture-interview-q-a`, which invokes this skill for its Q&A note; retrospectives stay with `retrospective-3-report`. Case registry covers recurring meeting shapes (e.g. security sign-off reviews, hiring interviews).

  ```text
  /meeting-minutes <transcript-or-notes>                # asks once: Q&A, key points, or both
  /meeting-minutes <source> mode=key-points tone-ref=<note.md>
  ```
### Interview Workflow

End-to-end candidate evaluation from preparation through final assessment.

- **[interview-eval](./interview-eval/)** — Main interview evaluation workflow router.
- **[interview-1-preparation](./interview-1-preparation/)** — Pre-interview preparation. Creates candidate source page with profile analysis, strengths/concerns, floor/target/stretch leveling and tailored questions. Generic skill bound to one vault: `references/vault-map.md` points to the vault's step pages, rubrics and ladders; `templates/` hold the output pages; `steps/` hold per-step overrides (system-design, engineering-screen).
- **[interview-2-capture-interview-q-a](./interview-2-capture-interview-q-a/)** — Capture interview transcripts into linked Q&A notes and condensed interview reports. The Q&A note is written by `meeting-minutes` (case B: hiring interview); this skill owns the report template, source routing and the candidate dossier.
- **[interview-3-post-review](./interview-3-post-review/)** — Post-interview evaluation. Creates structured evaluation page with scores, evidence, and recommendations.

### Review & Analysis Skills

Critical reviews from different perspectives (engineering, product, etc.).

- **[review-engineering-director](./review-engineering-director/)** — Act as a seasoned Engineering Director. Adversarially pressure-test proposals, board updates, promotion packets, and funding asks. Focuses on ROI, developer velocity, stability, and cost-efficiency.
- **[review-product-strategy](./review-product-strategy/)** — Review documents through the lens of product strategy.
- **Retrospective** — see [Retrospective Workflow](#retrospective-workflow).

### Utility Skills

Miscellaneous tools for specific tasks.

- **[transcribe-document](./transcribe-document/)** — Write a full-text Markdown file next to each PDF or image (PNG, JPEG, HEIC/HEIF, TIFF, GIF, BMP, WebP), with the same name (`a.pdf` → `a.md`, `IMG_1.HEIC` → `IMG_1.md`). Images are OCR'd (macOS Vision reads HEIC natively and applies EXIF rotation; tesseract fallback). For each PDF page it picks the better of the layout and plain text modes, falls back to OCR (macOS Vision, or tesseract), opens owner-locked or encrypted PDFs, and skips files whose `.md` is unchanged (SHA-256). It never overwrites a `.md` it didn't write, and flags `a.pdf` + `a.png` writing the same `.md` (`skipped-conflict`). `SKILL.md` only calls the scripts: `pdf_lib.py` and `image_lib.py` hold the reusable functions and `transcribe_to_md.py` orchestrates. Formerly `transcribe-pdf`. Usage for humans and agents: [`references/usage.md`](./transcribe-document/references/usage.md).
  ```bash
  transcribe-document/scripts/transcribe-document.sh <file-or-dir> [-r] [--dry-run] [--json]   # --test runs the unit tests
  ```
- **[claude-permissions-compress](./claude-permissions-compress/)** — Interactively compress an agent harness's permission allowlist (`settings.local.json`). Groups entries by topic with danger ratings.
- **[architecture-diagram](./architecture-diagram/)** — Generate architecture or integration diagrams using Mermaid syntax. Convert existing diagrams (PNG/JPG/SVG) to Mermaid.
- **[architecture-reverse-engineering](./architecture-reverse-engineering/)** — Reverse-engineer a codebase (optional target project folder; its name is the project name) into an evidence-backed component diagram, written to `./vault/raw/components/architecture-{project-name}.md` when `./vault/raw/` exists, otherwise `{repo}/docs/architecture-{project-name}.md`: upstream callers, downstream peers and cloud services with auth, owned middleware, runtime specs, and ⚠ inferred components with a confidence. A read-only scan applies a growing signals dictionary (`config/signals.json`, plus a local overlay for org-specific names) and redacts secrets; the agent classifies (with a repo-shape case when one matches, e.g. infra configs in `references/cases/`) and fills the template; a gate checks sections, Mermaid and cited paths. Reads `architecture-diagram`'s Mermaid patterns. Usage: [`references/usage.md`](./architecture-reverse-engineering/references/usage.md).
  ```bash
  architecture-reverse-engineering/scripts/architecture-reverse-engineering.sh scan <repo> [--json]   # then: check <doc.md> --repo <repo>
  ```
- **[bootstrap-python](./bootstrap-python/)** — Bootstrap an empty, runnable Python project: `pyproject.toml` (uv + hatchling, pytest dev extra, CLI entry point), application package, smoke test, `.gitignore`, `.env.example`, README, a spec-first Spec-Kit layout (`memory/constitution.md`, `specs/README.md`, spec/plan/tasks templates, `specs/001-<name>/spec.md`) and `AGENTS.md` with `CLAUDE.md` importing it. A stdlib script renders the template tree in `references/templates/project/` (`{{PLACEHOLDER}}` slots, never overwrites without `--force`, `--verify` runs `uv sync` + tests). Usage: [`references/usage.md`](./bootstrap-python/references/usage.md).
  ```bash
  python3 bootstrap-python/scripts/bootstrap_python.py <target> [--name my-tool] [--package auto] [--description "…"] [--verify] [--dry-run]
  ```
- **[llm-helper](./llm-helper/)** — Inspect and use an OpenAI-compatible LLM gateway: show the resolved config (base URL, default model, API key fingerprint, never the key), list / search / count models by provider prefix, send a one-shot chat completion to any model (`@file` prompts, `--system`, `--json`), check key spend and remaining budget (LiteLLM `/key/info`, best-effort) and show model metadata. Config resolves from `SKILL_LLM_*` env vars, then `OPENAI_*`, then the nearest `.env`. Stdlib Python + curl; `scripts/doctor.sh` checks prerequisites.
  ```bash
  python3 llm-helper/scripts/llm_helper.py models [--prefix vertex_ai/]   # also: config, search, stats, chat, budget, model-info
  ```
- **[scan-es-template](./scan-es-template/)** — Scan a folder of mustachioed Elasticsearch search templates and write one CSV per template (`product_search.json` → `product_search.csv`, default output `./vault/raw/data/`) listing every queried field with raw match evidence only: clause kinds, fuzziness values, operators, minimum_should_match, wildcard shapes, multi_match types, boosts, should/must/filter/must_not contexts, `_name` tags, `has_parent` membership and consumed mustache parameters. The blur/fuzzy conclusion is an explicit agent step on top, never a CSV column. Mustache-aware parsing; idempotent; non-template JSON skipped, `--exclude` globs; `--dry-run` / `--force` / `--json`. Usage: [`references/usage.md`](./scan-es-template/references/usage.md).
  ```bash
  scan-es-template/scripts/scan-es-template.sh <template-folder> [-o <output-dir>] [--json]   # --test runs the unit tests
  ```
- **[skill-maintainer](./skill-maintainer/)** — Create a skill from past agent conversations: digests the previous N sessions (default 1; OpenCode SQLite + Claude Code JSONL) into verbatim prompts / todo-trail / work evidence / prior clarifications, reads the target skills folder's `AGENTS.md` + skill-factory rules **first** (so permission approvals fire before work), asks questions only on real design gaps and otherwise creates the skill immediately, then makes sure the created skill ships evals (`scripts/test_*.py` + `evals/` cases) that run green before reporting. Ships its own layered contract: unit tests (`--test`) and a deterministic eval runner over synthetic fixtures (`--eval`). Usage: [`references/usage.md`](./skill-maintainer/references/usage.md).
  ```bash
  skill-maintainer/scripts/skill-maintainer.sh conversations digest --count 2 --json   # --test / --eval also available
  ```
- **[transcribe-voice-memo](./transcribe-voice-memo/)** — Transcribe Apple Voice Memos using Whisper. Supports batch processing with language selection. The scripts run without an agent using the thresholds as-is; calibrating them from logged outcomes is an optional agent step.
- **[transcribe-youtube](./transcribe-youtube/)** — Pull the transcript of any YouTube video (the "Show transcript" panel) into one Markdown page per video at `{out}/{channel}/{date} {title}.md` (default `./vault/raw/yt-transcripts` when it exists): every caption chunk as a `timestamp` / `text` pair, front matter from a template (URL, title, channel, published date, duration, caption track). A stdlib script drives `yt-dlp`: picks manual captions before the spoken-language auto track in `--lang` order, downloads json3, drops auto-caption rolling duplicates, writes atomically and idempotently, expands playlists on `--playlist`, and reports a fixed status per video (`written`, `skipped-exists`, `no-captions`, `error` + hint such as `update-ytdlp` / `bot-check`). `SKILL.md` adds judgement only on those exceptions (language choice, cookies, yt-dlp update, browser fallback). Usage: [`references/usage.md`](./transcribe-youtube/references/usage.md).
  ```bash
  transcribe-youtube/scripts/transcribe-youtube.sh <url> [<url> ...] [--out DIR] [--lang en] [--json]   # --list-tracks, --test, --eval
  ```

### Retrospective Workflow

Router + three steps for a team retrospective, from preparation to final report. Files live in `$RETROSPECTIVE_FOLDER` (default `wiki/projects/_retrospective_`).

- **[retrospective](./retrospective/)** — Router: picks team and meeting date, detects the phase from the prep file's `status:`, routes to the step.
- **[retrospective-1-gather](./retrospective-1-gather/)** — Pre-meeting: gathers team-raised problems, signals, open questions and the previous retro's carry-over into `{date}-{team}-retrospective.md`; offers an async pre-retro survey when there's no team input.
- **[retrospective-2-questions](./retrospective-2-questions/)** — Pre-meeting: writes the facilitation guide into the prep file — format, agenda, questions numbered 1…N by theme.
- **[retrospective-3-report](./retrospective-3-report/)** — Post-meeting: notes, board export, transcripts and 1:1/interview notes → final report from the template (`{date}-{team}-retrospective-report.md`), with carry-over for the next retro. Also reviews an existing report. Owns the report template, format mapping and synthetic worked cases.

  ```text
  /retrospective                                   # router
  /retrospective-1-gather team=checkout-squad date=2026-10-02
  /retrospective-2-questions team=checkout-squad date=2026-10-02 duration=60
  /retrospective-3-report team=checkout-squad date=2026-10-02
  /retrospective-3-report mode=review <path or pasted text>
  ```

### People Workflow

Router + three steps for `wiki/people/`: the ladder structure, then the people placed on it.

- **[people-ingest](./people-ingest/)** — Router: classifies each source or person and runs the right step (structure first). Owns `references/people-schema.md`, the shared `wiki/people/` page formats and link conventions used by all steps and by `second-brain-lint`.
- **[people-1-structure](./people-1-structure/)** — Career ladders, competencies, processes and SDLC steps → interlinked role/skill/step pages.
- **[people-2-member-reports](./people-2-member-reports/)** — Direct report's member page: role and level, expected vs observed skill depth, growth actions to next level, process steps. Needs step 1's pages.
- **[people-3-leaders](./people-3-leaders/)** — Leader, peer or stakeholder profile from evidence at hand; template extracted from the vault; canonical profile + `-ref-{topic}` pages across vaults. Links to step 1's pages only when relevant.

### Weekly Digest Workflow

Two-phase workflow for aggregating and consolidating weekly team updates.

- **[weekly-digest](./weekly-digest/)** — Router for the two-phase weekly digest workflow. Runs without asking for clarification by default.
- **[weekly-1-aggregate](./weekly-1-aggregate/)** — Phase 1: Aggregate contributor updates into per-product wiki pages. Ambiguous calls get a default plus alternatives and questions in an `## Ambiguity Handling` section at the bottom of each page; `resolve` applies the answers to project pages and portal.
- **[weekly-2-consolidate](./weekly-2-consolidate/)** — Phase 2: Consolidate per-product pages into a single Slack-ready report. Unclear lines are logged as `Phase 2` entries in the per-product pages' `## Ambiguity Handling`, never in the report.

## Skill Internal Structure & Composition

This section is the **skill factory** convention: how a skill is laid out, and how skills reuse each other instead of copying content. Agents creating or changing a skill (write mode) follow [`_references_/skill-factory.md`](./_references_/skill-factory.md), which builds on this section; [`AGENTS.md`](./AGENTS.md) says when to load it.

For deeper, pattern-level guidance with real exemplars, see the design references in [`_references_/`](./_references_/README.md) (skill factory rules, `scripts/` rules, design concepts). It is not a skill and is never linked.

### Folder layout

Only `SKILL.md` is required. Add the other folders when the skill needs them:

```text
skill-name/
├── SKILL.md                  # Required. Frontmatter + the process the agent follows
├── references/               # Loaded on demand, never all up front
│   ├── templates/            # Generic output structures (report, doc, page)
│   │   └── {artifact}.md
│   ├── cases/                # Specific instances: teams, failure shapes, worked examples
│   │   ├── README.md         # Registry: index table + rules for adding a case
│   │   └── {letter}-{slug}.md
│   ├── usage.md              # How a human or an agent runs the scripts, when --help isn't enough
│   └── {topic}.md            # Methodology, schema, rules, patterns
├── scripts/                  # Deterministic work: atomic utils + optional orchestrator/entry point + tests (test_*.py)
└── config/                   # Data the scripts read (JSON dictionaries, thresholds)
```

| Skill                                                                                    | What it shows                                                                                                                                          |
| ---------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `retrospective-3-report`                                                                 | `templates/` (generic) + `cases/` (synthetic worked examples by format/pattern) with a registry                                                        |
| `review-engineering-director`                                                            | `templates/` + `cases/` (failure shapes) with a registry; delegates to `rewrite-clarity`                                                               |
| `interview-1-preparation`                                                                | `templates/` + `steps/` registry (per-step overrides) + `vault-map.md` (pointers into the one vault that owns the specifics) + empty `cases/` registry |
| `lint-unformat`, `architecture-diagram`                                                  | `scripts/` with a test file next to each script                                                                                                        |
| `transcribe-document`                                                                            | Layered `scripts/`: atomic utils (`pdf_lib.py`, `image_lib.py`) + orchestrator (`transcribe_to_md.py`) + entry point (`transcribe-document.sh`) + `references/usage.md`             |
| `lint-transcript-normalise`                                                              | `config/corrections.json` read by a script                                                                                                             |
| `rewrite-clarity`                                                                        | `config/word-replacements.json` (committed default set) read by a script, with a test that validates the shipped JSON                                  |
| `change-management`, `interview-eval`, `weekly-digest`, `retrospective`, `people-ingest` | Router + numbered sub-skills                                                                                                                           |

### Scripts — deterministic work, operable by agent or human

- **Anything deterministic goes in `scripts/`**, not in `SKILL.md` prose: same input → same output (parse, transform, check, move, count).
- **Atomic utils** are small and reusable: one action each, no orchestration, a `test_*.py` next to each one.
- **An orchestration script** (optional, specific to a use case) is the deterministic sequence of utils: loops, conditions, idempotency checks, `--dry-run`, a summary and exit codes. `SKILL.md` calls it and keeps only the judgement (which inputs, which options, what to do with each status).
- **Secrets** always come from an env var `{SKILL}_{THING}`, optionally pre-filled from `~/.config/{skill}/.env` (keys shown in `references/.env.example`); a human can override explicitly (script parameter, or stating it to the agent). Never guessed. See [`_references_/secret-configuration.md`](./_references_/secret-configuration.md).
- **Agent or human can run every script.** `--help` must explain inputs, options and outputs. Add `references/usage.md` when `--help` isn't enough (output format, statuses, env vars, agent contract).

Detailed rules (layout, naming, `--help`, exit codes, tests): [`_references_/skill-factory-scripts/rules.md`](./_references_/skill-factory-scripts/rules.md). Language conventions: [Python](./_references_/skill-factory-scripts/python.md) (deps in a private venv at `~/.cache/{skill}/venv`, `main(argv)`, tests) and [Bash](./_references_/skill-factory-scripts/bash.md) (entry point that bootstraps the venv and `exec`s Python). Pattern, exemplars and checklist: [`_references_/skill-factory-scripts/script-layering.md`](./_references_/skill-factory-scripts/script-layering.md).

### SKILL.md frontmatter

```yaml
---
name: skill-name                 # must match the folder name
description: >                   # WHAT it does + WHEN to use it (trigger phrases in quotes)
  Produce or review X. Use when the user says "…", "…", or shares a …
allowed-tools: Bash Read Glob Grep Edit Write   # add Skill if it invokes other skills
version: 0.1.0                   # optional, bump on behaviour change
---
```

`name` and `description` are the portable core every agent understands. `allowed-tools` and `version` are optional hints: harnesses that support them apply them, others ignore them, so never put process rules in them.

The `description` is the only part the harness always sees. It decides when the skill triggers, so list the trigger phrases and say how the skill differs from its neighbours (e.g. `research-deep` vs `second-brain-ingest`).

### SKILL.md body — recommended sections

1. **Purpose / posture:** 2–3 lines on what good output looks like.
2. **Files:** which `references/` files exist and **when to load each one**.
3. **Determine the mode:** e.g. Produce vs Review. Ask one question if unclear.
4. **Process:** numbered steps.
5. **Output format:** a table of the templates in `references/templates/` (template → use when) and *"read the matching template before producing"*. Only a tiny output (a status, a one-line answer) gets an inline fenced skeleton. See [Output templates](#output-templates--format-separate-from-compute).
6. **Rules / boundaries:** including hand-offs to other skills.
7. **Chaining:** what runs next (e.g. `/change-management-1-stage`).

Keep `SKILL.md` about **process**. Put long content (templates, methodology, examples) in `references/` so it only loads when needed.

### Output templates — format separate from compute

Every output a skill generates (report, page, brief, file) follows a template in `references/templates/{artifact}.md`. The template owns the **format**; `SKILL.md` and scripts own the **compute** and only select and fill it. A human evolves the output by editing the template, without changing the skill.

- **Agent-filled:** a fenced skeleton + per section the insight to deliver, style & format, questions to answer.
- **Script-filled:** `{{PLACEHOLDER}}` slots, listed in the rendering script's `--help`.
- **Machine contracts** (JSON keys, frontmatter a script reads back) stay in code and are documented in `references/usage.md`.

Pattern, exemplars and checklist: [`_references_/output-template.md`](./_references_/output-template.md).

### Generic vs specific: template + case registry

When a skill applies one structure to many subjects (teams, doc types, failure shapes):

- `references/templates/{artifact}.md` stays **generic**. It has no team names, systems or real numbers. For each section it gives the **insight to deliver**, the **style & format**, and the **questions to answer**.
- `references/cases/{letter}-{slug}.md` holds the **specifics**: one file per team or per failure shape.
- `references/cases/README.md` is the **registry**: an index table (case → shape/team → file) plus the rules for adding a case. New cases only add a file and a row; `SKILL.md` doesn't change.
- `SKILL.md` says: *read the registry, then load only the matching case.*
- If a finding recurs across cases, move it into the template as a generic rule.

### Reuse between skills — compose, don't copy

Pick the first option that works:

| #   | Mechanism                                 | Use when                                                                        | How                                                                                                                       | Example                                                                                                            |
| --- | ----------------------------------------- | ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| 1   | **Invoke a sub-skill**                    | Another skill already does the job (a behaviour, a pass, a step)                | Name it in the process: *"run `/rewrite-clarity` on the result"*. Add `Skill` to `allowed-tools` if it runs automatically | `review-engineering-director` → `rewrite-clarity`; ingest/interview → `change-management-1-stage`                  |
| 2   | **Router + numbered sub-skills**          | A workflow has ordered phases that are each useful alone                        | Router skill `{family}`, steps `{family}-{n}-{verb}`; the router only sequences and passes parameters                     | `weekly-digest` → `weekly-1-aggregate` → `weekly-2-consolidate`                                                    |
| 3   | **Division of labour**                    | Two skills work on the same doc at different levels                             | A table in both skills: who owns what, and in which order they run                                                        | `review-engineering-director` (judgement) vs `rewrite-clarity` (words)                                             |
| 4   | **Point to the owning skill's reference** | You need the same schema or template, not the same behaviour                    | Link it by skill name + path (`second-brain/references/wiki-schema.md`) and say "read from"; both skills must be linked   | wiki schema shared across `second-brain*`                                                                          |
| 5   | **Copy**                                  | Last resort only, e.g. a script that must run without the other skill installed | Add a header comment `# Copied from {skill}/{path} — keep in sync`                                                        | ⚠️ `second-brain/scripts/relink-wiki.py` and `lint-unformat/scripts/relink-wiki.py` have already **drifted** apart |

Rules:

- **One owner per piece of content.** Each rule, template or script lives in exactly one skill. Others invoke it or link to it.
- **Declare the dependency.** Every invoke/link edge is added to [Skill Dependencies](#skill-dependencies) (tree + Mermaid), and the dependent skill says it needs the other one linked.
- **Hand off, don't re-implement.** If a step belongs to another skill, name that skill and stop. Don't copy its rules.
- **Reuse only IF relevant.** Don't add a dependency for a one-line overlap. A small, self-contained skill is better than a forced composition.

### Naming conventions

| Pattern               | Meaning                                                       | Example                              |
| --------------------- | ------------------------------------------------------------- | ------------------------------------ |
| `{family}`            | Router or entry point                                         | `change-management`, `weekly-digest` |
| `{family}-{n}-{verb}` | Ordered step; gaps leave room (`0` optional first, `9` final) | `change-management-9-log`            |
| `review-{lens}`       | Critique or produce through a lens                            | `review-product-strategy`            |
| `lint-{target}`       | Deterministic clean-up, script-backed                         | `lint-unformat`                      |
| `rewrite-{goal}`      | Word-level rewrite                                            | `rewrite-clarity`                    |
| `{domain}-{verb}`     | Standalone utility                                            | `transcribe-voice-memo`              |

### Git

The root `.gitignore` ignores `SKILL.md`, so a new skill's `SKILL.md` has to be force-added: `git add -f {skill}/SKILL.md` (every tracked skill was added this way).

## Script Usage Reference

### link-skills.sh

```bash
./link-skills.sh [SKILL_NAME_PATTERN | SKILL_DIR] [HARNESS | TARGET_SKILLS_DIR]

Arguments:
  SKILL_NAME_PATTERN  - Name of skill(s) to link. Supports wildcards (e.g., "second-brain*")
                        No argument → prints usage, known harnesses and available skills.
  SKILL_DIR           - Or the path of one skill folder, anywhere, used as is
                        (a path contains "/", or starts with "~" or ".")
  HARNESS | TARGET_SKILLS_DIR
                      - (Optional) Where to link:
                        * a directory path → linked there, as usual
                          (a path contains "/", starts with "~" or ".", or already exists)
                        * a known harness name → linked into that harness's skills dir
                          (see Agent-Specific Setup)
                        * anything else → error, nothing created (pass ./name to force a new dir)
                        Defaults to the "claude" harness; override with
                        LINK_SKILLS_DEFAULT_HARNESS=<harness>.

Examples:
  ./link-skills.sh second-brain
  ./link-skills.sh "second-brain*" opencode
  ./link-skills.sh lint-unformat ~/custom/skills
  ./link-skills.sh "interview*" ./my-skills
  ./link-skills.sh /path/to/other-repo/my-skill opencode
```

Tests: `./test-link-skills.sh` (runs against a throwaway `HOME`; never touches your real skills dirs).

## Linked Skills Directory Structure

Once symlinked, your agent's skills directory looks like:

```text
<skills-dir>/
├── second-brain/          (symlink to agents-os-frtu/skills/second-brain)
├── second-brain-ingest/   (symlink to agents-os-frtu/skills/second-brain-ingest)
├── lint-unformat/         (symlink to agents-os-frtu/skills/lint-unformat)
└── ... (other symlinked skills)
```

## Common Workflows

### Setting Up a Second Brain

```bash
./link-skills.sh "second-brain*"
# Then invoke /second-brain in your agent to initialize the vault
```

### Processing Interview Candidates

```bash
./link-skills.sh "interview*"
# Then invoke /interview-eval in your agent
```

### Document Cleanup Pipeline

```bash
./link-skills.sh "lint*"
# Use /lint-unformat for formatting, /lint-transcript-normalise for transcripts
```

### Weekly Team Reports

```bash
./link-skills.sh "weekly*"
# Invoke /weekly-digest in your agent for the full pipeline
```


## Skill internal details
### Detailed Dependency Diagram

For a comprehensive visual map of all interconnections, see the diagram below:

```mermaid
graph TD
    subgraph Change["Change Management Workflow"]
        CM["change-management<br/>(Router)"]
        CM0["change-management-0-resume"]
        CM1["change-management-1-stage"]
        CM2["change-management-2-refactor"]
        CM3["change-management-3-recon"]
        CM9["change-management-9-log"]
        
        CM --> CM0
        CM --> CM1
        CM7["change-management-7-diff"]
        CM8["change-management-8-apply"]
        CM5["change-management-5-backfill<br/>-list-of-files-n-references"]
        CM6["change-management-6-backfill-all-log-md"]

        CM1 --> CM9
        CM2 --> CM9
        CM3 --> CM9
        CM3 -.->|ambiguous pairs| CM2
        CM3 -.->|optional| CM1
        CM --> CM7
        CM7 -.->|patch file| CM8
        CM8 -.->|optional| CM1
        CM5 -.->|reuses rules| CM1
        CM5 -.->|reuses format| CM9
        CM6 -->|one call per section| CM5
    end
    
    subgraph SecondBrain["Knowledge Management"]
        SB["second-brain<br/>(Setup · Workspace · READMEs)"]
        SBINGEST["second-brain-ingest"]
        SBLINT["second-brain-lint"]
        SBQUERY["second-brain-query"]
        
        SB --> SBINGEST
        SBINGEST --> SBLINT
        SBINGEST --> SBQUERY
        SBADV["second-brain-ingest-advanced"]
        SBADV -->|page rules| SBINGEST
        SBADV -->|then| SBLINT
        SBLINT --> SBQUERY
        SBRESEARCH["research<br/>(question investigation)"]
        SBRESEARCH -->|wiki answers| SBQUERY
        SBRESEARCH -.->|external rounds| SBINGEST
        SBRESEARCH -.->|stage on request| CM1
        SBREF["second-brain-refactor"]
        SBREORG["second-brain-reorg"]
        RESEARCH["research-deep"]
        RESEARCH -.->|structure discipline| SBREF
        RESEARCH -->|then| SBLINT
        SBREORG -.->|routing table| SBINGEST
        SBREORG -.->|stage| CM1
        PM["project-management<br/>(Obsidian PM scaffold)"]
        PM -.->|grounded in| SBINGEST
        PM -.->|stage on request| CM1
    end
    
    subgraph Lint["Document Cleanup"]
        LUNFORMAT["lint-unformat"]
        LTRANS["lint-transcript-normalise"]
        CLARITY["rewrite-clarity"]
        INBOX["inbox-triage"]
        MINUTES["meeting-minutes"]
    end
    
    subgraph Interview["Interview Workflow"]
        IE["interview-eval<br/>(Router)"]
        IE1["interview-1-preparation"]
        IE2["interview-2-capture-interview-q-a"]
        IE3["interview-3-post-review"]
        
        IE --> IE1
        IE --> IE2
        IE2 --> IE3
        IE1 -.->|references| IE3
    end
    
    subgraph Weekly["Weekly Digest Workflow"]
        WD["weekly-digest<br/>(Router)"]
        W1["weekly-1-aggregate"]
        W2["weekly-2-consolidate"]
        
        WD --> W1
        W1 --> W2
        W2 -.->|ambiguity-handling template| W1
    end
    
    subgraph People["People Workflow"]
        PEOPLE["people-ingest<br/>(Router)"]
        P1["people-1-structure"]
        P2["people-2-member-reports"]
        P3["people-3-leaders"]

        PEOPLE --> P1
        PEOPLE --> P2
        PEOPLE --> P3
        P1 --> P2
        P3 -.->|role/skill links when relevant| P1
        P2 -.->|evidence fill rule| P3
    end

    subgraph Review["Review & Analysis"]
        REV_ENG["review-engineering-director"]
        REV_PROD["review-product-strategy"]
        SAT["sat-author"]
    end

    subgraph Retro["Retrospective Workflow"]
        RT["retrospective<br/>(Router)"]
        RT1["retrospective-1-gather"]
        RT2["retrospective-2-questions"]
        RT3["retrospective-3-report"]

        RT --> RT1
        RT --> RT2
        RT --> RT3
        RT1 --> RT2
        RT2 -.->|meeting| RT3
        RT3 -.->|carry-over| RT1
        RT1 -.->|reads retro-formats| RT3
        RT2 -.->|reads retro-formats| RT3
    end
    
    subgraph Util["Utility Skills"]
        PDFX["transcribe-document"]
        DIAGRAM["architecture-diagram"]
        ARE["architecture-reverse-engineering"]
        ARE -.->|mermaid patterns| DIAGRAM
        PERM["claude-permissions-compress"]
        BOOTPY["bootstrap-python"]
        LLMH["llm-helper"]
        ESSCAN["scan-es-template"]
        SKC["skill-maintainer"]
        VOICE["transcribe-voice-memo"]
        YTT["transcribe-youtube"]
    end
    
    %% Cross-workflow dependencies
    LTRANS -->|must run before| SBINGEST
    LUNFORMAT -.->|optional cleanup| SBINGEST
    LUNFORMAT -.->|optional cleanup| IE2
    MINUTES -.->|optional cleanup| LTRANS
    IE2 -->|Q&A note via case B| MINUTES
    MINUTES -.->|boundary: retros| RT3
    MINUTES -.->|stage on request| CM1
    CLARITY -.->|polish any text| REV_ENG
    CLARITY -.->|polish any text| REV_PROD
    CLARITY -.->|polish any text| RT3
    RT3 -.->|exec framing| REV_ENG
    LTRANS -.->|optional cleanup| RT3
    CM1 -->|post-process| RT
    P1 -->|feeds role data| IE1
    CM1 -->|post-process| SBINGEST
    CM1 -->|post-process| IE
    VOICE -->|transcript source| LTRANS
    YTT -.->|optional ingest| SBINGEST
    YTT -.->|stage on request| CM1
    PDFX -.->|optional ingest| SBINGEST
    PDFX -.->|optional cleanup| LUNFORMAT
    INBOX -.->|proposes copies then| LTRANS
    INBOX -.->|proposes copies then| SBINGEST
    LTRANS -.->|transcript sources| SBADV
    SBADV -.->|phase-3 lens| REV_ENG
    SBADV -.->|phase-3 lens| CLARITY
    SBADV -.->|stage on request| CM1
    ARE -.->|stage on request| CM1
    BOOTPY -.->|stage in git repo| CM1
    ESSCAN -.->|optional ingest| SBINGEST
    ESSCAN -.->|stage on request| CM1
    SKC -.->|stage on request| CM1
    
    style CM fill:#e1f5ff
    style CM0 fill:#e1f5ff
    style CM1 fill:#e1f5ff
    style CM2 fill:#e1f5ff
    style CM9 fill:#e1f5ff
    style CM5 fill:#e1f5ff
    style CM6 fill:#e1f5ff
    
    style SB fill:#f0f4c3
    style SBINGEST fill:#f0f4c3
    style SBLINT fill:#f0f4c3
    style SBQUERY fill:#f0f4c3
    
    style IE fill:#fce4ec
    style IE1 fill:#fce4ec
    style IE2 fill:#fce4ec
    style IE3 fill:#fce4ec
    
    style WD fill:#f3e5f5
    style W1 fill:#f3e5f5
    style W2 fill:#f3e5f5
```

## Environment Variables

Some skills read shared environment variables to avoid repeating configuration on every invocation. Set these in your shell profile (`~/.zshrc`, `~/.bashrc`) or in a `.env` file sourced before starting your agent.

| Variable                      | Used by                                                                                          | Purpose                                                                                                                                                            | Default                                          |
| ----------------------------- | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------ |
| `ARCHITECTURE_REVERSE_ENGINEERING_PYTHON` | `architecture-reverse-engineering` | Interpreter the entry script runs. | `python3` |
| `ARCHITECTURE_REVERSE_ENGINEERING_SIGNALS_LOCAL` | `architecture-reverse-engineering` | Local signals overlay (org-specific patterns, never committed), merged on top of `config/signals.json`. | `~/.config/architecture-reverse-engineering/signals.local.json` (if it exists) |
| `CHANGE_MANAGEMENT_REPO_PATH` | `change-management-7-diff`, `change-management-8-apply`                                          | Persistent directory where patch files are written and read. Lets you share patches across projects or keep them outside the repo.                                 | `.` (current working directory)                  |
| `OPENAI_BASE_URL` / `OPENAI_API_KEY` | `llm-helper` | Fallback gateway base URL and API key when the `SKILL_LLM_*` equivalents are unset. | none |
| `RETROSPECTIVE_FOLDER`        | `retrospective`, `retrospective-1-gather`, `retrospective-2-questions`, `retrospective-3-report` | Vault folder holding retro prep files and reports. Precedence: `folder=` parameter → this var → default.                                                           | `wiki/projects/_retrospective_`                  |
| `SKILL_LLM_BASE_URL` / `SKILL_LLM_API_KEY` / `SKILL_LLM_MODEL` | `llm-helper` | Gateway base URL, API key and default model. Precedence: shell env → `OPENAI_*` → nearest `.env` (then `./.env.local`, `~/.env`, `~/.env.local`). | none |
| `TRANSCRIBE_DOCUMENT_CACHE` | `transcribe-document` | Cache holding the compiled macOS OCR helper. | `~/.cache/transcribe-document` |
| `TRANSCRIBE_DOCUMENT_ENV_FILE` | `transcribe-document` | Optional `.env` the entry script loads first (keys: `transcribe-document/references/.env.example`). | `~/.config/transcribe-document/.env` |
| `TRANSCRIBE_DOCUMENT_PASSWORD` | `transcribe-document` | Password tried on encrypted PDFs (`--password` or a value the user gives explicitly overrides it for one run). | none |
| `TRANSCRIBE_DOCUMENT_PYTHON` | `transcribe-document` | Base interpreter used to create the venv. | `python3` |
| `TRANSCRIBE_DOCUMENT_VENV` | `transcribe-document` | Private venv the entry script creates and maintains. | `~/.cache/transcribe-document/venv` |
| `VOICE_MEMO_RISK_CONFIG`      | `transcribe-voice-memo`                                                                          | Thresholds JSON for GPU/CPU selection, used as-is (e.g. a pinned copy shared across machines). Only `mode_selection calibrate` changes thresholds.                 | `transcribe-voice-memo/config/risk_thresholds.json` |
| `VOICE_MEMO_RECORDINGS_DIR`   | `transcribe-voice-memo`                                                                          | Recordings folder `batch_transcribe.sh` lists from (testing / non-standard layouts). Only the batch reads it.                                                       | Apple Voice Memos folder                            |
| `TRANSCRIBE_YOUTUBE_YTDLP` | `transcribe-youtube` | yt-dlp command, split like a shell line, so extra flags fit (e.g. `--cookies-from-browser <browser>` after the user agrees). | `yt-dlp` |
| `TRANSCRIBE_YOUTUBE_OUT` | `transcribe-youtube` | Default output folder for transcript pages. | `./vault/raw/yt-transcripts` if it exists, else `.` |
| `TRANSCRIBE_YOUTUBE_PYTHON` | `transcribe-youtube` | Interpreter the entry script runs (stdlib only). | `python3` |
| `BATCH_TASKS_JSON`            | `transcribe-voice-memo`                                                                          | Keep the batch task-list JSON (batch_plan.py output) at this path instead of a temp file.                                                                           | temp file                                           |
| `WORKSPACES_ROOT`             | `inbox-triage`                                                                                   | Root folder containing one folder per vault; the origin vault (`global-inbox`) and target vaults live here. Precedence: positional parameter → this var → default. | `/Users/fred.tu/Documents/___Note___/Workspaces` |

### Patch file directory (`CHANGE_MANAGEMENT_REPO_PATH`)

Both diff/apply skills use the same three-tier precedence:

1. **Ephemeral parameter** (`output_path` / `patch_dir`) — per-invocation override.
2. **`CHANGE_MANAGEMENT_REPO_PATH`** — durable env var; set once, applies to every invocation.
3. **Current folder** (`.`) — fallback when neither above is configured.

```bash
# Add to ~/.zshrc or ~/.bashrc
export CHANGE_MANAGEMENT_REPO_PATH=~/patches

# Then patch round-trips just work:
# /change-management-7-diff            → writes ~/patches/20260909-143052.patch
# /change-management-8-apply 20260909-143052.patch  → reads ~/patches/20260909-143052.patch
```

A copy of this table is in [`skills/.env.example`](./.env.example).

## Troubleshooting

### Symlink Issues

**"File exists" error when linking:**

```bash
# Check if skill is already linked
ls -la <skills-dir>/skill-name

# Remove old symlink if needed
rm <skills-dir>/skill-name
./link-skills.sh skill-name
```

**Symlink points to wrong location:**

```bash
# Verify symlink target
readlink <skills-dir>/skill-name

# Recreate if necessary
rm <skills-dir>/skill-name
./link-skills.sh skill-name /correct/path
```

### Skill Not Found by Your Agent

1. Verify symlink is in correct location: `ls <skills-dir>/`
2. Ensure `SKILL.md` exists in the skill folder
3. Restart the agent session to reload its skill list (or point the agent at `{skill}/SKILL.md` directly)
4. Check that the skill name in `SKILL.md` matches the folder name

## Contributing

To add a new skill, follow the skill factory checklist in [`_references_/skill-factory.md`](./_references_/skill-factory.md). In short:

1. Check the [Skills Library](#skills-library): extend or compose an existing skill before creating a new one.
2. Create `{name}/SKILL.md` following [Skill Internal Structure & Composition](#skill-internal-structure--composition).
3. Add it to the Skills Library, [Skill Dependencies](#skill-dependencies) (tree + Mermaid) and, if relevant, [Recommendation](#recommendation).
4. `git add -f {name}/SKILL.md` (the root `.gitignore` ignores `SKILL.md`).
5. Test with `./link-skills.sh {name}` and trigger it once in your agent.

## Resources

- Your agent's documentation on skills / custom instructions
- [Skill factory guide](./_references_/skill-factory.md) — how agents create and compose skills ([`AGENTS.md`](./AGENTS.md) says when to load it)
- [Obsidian](https://obsidian.md/) — Knowledge base platform
- [Mermaid Diagrams](https://mermaid.js.org/) — Diagram syntax

## License

These skills are provided as-is for use with any LLM coding agent.

## Agent-Specific Setup

The rest of this README is agent-agnostic. This section is the **only** place for harness-specific details: where each harness looks for skills, how it invokes them, and what it does with the optional frontmatter. `link-skills.sh` resolves the harness names below to these directories (keep the `harness_dir` function in the script in sync with this table).

| Harness                        | `link-skills.sh` name | User `<skills-dir>`                                       | Project-level dir                      | Invoke                                              | Notes                                                                                                                                 |
| ------------------------------ | --------------------- | --------------------------------------------------------- | -------------------------------------- | --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- |
| Claude Code                    | `claude` (default)    | `~/.claude/skills`                                        | `.claude/skills/`                      | `/skill-name`, or auto-triggered from `description` | Honours `allowed-tools`; `Skill` tool lets one skill invoke another. Restart the session to reload.                                   |
| OpenCode                       | `opencode`            | `~/.config/opencode/skills` (`$XDG_CONFIG_HOME` honoured) | `.opencode/skills/`                    | Loaded by the agent from `description`              | Also reads `~/.claude/skills` and `~/.agents/skills`; `name` must match the folder.                                                   |
| Codex CLI                      | `codex`               | `~/.codex/skills` (`$CODEX_HOME` honoured)                | `.agents/skills/`                      | Loaded from `description`                           | User path from community docs, not confirmed in the official docs; check your version. `~/.agents/skills` is the safer shared choice. |
| Gemini CLI                     | `gemini`              | `~/.gemini/skills`                                        | `.gemini/skills/` or `.agents/skills/` | Loaded from `description`                           | Also has `gemini skills install`.                                                                                                     |
| Cursor                         | `cursor`              | `~/.cursor/skills`                                        | `.cursor/skills/`                      | `/skill-name` in Agent chat, or auto                | Also reads `~/.claude/skills` and `~/.codex/skills`.                                                                                  |
| Agent Skills standard (shared) | `agents`              | `~/.agents/skills`                                        | `.agents/skills/`                      | Depends on the harness                              | One folder read by several harnesses (OpenCode, Codex, Gemini, Cursor). Link once here to cover them.                                 |
| Any other agent                | — (pass a path)       | Your agent's skills dir                                   | —                                      | "Follow `{skill}/SKILL.md`"                         | No skill loading? Point the agent at the `SKILL.md` path.                                                                             |

Paths change between harness versions. If a harness doesn't pick a skill up, check its docs, then pass the right directory as a path.

**Adding a harness:** add a `case` line to `harness_dir` and the name to `KNOWN_HARNESSES` in `link-skills.sh`, a check in `test-link-skills.sh`, and a row to the table above.
