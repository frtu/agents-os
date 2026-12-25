#!/bin/bash
# second-brain.sh — entry point for the second-brain skill's scripted modes.
# Usage: second-brain.sh refresh-readmes [--workspace DIR ...] [--root DIR] [--intros FILE] [--dry-run] [--json]
#        second-brain.sh scaffold-workspace --root DIR --name NAME --theme TEXT [--dry-run] [--json]
#        second-brain.sh --test | --help
# Thin wrapper: stdlib-only Python, so no venv bootstrap is needed.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  sed -n '2,5p' "$0" | sed 's/^# \{0,1\}//'
  echo
  echo "Subcommand help: second-brain.sh <subcommand> --help"
}

case "${1:-}" in
  refresh-readmes)    shift; exec python3 "$SCRIPT_DIR/refresh_readmes.py" "$@" ;;
  scaffold-workspace) shift; exec python3 "$SCRIPT_DIR/scaffold_workspace.py" "$@" ;;
  --test)             exec python3 -m unittest discover -s "$SCRIPT_DIR" -p 'test_*.py' -v ;;
  --help|-h)          usage; exit 0 ;;
  *)                  usage >&2; exit 2 ;;
esac
