#!/usr/bin/env bash
# Install temporal-mcp (stdio MCP server) and register it, enabled, with opencode and Claude Code.
#
# Steps:
#   1. Install the temporal-mcp binary via the official install script.
#   2. Create a read-only YAML config at ~/.config/temporal-mcp/temporal-mcp.yaml.
#   3. Register the server in ~/.config/opencode/opencode.json under mcp.temporal (enabled).
#   4. Register the server with Claude Code at user scope (all projects) and clear any
#      per-project "disabled" flag for it in ~/.claude.json.
#
# A client whose CLI is not installed is skipped with a warning. Re-running is safe.
#
# Usage: ./install-temporal-mcp.sh [--address HOST:PORT] [--namespace NAME] [--force-yaml]
#                                  [--skip-opencode] [--skip-claude]
set -euo pipefail

ADDRESS="localhost:7233"
NAMESPACE="default"
FORCE_YAML=0
DO_OPENCODE=1
DO_CLAUDE=1
SERVER_NAME="temporal"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --address) ADDRESS="$2"; shift 2 ;;
    --namespace) NAMESPACE="$2"; shift 2 ;;
    --force-yaml) FORCE_YAML=1; shift ;;
    --skip-opencode) DO_OPENCODE=0; shift ;;
    --skip-claude) DO_CLAUDE=0; shift ;;
    -h|--help)
      sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

# --- 1. Binary ---------------------------------------------------------------
BIN_DIR="${HOME}/.local/bin"
mkdir -p "$BIN_DIR"
export BIN_DIR
curl -sSfL https://temporal.download/mcp.sh | sh

BIN=""
for candidate in "${BIN_DIR}/temporal-mcp" "$(command -v temporal-mcp || true)" \
                 "${HOME}/.temporalio/bin/temporal-mcp"; do
  if [[ -n "$candidate" && -x "$candidate" ]]; then BIN="$candidate"; break; fi
done
if [[ -z "$BIN" ]]; then
  echo "ERROR: temporal-mcp binary not found after install" >&2
  exit 1
fi
echo "Using ${BIN}"

# --- 2. Config ---------------------------------------------------------------
CONF_DIR="${HOME}/.config/temporal-mcp"
CONF_FILE="${CONF_DIR}/temporal-mcp.yaml"
if [[ ! -f "$CONF_FILE" || "$FORCE_YAML" -eq 1 ]]; then
  mkdir -p "$CONF_DIR"
  cat > "$CONF_FILE" <<EOF
# temporal-mcp config — read-only by default.
# Opt in to workflow starts by uncommenting and listing workflow types.
targets:
  - name: local-dev
    description: Local Temporal dev server
    address: ${ADDRESS}
    namespace: ${NAMESPACE}
    # workflows:
    #   - MyAllowedWorkflow
EOF
  echo "Wrote ${CONF_FILE}"
else
  echo "Config already exists, keeping ${CONF_FILE} (use --force-yaml to overwrite)"
fi

# --- 3. opencode -------------------------------------------------------------
if [[ "$DO_OPENCODE" -eq 1 ]]; then
  if command -v opencode >/dev/null 2>&1 || [[ -f "${HOME}/.config/opencode/opencode.json" ]]; then
    OPENCODE_JSON="${HOME}/.config/opencode/opencode.json"
    mkdir -p "$(dirname "$OPENCODE_JSON")"
    python3 - "$SERVER_NAME" "$BIN" "$CONF_FILE" "$OPENCODE_JSON" <<'PY'
import json, os, sys

name, bin_path, conf_file, path = sys.argv[1:5]
cfg = {}
if os.path.exists(path):
    with open(path) as f:
        cfg = json.load(f)
cfg.setdefault("$schema", "https://opencode.ai/config.json")

mcp = cfg.setdefault("mcp", {})
entry = mcp.get(name) or {}
# Keep any extra keys the user added (environment, timeout, …); force the essentials.
entry.update({
    "type": "local",
    "command": [bin_path, "-stdio", "--config", conf_file],
    "enabled": True,
})
mcp[name] = entry

tmp = path + ".tmp"
with open(tmp, "w") as f:
    json.dump(cfg, f, indent=2)
    f.write("\n")
os.replace(tmp, path)
print(f"opencode: registered and enabled '{name}' in {path}")
PY
  else
    echo "opencode: not installed, skipped" >&2
  fi
fi

# --- 4. Claude Code ----------------------------------------------------------
if [[ "$DO_CLAUDE" -eq 1 ]]; then
  if command -v claude >/dev/null 2>&1; then
    # Re-register so the command/config path is always current (add fails if it exists).
    claude mcp remove "$SERVER_NAME" -s user >/dev/null 2>&1 || true
    claude mcp add -s user "$SERVER_NAME" -- "$BIN" -stdio --config "$CONF_FILE"
    echo "claude: registered '${SERVER_NAME}' at user scope"

    # A server toggled off with /mcp is listed in projects.<dir>.disabledMcpServers
    # in ~/.claude.json; remove it there so it is enabled in every project.
    python3 - "$SERVER_NAME" "${HOME}/.claude.json" <<'PY'
import json, os, sys

name, path = sys.argv[1:3]
if not os.path.exists(path):
    sys.exit(0)
with open(path) as f:
    cfg = json.load(f)
changed = []
for proj, pcfg in (cfg.get("projects") or {}).items():
    disabled = pcfg.get("disabledMcpServers")
    if isinstance(disabled, list) and name in disabled:
        pcfg["disabledMcpServers"] = [s for s in disabled if s != name]
        changed.append(proj)
if changed:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, path)
    print(f"claude: re-enabled '{name}' in {len(changed)} project(s)")
else:
    print(f"claude: '{name}' is enabled (not disabled in any project)")
PY
  else
    echo "claude: not installed, skipped" >&2
  fi
fi

echo "Done. Restart opencode and Claude Code, then check '/mcp' in each (or 'claude mcp list')."
