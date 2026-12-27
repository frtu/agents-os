#!/bin/bash

# test-link-skills.sh - Tests for link-skills.sh skill (name vs path) and target (harness vs path) resolution.
# Runs against a throwaway HOME, so real skills directories are never touched.
#
# Usage: ./test-link-skills.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LINKER="$SCRIPT_DIR/link-skills.sh"
SKILL="change-management-1-stage"   # any skill folder with a SKILL.md

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export HOME="$TMP/home"
unset XDG_CONFIG_HOME CODEX_HOME LINK_SKILLS_DEFAULT_HARNESS
mkdir -p "$HOME"

pass=0
fail=0

check() { # description, condition...
    local desc="$1"; shift
    if "$@"; then
        echo "✓ $desc"; pass=$((pass + 1))
    else
        echo "✗ $desc"; fail=$((fail + 1))
    fi
}

link() { "$LINKER" "$@" > "$TMP/out.log" 2>&1; }

is_link() { [ -L "$1/$SKILL" ]; }

# Default → claude harness
link "$SKILL"
check "default links into ~/.claude/skills" is_link "$HOME/.claude/skills"

# Each known harness → its pre-configured dir
link "$SKILL" claude;   check "claude   → ~/.claude/skills"          is_link "$HOME/.claude/skills"
link "$SKILL" opencode; check "opencode → ~/.config/opencode/skills" is_link "$HOME/.config/opencode/skills"
link "$SKILL" codex;    check "codex    → ~/.codex/skills"           is_link "$HOME/.codex/skills"
link "$SKILL" gemini;   check "gemini   → ~/.gemini/skills"          is_link "$HOME/.gemini/skills"
link "$SKILL" cursor;   check "cursor   → ~/.cursor/skills"          is_link "$HOME/.cursor/skills"
link "$SKILL" agents;   check "agents   → ~/.agents/skills"          is_link "$HOME/.agents/skills"

# Env overrides for harness dirs
XDG_CONFIG_HOME="$TMP/xdg" link "$SKILL" opencode
check "opencode honours XDG_CONFIG_HOME" is_link "$TMP/xdg/opencode/skills"
CODEX_HOME="$TMP/codexhome" link "$SKILL" codex
check "codex honours CODEX_HOME" is_link "$TMP/codexhome/skills"

# Default harness override
LINK_SKILLS_DEFAULT_HARNESS=agents link "$SKILL"
check "LINK_SKILLS_DEFAULT_HARNESS changes the default" is_link "$HOME/.agents/skills"

# Paths behave as before
link "$SKILL" "$TMP/abs/skills";  check "absolute path is used as-is" is_link "$TMP/abs/skills"
(cd "$TMP" && "$LINKER" "$SKILL" ./rel > /dev/null 2>&1)
check "relative ./path is used as-is" is_link "$TMP/rel"
mkdir -p "$TMP/claude"
(cd "$TMP" && "$LINKER" "$SKILL" claude > /dev/null 2>&1)
check "existing dir named like a harness wins over the harness" is_link "$TMP/claude"

# Unknown bare word → error, nothing created
(cd "$TMP" && "$LINKER" "$SKILL" claud > "$TMP/out.log" 2>&1); rc=$?
check "unknown harness exits non-zero" [ "$rc" -ne 0 ]
check "unknown harness creates no directory" [ ! -e "$TMP/claud" ]
check "unknown harness lists known harnesses" grep -q "Known harnesses" "$TMP/out.log"

# First argument as a path: a skill folder outside this library
OTHER="$(cd "$TMP" && pwd -P)/other repo/my-skill"
mkdir -p "$OTHER" "$TMP/no-skill"
touch "$OTHER/SKILL.md"
points_to() { [ -L "$1" ] && [ "$1" -ef "$2" ] && [ "$(readlink "$1")" = "$2/" ]; }

link "$OTHER" "$TMP/p1"
check "skill given by absolute path (with a space)" points_to "$TMP/p1/my-skill" "$OTHER"
link "$OTHER/" "$TMP/p1"; rc=$?
check "same path with a trailing / is already linked" grep -q "Already linked" "$TMP/out.log"
link "$OTHER" codex
check "skill path works with a harness" points_to "$HOME/.codex/skills/my-skill" "$OTHER"
(cd "$OTHER/.." && "$LINKER" ./my-skill "$TMP/p2" > /dev/null 2>&1)
check "relative skill path gives an absolute link" points_to "$TMP/p2/my-skill" "$OTHER"
(cd "$OTHER" && "$LINKER" . "$TMP/p3" > /dev/null 2>&1)
check "'.' links the current folder under its name" points_to "$TMP/p3/my-skill" "$OTHER"
mkdir -p "$HOME/dev" && cp -R "$OTHER" "$HOME/dev/home-skill"
link "~/dev/home-skill" "$TMP/p4"
check "quoted ~ is expanded" [ "$TMP/p4/home-skill" -ef "$HOME/dev/home-skill" ]
link "$SCRIPT_DIR/$SKILL" "$TMP/p5"; link "$SKILL" "$TMP/p5"
check "library skill by path, then by name: same link" grep -q "Already linked" "$TMP/out.log"
link "$TMP/p1/my-skill" "$TMP/p1"
check "path of the link itself does not loop" points_to "$TMP/p1/my-skill" "$OTHER"
link "$OTHER" "$OTHER/.."; rc=$?
check "skill already in the target is left alone" [ "$rc" -eq 0 -a ! -L "$OTHER" -a ! -e "$OTHER/my-skill" ]
link "$TMP/nowhere" "$TMP/p6"; rc=$?
check "missing skill path fails" [ "$rc" -ne 0 -a ! -e "$TMP/p6" ]
link "$TMP/no-skill" "$TMP/p6"; rc=$?
check "folder without SKILL.md fails" [ "$rc" -ne 0 -a ! -e "$TMP/p6" ]

# Re-running is idempotent
link "$SKILL" opencode; rc=$?
check "re-link reports already linked and exits 0" [ "$rc" -eq 0 ]

echo ""
echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
