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
#
# Usage: ./start.sh [start|stop|restart|status|logs] [--fg] [--skip-sync] [--no-docker]

set -euo pipefail

cd "$(dirname "$0")"

RUN_DIR=".run"
PID_FILE="$RUN_DIR/app.pid"
LOG_FILE="$RUN_DIR/app.log"

usage() {
    cat <<EOF
Usage: $0 [COMMAND] [OPTIONS]

Commands:
    start       Start in the background (default); pid in $PID_FILE, log in $LOG_FILE
    stop        Stop the background process (SIGTERM, then SIGKILL after \$STOP_TIMEOUT)
    restart     stop + start
    status      Show whether it is running (and the docker compose services, if any)
    logs        Follow $LOG_FILE

Options:
    --fg        start: run in the foreground (Ctrl-C to stop), no pid file
    --skip-sync start: skip 'uv sync'
    --no-docker start/stop: leave the DOCKER_PATH compose stack alone
    --help      Show this help

Environment (.env is loaded first; variables already set in the shell win):
    APP_CMD       Override the start command (default: uv run <first [project.scripts] entry>)
    DOCKER_PATH   Folder with a docker-compose.yml to start/stop with the app (default: none)
    STOP_TIMEOUT  Seconds to wait for a graceful stop (default: 10)
EOF
}

# Load .env without overriding variables already set in the environment.
load_env() {
    [[ -f .env ]] || return 0
    local line key
    while IFS= read -r line || [[ -n "$line" ]]; do
        [[ "$line" =~ ^[[:space:]]*(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)= ]] || continue
        key="${BASH_REMATCH[2]}"
        [[ -n "${!key+x}" ]] && continue
        eval "export ${line#export }"
    done < .env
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
        echo "start.sh: DOCKER_PATH '$DOCKER_PATH' is not a directory" >&2
        exit 2
    fi
    command -v docker >/dev/null || { echo "start.sh: docker not found" >&2; exit 2; }
    (cd "$DOCKER_PATH" && docker compose "$@")
}

docker_up() {
    docker_enabled || return 0
    echo "Starting docker compose stack: $DOCKER_PATH"
    compose up -d
}

docker_down() {
    docker_enabled || return 0
    echo "Stopping docker compose stack: $DOCKER_PATH"
    compose stop
}

# ---- commands --------------------------------------------------------------- #

do_start() {
    local pid cmd
    if pid="$(running_pid)"; then
        echo "Already running (pid $pid)"
        return 0
    fi
    command -v uv >/dev/null || { echo "start.sh: uv not found — https://docs.astral.sh/uv/" >&2; exit 2; }
    docker_up
    if [[ "$SKIP_SYNC" == false ]]; then
        uv sync --quiet
    fi
    cmd="$(app_cmd)"
    if [[ "$FOREGROUND" == true ]]; then
        echo "Starting (foreground): $cmd"
        exec $cmd
    fi
    mkdir -p "$RUN_DIR"
    nohup $cmd >>"$LOG_FILE" 2>&1 &
    echo $! >"$PID_FILE"
    echo "Started (pid $!): $cmd — log: $LOG_FILE"
}

do_stop() {
    local pid
    if pid="$(running_pid)"; then
        kill -TERM "$pid" 2>/dev/null || true
        for _ in $(seq "${STOP_TIMEOUT:-10}"); do
            kill -0 "$pid" 2>/dev/null || break
            sleep 1
        done
        if kill -0 "$pid" 2>/dev/null; then
            echo "Graceful stop timed out; killing pid $pid"
            kill -KILL "$pid" 2>/dev/null || true
        fi
        rm -f "$PID_FILE"
        echo "Stopped (pid $pid)"
    else
        echo "Not running"
    fi
    docker_down
}

do_status() {
    local pid rc=0
    if pid="$(running_pid)"; then
        echo "Running (pid $pid)"
    else
        echo "Not running"
        rc=1
    fi
    if docker_enabled; then
        echo "Docker compose stack: $DOCKER_PATH"
        compose ps || true
    fi
    return $rc
}

COMMAND="start"
FOREGROUND=false
SKIP_SYNC=false
USE_DOCKER=true
while [[ $# -gt 0 ]]; do
    case "$1" in
        start|stop|restart|status|logs) COMMAND="$1" ;;
        --fg)        FOREGROUND=true ;;
        --skip-sync) SKIP_SYNC=true ;;
        --no-docker) USE_DOCKER=false ;;
        --help|-h)   usage; exit 0 ;;
        *)           echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

load_env

case "$COMMAND" in
    start)   do_start ;;
    stop)    do_stop ;;
    restart) do_stop; do_start ;;
    status)  do_status ;;
    logs)    mkdir -p "$RUN_DIR"; touch "$LOG_FILE"; tail -f "$LOG_FILE" ;;
esac
