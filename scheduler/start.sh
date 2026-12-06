#!/usr/bin/env bash
# Start / stop the project locally with uv.
#
# The start command lives in pyproject.toml — the first entry under [project.scripts]
# (e.g. `my-tool = "app.__main__:main"` → `uv run my-tool`). Change it there, not here.
# Override for one run with APP_CMD="uv run other-script" ./start.sh start
#
# Optional docker compose dependency: set DOCKER_PATH in .env to a folder holding a
# docker-compose.yml (relative paths resolve from this folder, e.g. ../docker/temporal).
# `start` brings it up before the app; `stop` stops it after the app. Empty = no docker.
# `restart` only restarts the app; pass --all to also bounce the compose stack.
#
# Usage: ./start.sh [start|stop|restart|status|logs] [--fg] [--skip-sync] [--no-docker] [--all]

set -euo pipefail

cd "$(dirname "$0")"

# Timestamped progress logging to stderr.
log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] start.sh: $*" >&2; }
RUN_DIR=".run"
PID_FILE="$RUN_DIR/app.pid"
LOG_FILE="$RUN_DIR/app.log"

usage() {
    cat <<EOF
Usage: $0 [COMMAND] [OPTIONS]

Commands:
    start       Start in the background (default); pid in $PID_FILE, log in $LOG_FILE
    stop        Stop the background process (SIGTERM, then SIGKILL after \$STOP_TIMEOUT)
    restart     stop + start (app only; add --all to also bounce dependencies)
    status      Show whether it is running (and the docker compose services, if any)
    logs        Follow $LOG_FILE

Options:
    --fg        start: run in the foreground (Ctrl-C to stop), no pid file
    --skip-sync start: skip 'uv sync'
    --no-docker start/stop: leave the DOCKER_PATH compose stack alone
    --all       restart: also stop/start the DOCKER_PATH compose stack
    --help      Show this help

Environment (.env is loaded first; created from .env.example if missing;
variables already set in the shell win):
    APP_CMD       Override the start command (default: uv run <first [project.scripts] entry>)
    DOCKER_PATH   Folder with a docker-compose.yml to start/stop with the app (default: none)
    DOCKER_UI_PORT Port of the stack's web UI, printed after start (e.g. Temporal UI 8080)
    STOP_TIMEOUT  Seconds to wait for a graceful stop (default: 10)
EOF
}

# Load .env without overriding variables already set in the environment.
load_env() {
    if [[ ! -f .env ]]; then
        if [[ -f .env.example ]]; then
            log ".env not found — creating it from .env.example"
            cp .env.example .env
        else
            log ".env not found and no .env.example to copy — continuing without it"
        fi
    fi
    [[ -f .env ]] || return 0
    log "Loading .env"
    local line key count=0
    while IFS= read -r line || [[ -n "$line" ]]; do
        [[ "$line" =~ ^[[:space:]]*(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)= ]] || continue
        key="${BASH_REMATCH[2]}"
        if [[ -n "${!key+x}" ]]; then
            log "  .env: $key already set in environment — keeping shell value"
            continue
        fi
        eval "export ${line#export }"
        count=$((count + 1))
    done < .env
    log "  .env: loaded $count variable(s)"
}

# First key under [project.scripts] in pyproject.toml.
script_name() {
    awk -F'=' '
        /^\[project\.scripts\]/ { in_scripts = 1; next }
        /^\[/                   { in_scripts = 0 }
        in_scripts && NF > 1    { gsub(/[ "\047]/, "", $1); print $1; exit }
    ' pyproject.toml
}

app_cmd() {
    if [[ -n "${APP_CMD:-}" ]]; then
        echo "$APP_CMD"
        return
    fi
    local name
    name="$(script_name)"
    if [[ -z "$name" ]]; then
        echo "start.sh: no [project.scripts] entry in pyproject.toml" >&2
        exit 2
    fi
    echo "uv run $name"
}

running_pid() {
    [[ -f "$PID_FILE" ]] || return 1
    local pid
    pid="$(cat "$PID_FILE")"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
        echo "$pid"
        return 0
    fi
    rm -f "$PID_FILE"   # stale
    return 1
}

# ---- docker compose (only when DOCKER_PATH is set) ------------------------- #

docker_enabled() {
    [[ "$USE_DOCKER" == true && -n "${DOCKER_PATH:-}" ]]
}

# Run `docker compose <args>` inside DOCKER_PATH so the stack's own .env applies.
compose() {
    if [[ ! -d "$DOCKER_PATH" ]]; then
        log "ERROR: DOCKER_PATH '$DOCKER_PATH' is not a directory"; exit 2
    fi
    command -v docker >/dev/null || { log "ERROR: docker not found"; exit 2; }
    log "  docker compose $* (in $DOCKER_PATH)"
    (cd "$DOCKER_PATH" && docker compose "$@")
}

docker_up() {
    docker_enabled || { log "Docker compose disabled (DOCKER_PATH unset or --no-docker) — skipping"; return 0; }
    log "Starting docker compose stack: $DOCKER_PATH"
    compose up -d
    log "Docker compose stack is up"
}

docker_down() {
    docker_enabled || { log "Docker compose disabled — skipping stop"; return 0; }
    log "Stopping docker compose stack: $DOCKER_PATH"
    compose stop
    log "Docker compose stack stopped"
}

# ---- commands --------------------------------------------------------------- #

do_start() {
    local pid cmd
    if pid="$(running_pid)"; then
        log "Already running (pid $pid) — nothing to do"
        return 0
    fi
    log "Not running — starting"
    command -v uv >/dev/null || { log "ERROR: uv not found — https://docs.astral.sh/uv/"; exit 2; }
    log "uv found: $(command -v uv)"
    if [[ "$SKIP_SYNC" == true ]]; then
        log "Skipping 'uv sync' (--skip-sync)"
    else
        log "Running 'uv sync' (use --skip-sync to skip)"
        uv sync --quiet
        log "'uv sync' done"
    fi
    docker_up
    cmd="$(app_cmd)"
    if [[ "$FOREGROUND" == true ]]; then
        log "Starting in foreground: $cmd"
        print_endpoints
        exec $cmd
    fi
    mkdir -p "$RUN_DIR"
    log "Launching in background: $cmd (log: $LOG_FILE, pid file: $PID_FILE)"
    nohup $cmd >>"$LOG_FILE" 2>&1 &
    echo $! >"$PID_FILE"
    sleep 1
    if kill -0 "$!" 2>/dev/null; then
        log "Started (pid $!) — './start.sh logs' to follow, './start.sh stop' to stop"
    else
        log "WARNING: process (pid $!) exited immediately — check $LOG_FILE"
        rm -f "$PID_FILE"
    fi
    print_endpoints
}

# Tell the user where the app can be reached.
print_endpoints() {
    local host="${APP_HOST:-127.0.0.1}" port="${APP_PORT:-8000}"
    local base="http://$host:$port"
    log "Interfaces:"
    log "  Web (Swagger UI): $base/api  — interactive docs for all routes"
    log "  API (OpenAPI JSON): $base/openapi.json"
    log "  ReDoc: $base/redoc"
    log "  Health: $base/health"
    if [[ -n "${DOCKER_UI_PORT:-}" ]]; then
        log "  Docker UI: http://localhost:${DOCKER_UI_PORT} — web console of the compose stack in ${DOCKER_PATH:-DOCKER_PATH}"
    fi
}

do_stop() {
    local pid
    if pid="$(running_pid)"; then
        log "Stopping pid $pid (SIGTERM, timeout ${STOP_TIMEOUT:-10}s)"
        kill -TERM "$pid" 2>/dev/null || true
        local waited=0
        for _ in $(seq "${STOP_TIMEOUT:-10}"); do
            kill -0 "$pid" 2>/dev/null || break
            sleep 1
            waited=$((waited + 1))
            (( waited % 5 == 0 )) && log "Still waiting for pid $pid to exit (${waited}s)..."
        done
        if kill -0 "$pid" 2>/dev/null; then
            log "Graceful stop timed out after ${STOP_TIMEOUT:-10}s — sending SIGKILL to pid $pid"
            kill -KILL "$pid" 2>/dev/null || true
        fi
        rm -f "$PID_FILE"
        log "Stopped (pid $pid)"
    else
        log "App not running (no valid pid file) — skipping app stop"
    fi
    # Force-free the port in case a stray process (no pid file, orphaned reloader) still holds it.
    if [[ -f ./stop-kill-port-8000.sh ]]; then
        log "Force-killing anything left on port 8000 (stop-kill-port-8000.sh)"
        bash ./stop-kill-port-8000.sh >&2 || log "stop-kill-port-8000.sh failed — continuing"
    fi
    docker_down
}

do_status() {
    local pid rc=0
    if pid="$(running_pid)"; then
        log "Running (pid $pid)"
    else
        log "Not running"
        rc=1
    fi
    if docker_enabled; then
        log "Docker compose stack: $DOCKER_PATH"
        compose ps || true
    else
        log "Docker compose: disabled (DOCKER_PATH unset or --no-docker)"
    fi
    return $rc
}

COMMAND="start"
FOREGROUND=false
SKIP_SYNC=false
USE_DOCKER=true
ALL=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        start|stop|restart|status|logs) COMMAND="$1" ;;
        --fg)        FOREGROUND=true ;;
        --skip-sync) SKIP_SYNC=true ;;
        --no-docker) USE_DOCKER=false ;;
        --all)       ALL=true ;;
        --help|-h)   usage; exit 0 ;;
        *)           echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

load_env
log "Command: $COMMAND (foreground=$FOREGROUND, skip-sync=$SKIP_SYNC, docker=$USE_DOCKER, all=$ALL)"

case "$COMMAND" in
    start)   do_start ;;
    stop)    do_stop ;;
    restart)
        if [[ "$ALL" == true ]]; then
            log "Restarting everything: stop (app + dependencies) then start"
            do_stop; do_start
        else
            log "Restarting app only (dependencies untouched — use --all to also bounce them)"
            # Temporarily disable docker so do_stop/do_start leave the stack alone.
            USE_DOCKER=false
            do_stop
            do_start
            USE_DOCKER=true
        fi
        ;;
    status)  do_status ;;
    logs)    log "Following $LOG_FILE (Ctrl-C to stop)"; mkdir -p "$RUN_DIR"; touch "$LOG_FILE"; tail -f "$LOG_FILE" ;;
esac
