#!/bin/bash
# scan-es-template.sh — entry point. Runs the stdlib-only orchestrator; nothing to install.
#
# Usage:
#   scan-es-template.sh <template-folder> [-o <output-folder>] [options]
#                         # options: see `scan-es-template.sh --help`
#   scan-es-template.sh --test                    # run the unit tests
#
# Env:
#   SCAN_ES_TEMPLATE_OUTPUT   default output folder (default vault/raw/data)
#   SCAN_ES_TEMPLATE_PYTHON   base interpreter (default python3)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY_BASE="${SCAN_ES_TEMPLATE_PYTHON:-python3}"

if [ "${1:-}" = "--test" ]; then
    cd "$SCRIPT_DIR"
    exec "$PY_BASE" -m unittest discover -s "$SCRIPT_DIR" -p 'test_*.py' -v
fi

if [ -n "${SCAN_ES_TEMPLATE_OUTPUT:-}" ] && [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; then
    # default output from env when the caller did not pass -o
    has_o=false
    for arg in "$@"; do
        case "$arg" in -o|--output-dir) has_o=true ;; esac
    done
    if [ "$has_o" = false ]; then
        set -- "$@" -o "$SCAN_ES_TEMPLATE_OUTPUT"
    fi
fi

exec "$PY_BASE" "$SCRIPT_DIR/scan_templates.py" "$@"
