#!/bin/bash
# skill-maintainer.sh — entry point. Runs the stdlib-only scripts; nothing to install.
#
# Usage:
#   skill-maintainer.sh conversations list [--count N] [--directory DIR] [--json]
#   skill-maintainer.sh conversations digest [--count N] [--session-id ID] [--json]
#                         # digest recent or named sessions -> JSON for the agent
#   skill-maintainer.sh --test      # unit tests (scripts/)
#   skill-maintainer.sh --eval      # deterministic eval pass (evals/run_evals.py)
#
# Env:
#   SKILL_CREATOR_PYTHON   base interpreter (default python3)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"
PY_BASE="${SKILL_CREATOR_PYTHON:-python3}"

if [ "${1:-}" = "--test" ]; then
    cd "$SCRIPT_DIR"
    exec "$PY_BASE" -m unittest discover -s "$SCRIPT_DIR" -p 'test_*.py' -v
fi

if [ "${1:-}" = "--eval" ]; then
    exec "$PY_BASE" "$SKILL_DIR/evals/run_evals.py" "${@:2}"
fi

if [ "${1:-}" = "conversations" ]; then
    shift
    exec "$PY_BASE" "$SCRIPT_DIR/conversation_digest.py" "$@"
fi

cat >&2 <<'EOF'
skill-maintainer: unknown usage
Usage:
  skill-maintainer.sh conversations list [--count N] [--directory DIR] [--json]
  skill-maintainer.sh conversations digest [--count N] [--session-id ID] [--json]
  skill-maintainer.sh --test      # unit tests
  skill-maintainer.sh --eval      # deterministic eval pass
EOF
exit 2
