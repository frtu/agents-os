#!/bin/bash
# project-management.sh — entry point for the project-management skill.
# Usage: project-management.sh "Project A" [...] [--vault DIR] [--notes-dir DIR]
#        [--base-name NAME] [--dry-run] [--force] [--json] | --test | --help
# Thin wrapper: stdlib-only Python, so no venv bootstrap is needed.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

case "${1:-}" in
  --test)
    exec python3 -m unittest discover -s "$SCRIPT_DIR" -p 'test_*.py' -v
    ;;
  --help|-h)
    exec python3 "$SCRIPT_DIR/scaffold_pm.py" --help
    ;;
esac

exec python3 "$SCRIPT_DIR/scaffold_pm.py" "$@"
