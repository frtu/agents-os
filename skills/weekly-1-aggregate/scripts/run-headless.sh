#!/usr/bin/env bash
# Run weekly-1-aggregate headless (no prompts) with Claude Code, for a Temporal bash worker.
#
#   run-headless.sh [YYYY-MM-DD]      # no date: the skill auto-selects the latest unaggregated week
#
# Env overrides:
#   WEEKLY_VAULT   vault root holding raw/ and wiki/ (default: the "projects" Obsidian vault)
#   CLAUDE_BIN     claude CLI path (default: first `claude` on PATH, else ~/.local/bin/claude)
set -euo pipefail

SKILLS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SKILL_MD="$SKILLS_DIR/weekly-1-aggregate/SKILL.md"
VAULT="${WEEKLY_VAULT:-$HOME/Documents/__Perso__/__Obsidian__/Project/Vault/projects}"
CLAUDE_BIN="${CLAUDE_BIN:-$(command -v claude || echo "$HOME/.local/bin/claude")}"
DATE="${1:-}"

[[ -f "$SKILL_MD" ]] || { echo "skill not found: $SKILL_MD" >&2; exit 2; }
[[ -d "$VAULT/raw" && -d "$VAULT/wiki" ]] || { echo "vault not found (needs raw/ and wiki/): $VAULT" >&2; exit 2; }
[[ -x "$CLAUDE_BIN" ]] || { echo "claude CLI not found: $CLAUDE_BIN" >&2; exit 2; }
if [[ -n "$DATE" && ! "$DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
  echo "date must be YYYY-MM-DD, got: $DATE" >&2; exit 2
fi

WEEK="${DATE:-the most recent unaggregated week (auto-select, per Step 1.1)}"
PROMPT="Read $SKILL_MD and follow it exactly to run Phase 1 (aggregate) of the weekly digest for $WEEK.
Run in default (non-interactive) mode: never ask questions; log ambiguities in the ## Ambiguity Handling section.
The lint-unformat skill is at $SKILLS_DIR/lint-unformat (use its scripts for emoji normalization).
Skill-relative paths (<skills-dir>, references/...) resolve under $SKILLS_DIR.
Do not run git add or git commit. Finish with the skill's 'Report to user & handoff' summary."

cd "$VAULT"
exec "$CLAUDE_BIN" -p "$PROMPT" \
  --add-dir "$SKILLS_DIR" \
  --permission-mode acceptEdits \
  --allowedTools "Read" "Write" "Edit" "Glob" "Grep" "Bash(python3:*)" "Bash(ls:*)" "Bash(date:*)" \
  --output-format text
