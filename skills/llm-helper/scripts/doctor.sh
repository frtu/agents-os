#!/usr/bin/env bash
# llm-helper doctor: validate prerequisites.
set -euo pipefail
ok=1
need() {
  if command -v "$1" >/dev/null 2>&1; then
    echo "ok      $1 ($("$1" --version 2>/dev/null | head -1))"
  else
    echo "MISSING $1 — install it ($2)"
    ok=0
  fi
}
need python3 "python.org or brew install python3"
need curl "brew install curl"

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if python3 - "$script_dir" <<'EOF'
import sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1])))
import llm_helper
config = llm_helper.resolve_config()
if config["base_url"] and config["api_key"]:
    # identity only: WHICH vars resolved and from where — never values
    sources = ", ".join(f"{k}<-{v}" for k, v in sorted(config["source"].items()))
    print(f"ok      config resolved ({sources})")
else:
    print("MISSING config — set SKILL_LLM_BASE_URL / SKILL_LLM_API_KEY in env or a .env file")
    sys.exit(1)
EOF
then
  :
else
  ok=0
fi

[ "$ok" -eq 1 ] && echo "all good" || exit 1
