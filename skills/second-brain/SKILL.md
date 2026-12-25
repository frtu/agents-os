---
name: second-brain
description: >
  Set up and maintain Obsidian knowledge bases with the LLM Wiki pattern.
  Three modes: (1) onboard a single vault through an interactive wizard
  ("create a second brain", "initialize a vault", "onboard"); (2) generate a
  new multi-vault workspace, asking for its theme before anything else
  ("new workspace", "create a workspace about X", "generate a workspace");
  (3) refresh the README index of existing workspaces — one README per
  product area and project folder, the workspace README's "Product area" and
  "Projects" sections, and the managed blocks of every docs/wiki-schema*.md
  and docs/wiki-architecture*.md ("refresh the READMEs", "make sure every
  vault has a README", "update the product area / projects index").
  Differs from /second-brain-ingest (turns sources into pages) and
  /second-brain-reorg (moves pages between folders): this skill creates
  vaults and keeps their folder indexes current.
allowed-tools: Bash Read Write Edit Glob Grep
---

# Second Brain — Onboarding, Workspaces & README Index

Set up a new Obsidian knowledge base using the LLM Wiki pattern. The LLM acts as librarian — reading raw sources, compiling them into a structured interlinked wiki, and maintaining it over time.

## Pick the mode

| The user wants… | Mode |
| --- | --- |
| A single vault, wizard-style ("onboard", "create a second brain") | **A. Onboarding Wizard** (below) |
| A new workspace in a folder of workspaces ("new workspace", "workspace about X") | **B. New Workspace** |
| Existing vaults' READMEs and docs brought up to date | **C. Refresh READMEs** |

Modes B and C run the entry point `<skill-directory>/scripts/second-brain.sh`. Don't read the script sources to run it: `second-brain.sh <subcommand> --help` and `references/usage.md` are enough.

# A. Onboarding Wizard

## Wizard Flow

Guide the user through these 5 steps. Ask ONE question at a time. Each step has a sensible default — the user can accept it or provide their own value.

### Step 1: Vault Name

Ask:
> "What would you like to name your knowledge base? This will be the folder name."
> Default: `second-brain`

Accept any user-provided name. This becomes the folder name and the title in the agent config.

### Step 2: Vault Location

Ask:
> "Where should I create it? Give me a path, or I'll use the default."
> Default: `.`

Accept any absolute or relative path. Resolve `~` to the user's home directory. The final vault path is `{location}/{vault-name}/`.

### Step 3: Domain / Topic

Ask:
> "What's this knowledge base about? This helps me set up relevant tags and describe the vault's purpose."
>
> Examples: "AI research", "competitive intelligence on fintech startups", "personal health and fitness"

Accept free text. Use this to:
- Write a one-line domain description for the agent config
- Generate 5-8 suggested domain-specific tags

### Step 4: Agent Config

Auto-detect which agent is running this skill. State it clearly:
> "I'm running in **[Agent Name]**, so I'll generate a **[config file]** for this vault."

Then ask:
> "Do you use any other AI agents you'd like config files for? Options: Claude Code, Codex, Cursor, Gemini CLI — or skip."

Skip the agent that was auto-detected. Generate configs for all selected agents.

**Agent detection logic:**
- If the `CLAUDE.md` convention is being used or the Skill tool is Claude Code's → Claude Code
- If the environment indicates Codex → Codex
- If `.cursor/` exists in the working directory → Cursor
- If `GEMINI.md` convention is being used → Gemini CLI
- If unsure, ask the user which agent they're using

### Step 5: Optional CLI Tools

Ask:
> "These tools extend what the LLM can do with your vault. All optional but recommended:"
>
> 1. **summarize** — summarize links, files, and media from the CLI
> 2. **qmd** — local search engine for your wiki (helpful as it grows)
> 3. **agent-browser** — browser automation for web research
>
> "Install all, pick specific ones (e.g. '1 and 3'), or skip?"

## Post-Wizard: Scaffold the Vault

After collecting all answers, execute these steps in order:

### 1. Create directory structure

Run the onboarding script, passing the full vault path:

```
bash <skill-directory>/scripts/onboarding.sh <vault-path>
```

This creates all directories and the initial `wiki/index.md` and `wiki/log.md` files.

### 2. Generate agent config file(s)

For each selected agent, read the corresponding template from `<skill-directory>/references/agent-configs/`:

| Agent | Template | Output File | Output Location |
|---|---|---|---|
| Claude Code | `claude-code.md` | `CLAUDE.md` | Vault root |
| Codex | `codex.md` | `AGENTS.md` | Vault root |
| Cursor | `cursor.md` | `second-brain.mdc` | `<vault>/.cursor/rules/` |
| Gemini CLI | `gemini.md` | `GEMINI.md` | Vault root |

For each template, replace the placeholders:

- `{{VAULT_NAME}}` → the vault name from Step 1
- `{{DOMAIN_DESCRIPTION}}` → a one-line description derived from Step 3
- `{{DOMAIN_TAGS}}` → generate 5-8 domain-relevant tags as a bullet list based on the domain from Step 3
- `{{WIKI_SCHEMA}}` → ask agent template to read all the content from `<vault-path>/docs/` to understand the wiki structure and rules. Focus on the directory structure, page naming conventions, and categorization guidelines.

Write the generated config to the vault.

### 3.5. Copy wiki-architecture.md to vault docs/

After generating agent configs, copy `<skill-directory>/references/wiki-architecture.md` to `<vault-path>/docs/wiki-architecture.md`. This provides the categorization guide for AI-assisted knowledge management.

Also copy `<skill-directory>/references/wiki-schema.md` to `<vault-path>/docs/wiki-schema.md`. This provides the vault folder structures for AI-assisted knowledge management.

Extrapolate and rewrite it to adapt to the vault domain.

### 4. Update wiki/log.md

Append the setup entry:

```
## [YYYY-MM-DD] setup | Vault initialized
Created vault "{{VAULT_NAME}}" for {{DOMAIN_DESCRIPTION}}.
Agent configs: {{list of generated config files}}.
```

### 5. Install CLI tools (if selected)

For each tool the user selected in Step 5, run the install command:

- summarize: `npm i -g @steipete/summarize`
- qmd: `npm i -g @tobilu/qmd`
- agent-browser: `npm i -g agent-browser && agent-browser install`

After each install, verify with `<tool> --version`. Report success or failure for each.

### 6. Print summary

Show the user:

1. **What was created** — directory tree and config files
2. **Required next step** — install the Obsidian Web Clipper browser extension:
   > Install the Obsidian Web Clipper to easily save web articles into your vault:
   > https://chromewebstore.google.com/detail/obsidian-web-clipper/cnjifjpddelmedmihgijeibhnjfabmlf
3. **How to start** — open the vault folder in Obsidian, clip an article to `raw/`, then run `/second-brain-ingest`

# B. New Workspace

A **workspace** is `{root}/{name}/` holding `README.md`, `bootstrap.sh`, `skills/`, `sessions/` and the vault in `vault/` (`raw/`, `docs/`, `wiki/`, `output/`).

1. **Ask for the theme first.** Before reading or writing any file, ask one question:
   > "What is this workspace about? Give me its theme in a sentence."
   Everything else is derived from the answer.
2. **Derive, then confirm one question at a time** (same style as the wizard):
   - Name: a short kebab-case slug of the theme (default offered, user may change).
   - Root: the folder that holds the workspaces. Default: the current directory.
   - Agent configs and CLI tools: wizard Steps 4 and 5.
3. **Scaffold:**
   ```bash
   <skill-directory>/scripts/second-brain.sh scaffold-workspace --root {root} --name {name} --theme "{theme}" --json
   ```
   `created` → continue. `exists` → the folder is taken: propose another name and ask. `error` → report the message and stop.
4. **Adapt the docs to the theme.** Fill the *Additions* section of `vault/docs/wiki-schema-extension.md` and `vault/docs/wiki-architecture-extension.md` with theme-specific rules (domain tags, expected product areas and project folders, naming). Leave the copied base files unchanged: the extension wins on conflict.
5. **Write `README.md`** at the workspace root from `references/templates/workspace-readme.md`: title, theme quote, Scope bullets, Layout, Dependencies. Leave the two index sections to the refresh.
6. **Agent config(s)** at the workspace root, as in wizard step 2 (templates in `references/agent-configs/`).
7. **Log** the setup in `vault/wiki/log.md` (wizard step 4 format).
8. **Index:** run mode C on this workspace (`--workspace {root}/{name}`).
9. **Register in the parent index:** if `{root}/README.md` lists workspaces, add one entry for the new workspace in the same format as its neighbours (routing row and directory entry). Do not create a parent index if none exists.
10. **Report** the tree, the files to review (README, extensions), and the next step: run `./bootstrap.sh` in the workspace to link skills, then `/second-brain-ingest`.

# C. Refresh READMEs

Keeps three things in step with the folders under `wiki/product/` and `wiki/projects/`:

- a `README.md` in every non-empty area and project folder (template `references/templates/area-readme.md`);
- the `## Product area` and `## Projects` sections of the workspace `README.md` (`references/templates/index-sections.md`), inserted before `## Dependencies`;
- a managed block in **every** `docs/wiki-schema*.md` (the README convention, `references/templates/docs-schema-block.md`) and `docs/wiki-architecture*.md` (the area/project routing list, `references/templates/docs-architecture-block.md`).

Steps:

1. **Scope.** The workspaces the user named (`--workspace DIR`, repeatable), else: the current directory is itself a workspace → `--workspace .`; otherwise it holds workspaces → `--root .`.
2. **Every vault has a topic README.** Dry-run first:
   ```bash
   <skill-directory>/scripts/second-brain.sh refresh-readmes {scope} --dry-run --json
   ```
   For each `missing-readme`, write the workspace `README.md` from `references/templates/workspace-readme.md`, taking the topic from the vault's agent config, `docs/*-extension.md` and `wiki/portal.md`.
3. **Intros.** For each `needs-intro` item, read the folder's page titles and opening lines and write a title plus a one- or two-sentence intro (what the folder covers, key terms in bold) into an intros JSON file in a temporary location (format in `references/usage.md`). Intros are judgement; the rest is the script's.
4. **Run for real:** the same command without `--dry-run`, with `--intros {file}`.
5. **Map the statuses:**

   | Status | Follow-up |
   | --- | --- |
   | `written`, `refreshed`, `sections-updated`, `block-updated` | Changed: list them in the report |
   | `up-to-date`, `skipped-empty` | Nothing to do |
   | `skipped-exists` | Hand-written README, left alone and still indexed. Mention it; never overwrite it |
   | `needs-intro` | An intro was missing: write it and re-run (step 3) |
   | `missing-readme` | Write the workspace README (step 2), re-run |
   | `error` | Report the path and message |

6. **Log** one entry per changed workspace in `vault/wiki/log.md`: `## [YYYY-MM-DD] refresh | READMEs` with the counts.
7. **Report** per workspace: READMEs written/refreshed, hand-written ones kept, docs files updated.

Rules: a README marked `second-brain:readme generated` keeps only its title and intro across refreshes, so edit those, never its tables. Never add the marker to a hand-written README unless the user asks.

## Reference Files

These files are bundled with this skill and available at `<skill-directory>/references/`:

- `wiki-schema.md` — canonical wiki rules (single source of truth for all agent configs)
- `wiki-architecture.md` — category articulation and AI categorization guide (how categories relate and decision flowcharts)
- `tooling.md` — CLI tool details, install commands, and verification steps
- `agent-configs/claude-code.md` — CLAUDE.md template
- `agent-configs/codex.md` — AGENTS.md template
- `agent-configs/cursor.md` — Cursor rules template
- `agent-configs/gemini.md` — GEMINI.md template
- `templates/workspace-readme.md` — workspace README skeleton (modes B, C)
- `templates/area-readme.md`, `templates/index-sections.md` — folder README and workspace index sections (script-filled, mode C)
- `templates/docs-schema-block.md`, `templates/docs-architecture-block.md` — managed blocks of the docs files (script-filled, mode C)
- `templates/docs-extension.md`, `templates/workspace-bootstrap.sh` — workspace scaffold files (mode B)
- `usage.md` — `second-brain.sh` options, statuses, exit codes, intros JSON
- `../config/readme-index.json` — section headings, table rows, "does not belong here" lines

## Next Steps

Run mode C after ingests that open a new product area or project folder. After setup is complete, the user's workflow is:

1. **Clip articles** to `raw/` using the Obsidian Web Clipper
2. **Ingest sources** with `/second-brain-ingest` — processes raw files into wiki pages
3. **Ask questions** with `/second-brain-query` — searches and synthesizes from the wiki
4. **Health-check** with `/second-brain-lint` — run after every 10 ingests or monthly
