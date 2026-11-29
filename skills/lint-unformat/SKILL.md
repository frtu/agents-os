---
name: lint-unformat
description: Clean up Slack formatting with emoji images, Zoom speaker images, whitespace issues, code block formatting, long path-style wikilinks, unescaped table wikilinks, misaligned markdown tables, overlong lines, and missing wikilinks. Use when the user says "clean slack", "normalize slack emoji", "unformat slack", "clean zoom transcript", "normalize code blocks", "clean whitespace", "remove blank lines", "fix links", "shorten links", "long links", "fix table wikilinks", "escape wikilinks", "align tables", "format tables", "line up pipes", "wrap lines", "line wrap", "max line length", "relink wiki", "add wikilinks", "auto-link mentions", "unformat", "lint", or has markdown files with Slack emoji image syntax, Zoom speaker images, code blocks with extra blank lines, long path wikilinks like [[a/b/slug|Name]], wikilinks with unescaped pipes in tables, ragged/misaligned table columns, lines wider than the wrap width, or unlinked mentions of pages that exist.
version: 0.9.0
---

# Lint Unformat

Clean up Slack-style emoji, Zoom speaker images, whitespace issues, and code block formatting in markdown files.

## Uber Workflow (any `.md` target)

**When the skill runs on one or more `.md` files (or a directory of them) and the user did not ask
for one specific normalizer, run this workflow.** It chains the link and table fixers in the only
order that is safe:

| Step | Script                   | Why this position                                          |
| ---- | ------------------------ | ---------------------------------------------------------- |
| 1    | `shorten_wikilinks.py`   | Long path links → short slug, so later steps see final links |
| 2    | `fix-table-wikilinks.py` | Escape pipes of (now shortened) links inside table rows    |
| 3    | `align-tables.py`        | Pad columns last, once cell contents are final             |

Each script takes a single path (file or directory), so loop over the targets:

```bash
S={skill_base}/scripts
WIKI=<wiki root containing the files, e.g. vault/wiki>
for f in "${FILES[@]}"; do
  # --vault: always pass the wiki root (a single file cannot see its sibling slugs) plus any
  # dependent vault sharing the link namespace (e.g. ../search-foundation/vault/wiki).
  python3 $S/shorten_wikilinks.py   "$f" --vault "$WIKI" [--vault <other-wiki>]...
  python3 $S/fix-table-wikilinks.py "$f"
  python3 $S/align-tables.py        "$f"
done
```

When the target is a whole directory, pass the directory once to each script instead of looping.

**Never reformatted** (all three scripts skip them, in directory mode *and* when a file is named
explicitly):

- `raw/` — immutable, human-owned sources
- `docs/` — the vault's ingestion rules (`wiki-schema*.md`, `wiki-architecture*.md`); their
  tables and example links are part of the rule text

When building a file list yourself (e.g. modified files from `git status`), drop paths under
`raw/` and `docs/` up front so they are not reported as targets.

### Parallel execution (many files → sub-agents)

The three steps are **sequential per file** but **independent across files**: no script reads
another target's content (`shorten_wikilinks` and `relink-wiki` only scan *filenames* to count
slugs), so a file can be processed end-to-end without waiting on any other file.

- **≤ 10 files** (or a single directory pass): run inline, no sub-agents.
- **> 10 files**: split the file list into **disjoint batches** (~10–20 files each, at most ~5
  sub-agents) and spawn one sub-agent per batch, all in the same turn so they run concurrently.

Rules:

1. **One owner per file.** A file appears in exactly one batch — never let two agents write the
   same file. Expand directories to an explicit file list before batching.
2. **The chain stays ordered inside a batch.** Each sub-agent runs shorten → escape → align on
   *each* of its files, in that order. Never split the *steps* across agents (e.g. one agent
   shortening while another aligns the same file).
3. **Same arguments everywhere.** Give every sub-agent the same `$S`, `$WIKI` and `--vault` list.
4. **Sub-agents only fix and report.** No staging, no commits, no user prompts. Each returns:
   files changed, counts per step, and every ambiguous link (`file`, `link`).
5. **The orchestrator (main agent) aggregates** the reports into one summary, then does the
   Stop / Propose steps below **once** — never per sub-agent.

Sub-agent prompt template:

```text
Run the lint-unformat md chain on exactly these files (you own them; touch no others):
<file list>
For EACH file, in order:
  python3 <S>/shorten_wikilinks.py "<f>" --vault "<WIKI>" [--vault <other>]... --verbose
  python3 <S>/fix-table-wikilinks.py "<f>"
  python3 <S>/align-tables.py "<f>"
Do not stage, commit or ask questions. Report: files changed, links shortened, pipes escaped,
tables aligned, and every ambiguous link as file + link.
```

The **Wiki Enhancement** follow-up distributes the same way: same batches, each sub-agent runs
`relink-wiki.py "$WIKI" --file "<f>"` → `fix-table-wikilinks.py` → `align-tables.py` per file.
(If the user picks the whole-wiki relink instead, run it once, inline.)

Then:

1. **Report** one summary per step (files changed, links shortened / escaped, tables aligned).
   List any **ambiguous** links from step 1 (re-run with `--verbose` to show them) — the user
   decides which page they should point to.
2. **Stop.** Do not stage, commit, or run anything else.
3. **Propose** the optional follow-up, and wait for an explicit yes:
   > Done. Do you also want to **relink wiki** (auto-link unlinked mentions of existing pages)?
4. **On confirmation only**, run the **Wiki Enhancement** sequence below. On "no" or silence, end.

### Wiki Enhancement (after the user confirms "relink wiki")

`relink-wiki.py` adds new links, some of which may land inside tables, so the table steps run again:

```bash
# 1. Add wikilinks. Path = wiki root; --file limits to one page (repeat per target file).
python3 $S/relink-wiki.py "$WIKI" --file "$f"     # or: python3 $S/relink-wiki.py "$WIKI" (whole wiki)
# 2. Escape pipes of the new links inside tables, then re-align
python3 $S/fix-table-wikilinks.py "$f"
python3 $S/align-tables.py        "$f"
```

Report the links added per file, then stop.

## Default Normalizers (Run All)

**When the user explicitly asks to clean Slack/Zoom formatting, whitespace or code blocks, run ALL
normalizers** of `normalize_markdown.py` (unless a subset is named).

```bash
# DEFAULT: Run all normalizers (images + whitespace + code-blocks)
python3 {skill_base}/scripts/normalize_markdown.py /path/to/file.md
```

This single command applies:
- **images**: Slack emoji URLs → `:emoji:`, Zoom speaker images → plain text
- **whitespace**: Collapse blank lines, trim trailing spaces, ensure final newline
- **code-blocks**: Remove blank lines inside fenced code blocks

**IMPORTANT:** Do NOT use the old `normalize_image_links.py` script — it only handles images. Always use `normalize_markdown.py` which runs all normalizers by default.

## Normalizers

| Name                | Flag                | What it does                                                        |
| ------------------- | ------------------- | ------------------------------------------------------------------- |
| **images**          | `--images`          | Converts Slack emoji and Zoom speaker images to plain text          |
| **whitespace**      | `--whitespace`      | Collapses blank lines, trims trailing spaces, ensures final newline |
| **code-blocks**     | `--code-blocks`     | Removes blank lines inside fenced code blocks                       |
| **shorten-wikilinks** | standalone script | Rewrites long path wikilinks `[[a/b/slug\|X]]` to the short form `[[slug\|X]]` |
| **table-wikilinks** | standalone script   | Escapes unescaped pipes in wikilinks inside table rows              |
| **align-tables**    | standalone script   | Pads table columns so pipes align vertically to the widest cell     |
| **relink-wiki**     | standalone script   | Adds wikilinks for unlinked mentions of pages that exist in the wiki |
| **wrap-lines**      | standalone script   | Wraps overlong lines to a rendered width (default 100); links never split |

## Procedure

1. **Determine target files** from ARGUMENTS:
   - If ARGUMENTS specifies file paths → use those
   - If ARGUMENTS says "local files" or "modified files" → get from `git status --porcelain | grep -E '^\s*M.*\.md$' | sed 's/^...//'`
   - If ARGUMENTS says "all files" → use `find . -name "*.md" -type f`

2. **Parse which workflow to run**:
   - **Default on `.md` targets / "unformat" / "lint" / "all"** → run the **Uber Workflow** above
     (shorten → escape → align, stop, propose relink wiki)
   - "clean slack", "clean zoom", "clean up formatting" → `normalize_markdown.py` with NO flags (images + whitespace + code-blocks)
   - "images", "emoji", "slack emoji", "zoom" → use `--images` only
   - "whitespace", "blank lines", "trailing spaces" → use `--whitespace` only
   - "code blocks", "code block cleanup" → use `--code-blocks` only
   - "fix links", "fix table links", "table wikilinks", "escape wikilinks", "shorten links", "long links"
     → run the **Fix Links** sequence below (`shorten_wikilinks.py` then `fix-table-wikilinks.py`)
   - "align tables", "format tables", "line up pipes" → run standalone `align-tables.py`
   - "relink wiki", "add wikilinks", "auto-link mentions" → run standalone `relink-wiki.py`
   - "wrap lines", "line wrap", "max line length", "truncate line size" → run standalone `wrap-lines.py`

3. **Run the normalizer** (always use `normalize_markdown.py`, never `normalize_image_links.py`):
   ```bash
   # Default: all normalizers
   python3 {skill_base}/scripts/normalize_markdown.py [FILES...]
   
   # With specific flags (only if user explicitly requested a subset)
   python3 {skill_base}/scripts/normalize_markdown.py --images [FILES...]
   ```

4. **Report summary** from script output.

> **Deprecated:** `normalize_image_links.py` and `normalize_whitespaces.py` are legacy scripts. Always use `normalize_markdown.py` which consolidates all normalizers.

## Examples

```bash
# ═══════════════════════════════════════════════════════════════════
# DEFAULT: All normalizers (images + whitespace + code-blocks)
# This is what "clean slack", "clean zoom", "clean up formatting" run
# (on .md targets, "unformat"/"lint" run the Uber Workflow instead)
# ═══════════════════════════════════════════════════════════════════
python3 {skill_base}/scripts/normalize_markdown.py /path/to/file.md
python3 {skill_base}/scripts/normalize_markdown.py file1.md file2.md

# Dry run (preview changes without modifying)
python3 {skill_base}/scripts/normalize_markdown.py --dry-run /path/to/file.md

# ═══════════════════════════════════════════════════════════════════
# Single normalizer (only if user explicitly requests a subset)
# ═══════════════════════════════════════════════════════════════════
python3 {skill_base}/scripts/normalize_markdown.py --images /path/to/file.md
python3 {skill_base}/scripts/normalize_markdown.py --whitespace /path/to/file.md
python3 {skill_base}/scripts/normalize_markdown.py --code-blocks /path/to/file.md

# Multiple specific normalizers
python3 {skill_base}/scripts/normalize_markdown.py --whitespace --code-blocks /path/to/file.md
```

> `{skill_base}` = the skill's base directory (e.g., `/Users/fred.tu/git/ai/agents-os-frtu/skills/lint-unformat`)

## Normalizer Details

### images
Transforms image markdown to plain text:
- `![:tada:](https://emoji.slack-edge.com/...)` → `:tada:`
- `![Speaker 1](https://us01cnst1.zoom.com/...)` → `Speaker 1`
- `![alt](data:image/png;base64,...)` → `alt`

### whitespace
- Removes trailing spaces on blank lines
- Preserves trailing double-space on content (Slack line break syntax)
- Collapses multiple consecutive blank lines to one
- Ensures file ends with newline

### code-blocks
Removes blank lines inside fenced code blocks (between triple backticks).

## Fix Links (sequence: shorten → escape)

The two link scripts are independent; this skill is what chains them. Run them in this order so
any link shortened inside a table also gets its pipe escaped:

```bash
# 1. Long path links → short form. Pass every vault whose slugs share the link namespace
#    (e.g. a dependent vault) with --vault, so a slug that exists twice is left alone.
python3 {skill_base}/scripts/shorten_wikilinks.py <wiki-dir> [--vault <other-wiki-dir>]... [--dry-run]
# 2. Escape pipes of wikilinks inside table rows
python3 {skill_base}/scripts/fix-table-wikilinks.py <wiki-dir> [--dry-run]
```

Report both summaries. If step 1 reports **ambiguous** links, list them to the user (`--verbose`
shows each one): the slug exists in several places, so the long form may be intentional; the user
decides which page it should point to.

## Standalone: shorten-wikilinks

Rewrites links that Obsidian expanded to a full vault path back to the short slug form (skips `raw/` and `docs/`):
`[[Workspaces/x/vault/wiki/concepts/ontology|Ontology]]` → `[[ontology|Ontology]]`. Handles escaped
pipes in tables (`\|`), `#heading` anchors, a trailing `.md` and `![[…]]` embeds. A link is
shortened only when at most one `<slug>.md` exists across the scanned path and every `--vault`;
otherwise it is reported as `ambiguous` and left as is. Links to non-note files (images, PDFs),
fenced/inline code, and `raw/` directories (immutable sources) are never touched. Safe to re-run;
`--dry-run` writes nothing; `--help` documents the options and exit codes.

```bash
python3 {skill_base}/scripts/shorten_wikilinks.py vault/wiki --vault ../search-foundation/vault/wiki
python3 {skill_base}/scripts/shorten_wikilinks.py --dry-run --verbose vault/wiki
```

## Standalone: table-wikilinks

Escapes unescaped pipes in wikilinks that appear inside table rows so Obsidian
renders them correctly: `[[link|name]]` → `[[link\|name]]`. Only touches lines
starting with `|` and skips `raw/` (immutable sources) and `docs/` (vault rules) directories.

This runs as a separate script (not part of `normalize_markdown.py`):

```bash
# Fix a single file or directory
python3 .claude/commands/lint-unformat/scripts/fix-table-wikilinks.py /path/to/file.md
python3 .claude/commands/lint-unformat/scripts/fix-table-wikilinks.py /path/to/dir
# Dry run (preview changes)
python3 .claude/commands/lint-unformat/scripts/fix-table-wikilinks.py --dry-run .
# Verbose (show before/after per line)
python3 .claude/commands/lint-unformat/scripts/fix-table-wikilinks.py --verbose .
```

## Standalone: align-tables

Reformats every GitHub-style markdown table so the pipes line up vertically:
each column is padded to the width of its widest cell. Per-column alignment
declared in the separator row is preserved (`:---` left, `---:` right, `:---:`
centered, `---` default). Cell width is measured visually (CJK/fullwidth
characters count as 2), and escaped pipes (`\|`) inside wikilinks are treated as
literal text so cells are not split. A table must have a separator row as its
second line to be reformatted; `raw/` and `docs/` directories are skipped.

This runs as a separate script (not part of `normalize_markdown.py`):

```bash
# Align tables in a single file or directory
python3 .claude/commands/lint-unformat/scripts/align-tables.py /path/to/file.md
python3 .claude/commands/lint-unformat/scripts/align-tables.py /path/to/dir
# Dry run (preview which tables would change)
python3 .claude/commands/lint-unformat/scripts/align-tables.py --dry-run .
# Verbose (show line range of each reformatted table)
python3 .claude/commands/lint-unformat/scripts/align-tables.py --verbose .
```

> Tip: run `fix-table-wikilinks.py` before `align-tables.py` so escaped pipes
> are correct before column widths are computed.

## Standalone: relink-wiki

Adds wikilinks for plain-text mentions of pages that already exist in the wiki
but aren't linked yet. It builds a vocabulary from the wiki's content folders
(`concepts`, `product`, `resources`, `people`, `projects`, `synthesis`),
generates display-name variations per page slug (Title Case, CamelCase, plus a
small acronym alias table like CDC → Change Data Capture), then links the **first**
unlinked occurrence of each term per file: `[[slug|Display]]`. Existing
wikilinks, code blocks, inline code, frontmatter, and URLs are protected and
never touched. `README.md`/`log.md`/`portal.md`/`index.md` and the `sources/`
folder are skipped.

This runs as a separate script. The path argument is the wiki root, relative or 
absolute (default `wiki`). Run it from a vault directory so `wiki` resolves to that vault's wiki:

```bash
# Relink a vault wiki (run from the vault directory, e.g. search/)
python3 ../.claude/commands/lint-unformat/scripts/relink-wiki.py wiki
# Dry run (preview links that would be added)
python3 ../.claude/commands/lint-unformat/scripts/relink-wiki.py wiki --dry-run --verbose
# Only one page (relative to the wiki root, or absolute)
python3 ../.claude/commands/lint-unformat/scripts/relink-wiki.py wiki --file concepts/patterns/strong-authorisation.md
```

> Tip: run this after ingest, then follow with `fix-table-wikilinks.py` so any
> new links that landed inside tables get their pipes escaped.

## Standalone: wrap-lines

Wraps lines wider than `--width` (default 100) in prose, list items, blockquotes and folded
YAML scalars in frontmatter (`key: >`, e.g. a skill `description`). Only overlong lines change:
the overflow is carried into the next line of the same paragraph and the carry stops at the
next original line that still fits, so diffs stay small.

- **Rendered width:** `[[path/to/page|Name]]` counts as `Name` (the path is not counted),
  `[[page]]` as `page`, `[text](url)` as `text`; CJK/fullwidth characters count as 2.
- **Atomic spans:** wikilinks, markdown links and inline code are never split. A span already
  broken across two lines (`[[name with` + newline + `line break]]`) is rejoined and placed
  wholly on the line before or after, wherever it fits.
- **Never touched:** fenced/indented code, tables, headings, HTML lines, link reference
  definitions, horizontal rules, `$$` math, non-folded frontmatter values. Hard line breaks
  (two trailing spaces, trailing `\`) are kept.
- **Warnings (no change):** a frontmatter line wider than the width that is not a folded
  scalar, and duplicate frontmatter keys.
- Skips `raw/` and `docs/` unless `--include-skipped`. Safe to re-run (idempotent).

```bash
python3 {skill_base}/scripts/wrap-lines.py path/to/file.md            # default width 100
python3 {skill_base}/scripts/wrap-lines.py vault/wiki --width 120 -v  # directory, custom width
python3 {skill_base}/scripts/wrap-lines.py --dry-run -v path/to/file.md
```

> Tables are never wrapped, so order relative to `align-tables.py` does not matter. Run it
> after `relink-wiki.py`, since new links change rendered widths.
