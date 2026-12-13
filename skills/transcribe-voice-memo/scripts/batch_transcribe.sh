#!/bin/bash
set -euo pipefail

# Batch transcribe the most recent voice memos that don't yet have a transcript.
#
# Three steps, each stateless and independently runnable:
#   1. list    - `voice_memo list --json`: recordings as JSON metadata
#                (title, path, recording_time, duration, size)
#   2. plan    - `batch_plan.py`: reconcile recordings vs the transcripts
#                folder into a task-list JSON (deterministic, testable)
#   3. execute - `batch_execute.py`: run the task list. With --dry-run it
#                only logs the plan; otherwise it transcribes via transcribe.sh
#
# Transcripts are named "{recording-date} {title}.md" — the date prefix is the
# recording's own time, not the transcription day (falls back to today only
# when the recording time is unknown).
#
# Usage: batch_transcribe.sh <target_folder> [language] [limit] [--skip] [--dry-run]
#
# Arguments:
#   target_folder - The final folder where transcripts are written, i.e.
#                   {workspace}/vault/raw/transcripts/ (no subfolder is appended)
#   language      - (optional) Whisper language (default: English)
#   limit         - (optional) Maximum number of most-recent recordings to
#                   consider (default: 10)
#   --skip        - (optional) Skip recordings that already have a transcript
#                   and continue with the next one. Without this flag, the
#                   plan stops at the first already-transcribed recording.
#   --dry-run     - (optional) Steps 1-2 run for real; step 3 only logs what
#                   it would transcribe and where. Nothing is transcribed
#                   and no file is written.
#
# Environment:
#   VOICE_MEMO_RECORDINGS_DIR - (optional) recordings directory to list from
#                               (default: the Apple Voice Memos folder)
#   BATCH_TASKS_JSON          - (optional) keep the intermediate task list at
#                               this path instead of a temp tasks.json

DEFAULT_LIMIT=10

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="$SCRIPT_DIR:${PYTHONPATH:-}"

SKIP_EXISTING=0
DRY_RUN=0
POSITIONAL=()
for arg in "$@"; do
    case "$arg" in
        --skip) SKIP_EXISTING=1 ;;
        --dry-run) DRY_RUN=1 ;;
        *) POSITIONAL+=("$arg") ;;
    esac
done
if (( ${#POSITIONAL[@]} < 1 )); then
    echo "Usage: $0 <target_folder> [language] [limit] [--skip] [--dry-run]" >&2
    exit 1
fi
if (( ${#POSITIONAL[@]} > 3 )); then
    echo "Error: too many arguments: ${POSITIONAL[*]}" >&2
    exit 1
fi

TARGET_FOLDER="${POSITIONAL[0]}"
LANGUAGE="${POSITIONAL[1]:-English}"
LIMIT="${POSITIONAL[2]:-$DEFAULT_LIMIT}"

if [[ ! "$LIMIT" =~ ^[1-9][0-9]*$ ]]; then
    echo "Error: limit must be a positive integer, got: $LIMIT" >&2
    exit 1
fi

if [[ ! -d "$TARGET_FOLDER" ]]; then
    echo "Error: Target folder not found: $TARGET_FOLDER" >&2
    exit 1
fi

TRANSCRIPTS_DIR="$TARGET_FOLDER"

# Step 1: list recordings as JSON metadata
LIST_ARGS=(list --limit "$LIMIT" --json)
if [[ -n "${VOICE_MEMO_RECORDINGS_DIR:-}" ]]; then
    LIST_ARGS+=(--dir "$VOICE_MEMO_RECORDINGS_DIR")
fi
if ! RECORDINGS_JSON=$(python3 -m voice_memo "${LIST_ARGS[@]}"); then
    echo "No recordings found."
    exit 0
fi

# Step 2: reconcile into a task list
PLAN_ARGS=(--transcripts-dir "$TRANSCRIPTS_DIR" --language "$LANGUAGE")
[[ "$SKIP_EXISTING" -eq 1 ]] && PLAN_ARGS+=(--skip-existing)

if [[ -n "${BATCH_TASKS_JSON:-}" ]]; then
    TASKS_FILE="$BATCH_TASKS_JSON"
else
    # BSD mktemp only randomizes trailing Xs, so randomize a private directory
    # and keep the .json extension on the file inside it.
    TASKS_DIR=$(mktemp -d "${TMPDIR:-/tmp}/batch-transcribe.XXXXXX")
    TASKS_FILE="$TASKS_DIR/tasks.json"
    trap 'rm -rf "$TASKS_DIR"' EXIT
fi

if ! printf '%s\n' "$RECORDINGS_JSON" \
    | python3 "$SCRIPT_DIR/batch_plan.py" "${PLAN_ARGS[@]}" --json-out "$TASKS_FILE" >/dev/null; then
    echo "Error: planning failed" >&2
    exit 2
fi

# Step 3: execute the plan (log only with --dry-run)
EXEC_ARGS=(--tasks "$TASKS_FILE")
[[ "$DRY_RUN" -eq 1 ]] && EXEC_ARGS+=(--dry-run)

# batch_execute exits 1 when any task failed; propagate that
python3 "$SCRIPT_DIR/batch_execute.py" "${EXEC_ARGS[@]}"
