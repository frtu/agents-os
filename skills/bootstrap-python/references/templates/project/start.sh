#!/usr/bin/env bash
# Start / stop the project locally with uv.
#
# The start command lives in pyproject.toml — the first entry under [project.scripts]
# (e.g. `my-tool = "app.__main__:main"` → `uv run my-tool`). Change it there, not here.
# Override for one run with APP_CMD="uv run other-script" ./start.sh start
#
# Usage: ./start.sh [start|stop|restart|status|logs] [--fg] [--skip-sync]   (default: start)

set -euo pipefail

cd "$(dirname "$0")"

RUN_DIR=".run"
PID_FILE="$RUN_DIR/app.pid"
LOG_FILE="$RUN_DIR/app.log"
STOP_TIMEOUT="${STOP_TIMEOUT:-10}"

usage() {
    cat <<EOF
Usage: $0 [COMMAND] [OPTIONS]

Commands:
    start       Start in the background (default); pid in $PID_FILE, log in $LOG_FILE
    stop        Stop the background process (SIGTERM, then SIGKILL after ${STOP_TIMEOUT}s)
    restart     stop + start
    status      Show whether it is running
    logs        Follow $LOG_FILE

Options:
    --fg        start: run in the foreground (Ctrl-C to stop), no pid file
    --skip-sync start: skip 'uv sync'
    --help      Show this help

Environment:
    APP_CMD       Override the start command (default: uv run <first [project.scripts] entry>)
    STOP_TIMEOUT  Seconds to wait for a graceful stop (default: 10)
    .env          Loaded before start when present
EOF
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

prepare() {
    command -v uv >/dev/null || { echo "start.sh: uv not found — https://docs.astral.sh/uv/" >&2; exit 2; }
    if [[ -f .env ]]; then
        set -a; source .env; set +a
    fi
    if [[ "$SKIP_SYNC" == false ]]; then
        uv sync --quiet
    fi
}

do_start() {
    local pid cmd
    if pid="$(running_pid)"; then
        echo "Already running (pid $pid)"
        return 0
    fi
    prepare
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
    if ! pid="$(running_pid)"; then
        echo "Not running"
        return 0
    fi
    kill -TERM "$pid" 2>/dev/null || true
    for _ in $(seq "$STOP_TIMEOUT"); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 1
    done
    if kill -0 "$pid" 2>/dev/null; then
        echo "Graceful stop timed out; killing pid $pid"
        kill -KILL "$pid" 2>/dev/null || true
    fi
    rm -f "$PID_FILE"
    echo "Stopped (pid $pid)"
}

do_status() {
    local pid
    if pid="$(running_pid)"; then
        echo "Running (pid $pid)"
    else
        echo "Not running"
        return 1
    fi
}

COMMAND="start"
FOREGROUND=false
SKIP_SYNC=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        start|stop|restart|status|logs) COMMAND="$1" ;;
        --fg)        FOREGROUND=true ;;
        --skip-sync) SKIP_SYNC=true ;;
        --help|-h)   usage; exit 0 ;;
        *)           echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

case "$COMMAND" in
    start)   do_start ;;
    stop)    do_stop ;;
    restart) do_stop; do_start ;;
    status)  do_status ;;
    logs)    touch "$LOG_FILE" 2>/dev/null || { mkdir -p "$RUN_DIR"; touch "$LOG_FILE"; }; tail -f "$LOG_FILE" ;;
esac
