#!/bin/bash
# transcribe-youtube.sh — entry point. Checks yt-dlp, then runs the orchestrator.
#
# Usage:
#   transcribe-youtube.sh <url> [<url> ...] [options]   # options: transcribe-youtube.sh --help
#   transcribe-youtube.sh --test                        # run the unit tests
#   transcribe-youtube.sh --eval                        # run the evals (fake yt-dlp, no network)
#
# Env:
#   TRANSCRIBE_YOUTUBE_YTDLP   yt-dlp command (default: yt-dlp on PATH)
#   TRANSCRIBE_YOUTUBE_OUT     default output folder
#   TRANSCRIBE_YOUTUBE_PYTHON  interpreter (default python3; stdlib only)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${TRANSCRIBE_YOUTUBE_PYTHON:-python3}"

case "${1:-}" in
    --test)
        exec "$PY" -m unittest discover -s "$SCRIPT_DIR" -p 'test_*.py' -v ;;
    --eval)
        exec "$PY" "$SCRIPT_DIR/../evals/run_evals.py" ;;
esac

exec "$PY" "$SCRIPT_DIR/pull_transcript.py" "$@"
