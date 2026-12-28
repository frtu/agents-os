#!/bin/bash
# export_patch.sh - Export the current git changes to a timestamped patch file.
#
# Usage:
#   export_patch.sh [OUTPUT_DIR] [--repo DIR] [--ext EXT] [--dry-run]
#
# Arguments:
#   OUTPUT_DIR   Where to write the patch, created if missing.
#                Default: $CHANGE_MANAGEMENT_REPO_PATH, else the current directory.
#   --repo DIR   Repository the diff is taken from (default: current directory).
#   --ext EXT    Extra extension added after .patch, with or without its dot
#                (txt -> {timestamp}.patch.txt). Default: none.
#   --dry-run    Print the mode and path, write nothing.
#
# Exports the staged changes if there are any, else the unstaged ones.
# Output (stdout): Mode, Size, then "Patch exported: {absolute path}" as the last line.
# Exit codes: 0 patch written, 1 no changes to export, 2 bad usage or git/write error.
set -euo pipefail

fail() { echo "Error: $1" >&2; exit 2; }
usage() { sed -n '2,/^set /p' "$0" | sed '$d; s/^# \{0,1\}//'; }

OUTPUT_DIR=""
REPO="."
EXT=""
DRY_RUN=0

while [ $# -gt 0 ]; do
    case "$1" in
        --help | -h) usage; exit 0 ;;
        --dry-run)   DRY_RUN=1; shift ;;
        --repo)      [ -n "${2:-}" ] || fail "--repo needs a directory"; REPO="$2"; shift 2 ;;
        --ext)       [ -n "${2:-}" ] || fail "--ext needs an extension"; EXT="${2#.}"; shift 2
                     [[ "$EXT" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || fail "invalid extension: $EXT" ;;
        -*)          fail "unknown option: $1 (see --help)" ;;
        *)           [ -n "$1" ] || fail "OUTPUT_DIR is empty"
                     [ -z "$OUTPUT_DIR" ] || fail "more than one OUTPUT_DIR: $1"
                     OUTPUT_DIR="$1"; shift ;;
    esac
done
OUTPUT_DIR="${OUTPUT_DIR:-${CHANGE_MANAGEMENT_REPO_PATH:-.}}"

# Warn when an explicit OUTPUT_DIR overrides the configured env var.
if [ -n "${OUTPUT_DIR}" ] && [ -n "${CHANGE_MANAGEMENT_REPO_PATH:-}" ] \
   && [ "$OUTPUT_DIR" != "$CHANGE_MANAGEMENT_REPO_PATH" ]; then
    echo "Warning: OUTPUT_DIR=$OUTPUT_DIR overrides CHANGE_MANAGEMENT_REPO_PATH=$CHANGE_MANAGEMENT_REPO_PATH" >&2
fi

git -C "$REPO" rev-parse --is-inside-work-tree >/dev/null 2>&1 || fail "not a git repository: $REPO"

# True when `git diff` with these options finds changes; stops on a git error.
has_changes() {
    local rc=0
    git -C "$REPO" diff --quiet "$@" || rc=$?
    [ "$rc" -le 1 ] || fail "git diff failed"
    [ "$rc" -eq 1 ]
}

if has_changes --cached; then
    MODE="staged"
elif has_changes; then
    MODE="unstaged"
else
    echo "No changes to export" >&2
    exit 1
fi

# The patch must apply whatever the user's diff settings are (colour, prefixes, tools).
write_diff() {
    local staged=""
    [ "$MODE" = "staged" ] && staged="--cached"
    git -C "$REPO" diff --no-color --no-ext-diff --no-textconv --binary \
        --src-prefix=a/ --dst-prefix=b/ $staged
}

STAMP="$(date +%Y%m%d-%H%M%S)"
SUFFIX=".patch${EXT:+.$EXT}"

if [ "$DRY_RUN" -eq 1 ]; then
    echo "Mode: $MODE"
    echo "Would export: ${OUTPUT_DIR%/}/$STAMP$SUFFIX"
    exit 0
fi

mkdir -p "$OUTPUT_DIR" || fail "cannot create $OUTPUT_DIR"
OUTPUT_DIR="$(cd "$OUTPUT_DIR" && pwd)"
TMP="$(mktemp "$OUTPUT_DIR/.export_patch.XXXXXX")" || fail "cannot write to $OUTPUT_DIR"
trap 'rm -f "$TMP"' EXIT
write_diff > "$TMP" || fail "git diff failed"
[ -s "$TMP" ] || { echo "No changes to export" >&2; exit 1; }
chmod 644 "$TMP"

# Never overwrite: a second export within the same second gets -2, -3...
PATCH="$OUTPUT_DIR/$STAMP$SUFFIX"
n=2
until ln "$TMP" "$PATCH" 2>/dev/null; do
    [ -e "$PATCH" ] || fail "cannot write $PATCH"
    PATCH="$OUTPUT_DIR/$STAMP-$n$SUFFIX"
    n=$((n + 1))
done

echo "Mode: $MODE"
echo "Size: $(wc -c < "$PATCH" | tr -d ' ') bytes"
echo "Patch exported: $PATCH"
