#!/usr/bin/env bash
# One-shot switch of the backend to the PostgreSQL store (spec 004).
# Idempotent: safe to re-run.
#
#   1. backend/.env      — created from .env.example when missing (never overwritten)
#   2. DATABASE_URL      — uncommented in .env (added from .env.example, else the
#                          default, when the file has no such line)
#   3. role + database   — backend/migration/000_bootstrap.sh (needs the
#                          temporal-postgresql container running)
#   4. schema + tables   — uv run python -m migration.run (in backend/)
#
# Afterwards ./start.sh and backend/start.sh run on PostgreSQL and apply
# pending migrations on every start. To go back to SQLite, comment
# DATABASE_URL out in backend/.env.
#
# Usage: ./postgresql_bootstrap.sh [--help]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
# shellcheck source=scripts/start-lib.sh
source "$SCRIPT_DIR/scripts/start-lib.sh"

ENV_FILE="$BACKEND_DIR/.env"
EXAMPLE="$BACKEND_DIR/.env.example"
DEFAULT_URL="postgresql://lcc:lcc@localhost:5432/lcc"

case "${1:-}" in
    "") ;;
    -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
esac

lcc_require docker "Docker Desktop runs the temporal-postgresql container"
lcc_require uv "install it: https://docs.astral.sh/uv/"

# 1. .env from the example (an existing .env is kept as is).
if [[ ! -f "$ENV_FILE" ]]; then
    [[ -f "$EXAMPLE" ]] || { lcc_log "ERROR: neither .env nor .env.example found in $BACKEND_DIR"; exit 2; }
    cp "$EXAMPLE" "$ENV_FILE"
    lcc_log "Created backend/.env from backend/.env.example"
else
    lcc_log "Keeping existing .env"
fi

# 2. Enable DATABASE_URL: already active > uncomment the first commented one >
#    append (the example's value, else the default).
active='^[[:space:]]*(export[[:space:]]+)?DATABASE_URL='
commented='^[[:space:]]*#[[:space:]]*(export[[:space:]]+)?DATABASE_URL='
if grep -Eq "$active" "$ENV_FILE"; then
    lcc_log "DATABASE_URL already enabled in .env"
elif grep -Eq "$commented" "$ENV_FILE"; then
    tmp="$(mktemp)"
    awk -v re="$commented" '
        !done && $0 ~ re { sub(/^[[:space:]]*#[[:space:]]*/, ""); done = 1 }
        { print }
    ' "$ENV_FILE" >"$tmp"
    cat "$tmp" >"$ENV_FILE"  # keep the file's permissions
    rm -f "$tmp"
    lcc_log "Uncommented DATABASE_URL in .env"
else
    url="$(grep -E "$active|$commented" "$EXAMPLE" 2>/dev/null | head -1 \
        | sed -E 's/^[[:space:]]*#?[[:space:]]*(export[[:space:]]+)?DATABASE_URL=//' || true)"
    printf '\n# PostgreSQL store (spec 004) — added by postgresql_bootstrap.sh\nDATABASE_URL=%s\n' \
        "${url:-$DEFAULT_URL}" >>"$ENV_FILE"
    lcc_log "Added DATABASE_URL to .env"
fi

# Load .env (shell env still wins) so DATABASE_URL reaches the migrator.
lcc_load_env
[[ -n "${DATABASE_URL:-}" ]] || { lcc_log "ERROR: DATABASE_URL is empty in the shell environment; unset it and re-run"; exit 2; }

cd "$BACKEND_DIR"

# 3. Role + database (idempotent).
lcc_log "Creating the lcc role and database (migration/000_bootstrap.sh)"
./migration/000_bootstrap.sh

# 4. Schema + tables (pending migrations only).
lcc_log "Applying migrations (uv run python -m migration.run)"
uv run python -m migration.run

lcc_log "PostgreSQL store ready — ./start.sh and backend/start.sh now run on it"
