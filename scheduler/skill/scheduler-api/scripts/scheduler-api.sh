#!/bin/bash
# scheduler-api.sh — entry point of the scheduler-api skill.
#
#   scheduler-api.sh <command> [options]   run the CLI (see --help)
#   scheduler-api.sh --test                run the skill's tests
#
# Stdlib-only Python: no venv, no dependencies. Needs python3 >= 3.9.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "${1:-}" = "--test" ]; then
    exec python3 -m unittest discover -s "$SCRIPT_DIR" -p 'test_*.py'
fi
exec python3 "$SCRIPT_DIR/scheduler_api.py" "$@"
