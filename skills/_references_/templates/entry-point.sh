#!/bin/bash
# {skill}.sh — entry point. {One line: what it sets up, what it runs.}
#
# Usage:
#   {skill}.sh <inputs> [...] [options]     # options: see `{skill}.sh --help`
#   {skill}.sh --test                        # run the unit tests
#
# Env:
#   {SKILL}_VENV      venv location   (default ~/.cache/{skill}/venv)
#   {SKILL}_CACHE     cache location  (default ~/.cache/{skill})
#   {SKILL}_PYTHON    base interpreter used to create the venv (default python3)
#   {SKILL}_ENV_FILE  optional .env   (default ~/.config/{skill}/.env)
#
# Template for a skill's scripts/{skill}.sh. Rules: ../skill-factory-scripts/bash.md.
# Copy it, replace my-skill / MY_SKILL / {placeholders} with the skill's name, drop the
# blocks the skill doesn't need (marked "optional"), and delete these three lines.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# --- Optional: secrets / settings from .env (see ../secret-configuration.md) --------------
ENV_FILE="${MY_SKILL_ENV_FILE:-$HOME/.config/my-skill/.env}"

# Load MY_SKILL_* keys from the .env file. A variable already set in the shell wins.
load_env_file() {
    local file="$1" line key val
    [ -f "$file" ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in ''|'#'*) continue ;; esac
        line="${line#export }"
        key="${line%%=*}"
        val="${line#*=}"
        case "$key" in MY_SKILL_*) ;; *) continue ;; esac     # only this skill's keys
        case "$key" in *[!A-Za-z0-9_]*) continue ;; esac      # valid names only
        val="${val%\"}"; val="${val#\"}"; val="${val%\'}"; val="${val#\'}"
        case "$val" in "~/"*) val="$HOME/${val#\~/}" ;; esac    # expand a leading ~/
        if [ -z "${!key+x}" ]; then export "$key=$val"; fi
    done < "$file"
}

load_env_file "$ENV_FILE"
# --- end optional .env --------------------------------------------------------------------

SKILL_DIR="$(dirname "$SCRIPT_DIR")"                       # only if you need references/ or config/
VENV="${MY_SKILL_VENV:-$HOME/.cache/my-skill/venv}"         # my-skill / MY_SKILL = the skill name
PY_BASE="${MY_SKILL_PYTHON:-python3}"
REQ="$SCRIPT_DIR/requirements.txt"
STAMP="$VENV/.requirements.sha"

# --- Optional: private venv, only when scripts/requirements.txt exists --------------------
# Stdlib-only skill: delete this block and use `exec python3 "$SCRIPT_DIR/{use_case}.py" "$@"`.
ensure_venv() {
    local want
    want="$(shasum -a 256 "$REQ" | cut -d' ' -f1)"
    if [ ! -x "$VENV/bin/python" ]; then
        echo "{skill}: creating venv in $VENV" >&2
        mkdir -p "$(dirname "$VENV")"
        "$PY_BASE" -m venv "$VENV"
    fi
    if [ ! -f "$STAMP" ] || [ "$(cat "$STAMP")" != "$want" ]; then
        echo "{skill}: installing requirements" >&2
        "$VENV/bin/python" -m pip install -q --disable-pip-version-check \
            --only-binary=:all: -r "$REQ" >&2
        echo "$want" > "$STAMP"
    fi
}

ensure_venv
# --- end optional venv --------------------------------------------------------------------

if [ "${1:-}" = "--test" ]; then
    cd "$SCRIPT_DIR"
    exec "$VENV/bin/python" -m unittest discover -s "$SCRIPT_DIR" -p 'test_*.py' -v
fi

exec "$VENV/bin/python" "$SCRIPT_DIR/{use_case}.py" "$@"
