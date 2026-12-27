#!/usr/bin/env bash
# Start / stop the backend API (with an optional docker compose stack) locally
# with uv. Whole stack: ../start.sh. See README.md (Run, Dependencies).
#
# Modular lifecycle (start|stop|restart|status|logs) modeled on the
# bootstrap-python start.sh: background start with a pid file and a
# timestamped log, graceful SIGTERM stop, `status` for probes, `logs` to
# follow. No arguments = foreground (Ctrl+C stops everything), which is what
# ../start.sh and the docs use.
#
# Docker dependency: DOCKER_COMPOSE in .env points at the docker compose
# folder/file of the stack the app depends on (folder with docker-compose.yml,
# or the -f file path itself); `start` brings it up, `stop`/Ctrl+C tears it
# down unless --keep-docker. `restart` restarts only the app; pass --all to
# also bounce the compose stack.
#
# Usage: ./start.sh [COMMAND] [OPTIONS]
#   Commands: start (background) | stop | restart | status | logs | fg
#   No command = fg — the historic behavior ../start.sh relies on.
#   Options:  -p/--port, -h/--host, --no-docker, --keep-docker,
#             --no-reload, --skip-sync, --all, --help

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../scripts/start-lib.sh
source "$SCRIPT_DIR/../scripts/start-lib.sh"

# RUN_DIR is overridable so tests never touch a real run's pid/log.
RUN_DIR="${RUN_DIR:-$SCRIPT_DIR/.run}"
PID_FILE="$RUN_DIR/backend.pid"
LOG_FILE="$RUN_DIR/backend.log"
# Present while the docker stack runs because this script started it, so a
# later `./start.sh stop` (another process) knows it may tear it down.
DOCKER_MARK="$RUN_DIR/docker.started"
STOP_TIMEOUT="${STOP_TIMEOUT:-10}"

# Everything below (uv sync, uvicorn, migrations) needs the backend folder —
# the old script did `cd "$SCRIPT_DIR"` before running uv; keep that, however
# the script was invoked.
cd "$SCRIPT_DIR"

lcc_load_env

# shell env > .env > defaults; CLI flags win. The docker stack is on by
# default here (--no-docker to skip it).
PORT="${PORT:-8010}"
HOST="${HOST:-127.0.0.1}"  # spec 003 FR-6: loopback unless opted in
# Docker dependency of this script: a docker compose stack. Override in .env
# (DOCKER_COMPOSE=/abs/or/relative/docker-compose.yml or its folder); default
# keeps the historic in-repo location. Relative paths resolve from this folder.
DOCKER_COMPOSE="${DOCKER_COMPOSE:-$LCC_ROOT/_infra_/docker-temporal/docker-compose.yml}"
case "$DOCKER_COMPOSE" in
    /*) ;;  # absolute — as is
    *)  DOCKER_COMPOSE="$SCRIPT_DIR/${DOCKER_COMPOSE#./}" ;;
esac
if [[ -d "$DOCKER_COMPOSE" ]]; then
    DOCKER_COMPOSE="$DOCKER_COMPOSE/docker-compose.yml"
fi
# Host ports the stack publishes (space- or comma-separated); checked for
# conflicts before `up`. Empty = no check.
DOCKER_PORTS="${DOCKER_PORTS:-}"
# Optional command run (from backend/) once the stack is healthy; never fatal.
DOCKER_READY_CMD="${DOCKER_READY_CMD:-}"
# Optional web UI port of the stack, printed with the endpoints.
DOCKER_UI_PORT="${DOCKER_UI_PORT:-}"

# App to serve: core | jira | obsidian | obsidian,jira (spec 010 FR-4). With both,
# the first is the primary (FR-8): the app reads this variable.
LCC_EXTENSION="${LCC_EXTENSION:-core}"

WITH_DOCKER=1
KEEP_DOCKER=0
SKIP_SYNC=false
RELOAD=true
ALL=false
COMMAND="fg"  # no command = foreground; ../start.sh composes on this
FOREGROUND=true
HEALTH_TIMEOUT_S=180

usage() {
    cat <<EOF
Usage: $0 [COMMAND] [OPTIONS]

Commands:
    start       Start in the background: pid in .run/backend.pid, log in
                .run/backend.log; starts the docker stack first
    fg          Foreground (default when no command is given; Ctrl+C stops
                the backend and the docker stack it started)
    stop        Stop the background process (SIGTERM, then SIGKILL after
                \$STOP_TIMEOUT) and, if this script started it, the docker stack
    restart     stop + start (app only; add --all to also bounce the stack)
    status      Show whether the backend is running (and the docker stack)
    logs        Follow .run/backend.log

Options:
    -p, --port PORT       Backend API port (default: 8010)
    -h, --host HOST       Backend bind address (default: 127.0.0.1; 0.0.0.0
                          exposes the unauthenticated API to the network)
    -x, --extension NAME  core (default), jira (spec 005), obsidian (spec 009) or
                          both: obsidian,jira (the first is the primary)
    --no-docker           Backend only (simulation engine, no Docker)
    --keep-docker         Leave the docker stack running when the backend stops
    --no-reload           Run uvicorn without --reload
    --skip-sync           Skip 'uv sync'
    --all                 restart/stop: also stop/start the docker stack
    --help                Show this help message

Environment variables (or backend/.env):
    PORT, HOST, LCC_EXTENSION, DOCKER_COMPOSE (docker compose file/folder), DOCKER_PORTS
    (host ports to check), DOCKER_READY_CMD (run once healthy), DOCKER_UI_PORT
    (stack web UI, printed after start), STOP_TIMEOUT, DATABASE_URL (PostgreSQL
    store, spec 004 — pending migrations are applied on start), CORS_ORIGINS,
    SQLITE_PATH, SIMULATION_TICK_SECONDS, SCHEDULER_TICK_SECONDS
    (see .env.example)

Examples:
    $0                    # docker stack + backend :8010, foreground (Ctrl+C)
    $0 start              # same, in the background (.run/backend.pid)
    $0 -p 8100            # backend on :8100
    $0 status             # is it running?
    $0 stop               # stop background backend (+ docker stack it started)
    $0 restart --all      # bounce app + docker stack
EOF
    exit 0
}

while [[ $# -gt 0 ]]; do
    case $1 in
        start) COMMAND="start"; FOREGROUND=false; shift ;;
        fg) COMMAND="fg"; FOREGROUND=true; shift ;;
        stop) COMMAND="stop"; shift ;;
        restart) COMMAND="restart"; FOREGROUND=false; shift ;;
        status) COMMAND="status"; shift ;;
        logs) COMMAND="logs"; shift ;;
        -p|--port) lcc_need_value "$@"; PORT="$2"; shift 2 ;;
        -h|--host) lcc_need_value "$@"; HOST="$2"; shift 2 ;;
        -x|--extension) lcc_need_value "$@"; LCC_EXTENSION="$2"; shift 2 ;;
        --no-docker) WITH_DOCKER=0; shift ;;
        --keep-docker) KEEP_DOCKER=1; shift ;;
        --no-reload) RELOAD=false; shift ;;
        --skip-sync) SKIP_SYNC=true; shift ;;
        --all) ALL=true; shift ;;
        --help) usage ;;
        *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
done

case "$LCC_EXTENSION" in
    core) APP_MODULE="app.main:app" ;;
    jira|obsidian) APP_MODULE="app.extensions.$LCC_EXTENSION.main:app" ;;
    jira,obsidian|obsidian,jira) APP_MODULE="app.extensions.together.main:app" ;;
    *)  # spec 010 FR-5
        echo "Unknown extension: $LCC_EXTENSION (use core, jira, obsidian or obsidian,jira)" >&2
        exit 2 ;;
esac

export PORT HOST LCC_EXTENSION
# Allow the vite dev server on its default port unless configured otherwise.
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
export CORS_ORIGINS="${CORS_ORIGINS:-http://localhost:$FRONTEND_PORT,http://127.0.0.1:$FRONTEND_PORT}"

# Timestamped progress logging to stderr (bootstrap-python practice).
log() { lcc_log "$@"; }
log "Command: $COMMAND (foreground=$FOREGROUND, docker=$WITH_DOCKER, keep-docker=$KEEP_DOCKER, all=$ALL, skip-sync=$SKIP_SYNC)"

# ---- backend process (pid file + log) -------------------------------------- #

running_pid() {
    [[ -f "$PID_FILE" ]] || return 1
    local pid
    pid="$(cat "$PID_FILE")"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
        echo "$pid"
        return 0
    fi
    rm -f "$PID_FILE"  # stale
    return 1
}

# ---- docker compose stack (only when WITH_DOCKER=1) ------------------------ #

# Fail early, with the reason, when Docker cannot run the stack.
check_docker() {
    if ! command -v docker >/dev/null 2>&1; then
        echo "Error: docker not found; the docker stack needs Docker. Install it or use --no-docker." >&2
        exit 2
    fi
    if ! docker info >/dev/null 2>&1; then
        echo "Error: the Docker daemon is not running. Start Docker Desktop, or use --no-docker." >&2
        exit 2
    fi
    if [[ ! -f "$DOCKER_COMPOSE" ]]; then
        echo "Error: docker compose file not found: $DOCKER_COMPOSE (set DOCKER_COMPOSE in .env, or use --no-docker)." >&2
        exit 2
    fi
}

# Run inside the stack's folder so its own .env (compose interpolation) applies.
docker_stack() {
    (cd "$(dirname "$DOCKER_COMPOSE")" && docker compose -f "$(basename "$DOCKER_COMPOSE")" "$@")
}

# Stack health from its running containers: "absent" (none running),
# "healthy" (all running and healthy, or without a healthcheck), else
# "starting". One-shot init containers that exited are not listed by `ps`.
docker_health() {
    local states state health n=0 ready=0
    states="$(docker_stack ps --format '{{.State}} {{.Health}}' 2>/dev/null || true)"
    while read -r state health; do
        [[ -z "$state" ]] && continue
        n=$((n + 1))
        if [[ "$state" == "running" && ( -z "$health" || "$health" == "healthy" ) ]]; then
            ready=$((ready + 1))
        fi
    done <<<"$states"
    if [[ $n -eq 0 ]]; then
        echo "absent"
    elif [[ $ready -eq $n ]]; then
        echo "healthy"
    else
        echo "starting"
    fi
}

# Wait for the stack to be healthy, then run DOCKER_READY_CMD if set.
# Background; never fatal.
await_docker() {
    local i status
    for ((i = 0; i < HEALTH_TIMEOUT_S / 2; i++)); do
        status="$(docker_health)"
        if [[ "$status" == "healthy" ]]; then
            log "Docker stack ready ($DOCKER_COMPOSE)${DOCKER_UI_PORT:+ · UI http://localhost:$DOCKER_UI_PORT}"
            if [[ -n "$DOCKER_READY_CMD" ]]; then
                (cd "$SCRIPT_DIR" && eval "$DOCKER_READY_CMD") >/dev/null \
                    || log "Warning: DOCKER_READY_CMD failed: $DOCKER_READY_CMD"
            fi
            return 0
        fi
        sleep 2
    done
    log "Warning: docker stack not healthy after ${HEALTH_TIMEOUT_S}s (last status: $(docker_health))."
    log "  Inspect with:  docker compose -f $DOCKER_COMPOSE logs"
}

docker_up() {
    [[ "$WITH_DOCKER" == "1" ]] || return 0
    check_docker
    if [[ "$(docker_health)" == "healthy" ]]; then
        log "Docker stack already running; reusing it."
        return 0
    fi
    local p
    for p in ${DOCKER_PORTS//,/ }; do
        lcc_check_port "$p" "Docker stack"
    done
    log "Starting docker stack (docker compose -f $DOCKER_COMPOSE up -d)..."
    docker_stack up -d
    STARTED_DOCKER=1
    mkdir -p "$RUN_DIR"
    touch "$DOCKER_MARK"
    await_docker &
    HEALTH_PID=$!
    disown "$HEALTH_PID" # no job notice when cleanup stops it
}

docker_down() {
    # Only stop the containers this run started; a stack that was already
    # running (e.g. from ../start.sh) is left alone.
    [[ "$WITH_DOCKER" == "1" ]] || return 0  # --no-docker / app-only restart
    [[ -f "$DOCKER_MARK" ]] && STARTED_DOCKER=1
    if [[ "${STARTED_DOCKER:-0}" == "1" && "$KEEP_DOCKER" == "0" ]]; then
        log "Stopping docker stack..."
        docker_stack down || true
        rm -f "$DOCKER_MARK"
    elif [[ "$WITH_DOCKER" == "1" ]]; then
        log "Docker stack left running. Stop it with:"
        log "  docker compose -f $DOCKER_COMPOSE down"
    fi
}

docker_ps() {
    if [[ "$WITH_DOCKER" == "1" ]]; then
        log "Docker compose stack: $DOCKER_COMPOSE"
        docker_stack ps || true
    else
        log "Docker stack: disabled (--no-docker)"
    fi
}

# ---- migrations (spec 004 FR-3) -------------------------------------------- #

# When DATABASE_URL is set, apply pending Postgres migrations before the app
# starts — fail fast with the runner's error instead of a half-booted API.
run_migrations() {
    [[ -n "${DATABASE_URL:-}" ]] || return 0
    log "DATABASE_URL set — applying pending PostgreSQL migrations (migration/run.py)"
    uv run python -m migration.run \
        || { log "ERROR: PostgreSQL migrations failed — not starting the backend."; exit 1; }
}

# ---- commands --------------------------------------------------------------- #

# spec 003 FR-7: binding beyond loopback must be visible.
warn_if_exposed() {
    case "$HOST" in
        127.0.0.1|localhost|::1) ;;
        *) log "WARNING: binding to $HOST (not loopback) — the API has NO authentication; anyone who can reach port $PORT can drive it." ;;
    esac
}

# spec 003 FR-8: does the running backend answer its liveness probe?
probe_health() {
    if ! command -v curl >/dev/null 2>&1; then
        log "  Health: unknown (curl not found)"
        return 0
    fi
    if curl -fsS --max-time 2 "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
        log "  Health: ok (http://localhost:$PORT/health)"
    else
        log "  Health: NOT answering on http://localhost:$PORT/health (starting, or check $LOG_FILE)"
    fi
}

print_endpoints() {
    log "Interfaces:"
    log "  API (Swagger UI): http://localhost:$PORT/api"
    log "  REST + WS:        http://localhost:$PORT/api/v1"
    log "  OpenAPI JSON:     http://localhost:$PORT/openapi.json"
    log "  Health (live):    http://localhost:$PORT/health"
    log "  Ready:            http://localhost:$PORT/ready"
    if [[ "$WITH_DOCKER" == "1" && -n "$DOCKER_UI_PORT" ]]; then
        log "  Docker UI:        http://localhost:$DOCKER_UI_PORT — web console of $DOCKER_COMPOSE"
    fi
}

do_start() {
    local pid cmd
    if pid="$(running_pid)"; then
        log "Already running (pid $pid) — nothing to do ('./start.sh restart' to bounce)"
        return 0
    fi
    lcc_require uv "install it: https://docs.astral.sh/uv/"
    if [[ "$SKIP_SYNC" == true ]]; then
        log "Skipping 'uv sync' (--skip-sync)"
    else
        log "Running 'uv sync' (use --skip-sync to skip)"
        uv sync --quiet
    fi

    docker_up
    run_migrations

    warn_if_exposed
    log "Starting backend on http://localhost:$PORT (API docs: http://localhost:$PORT/api)..."
    UVICORN_ARGS=("$APP_MODULE" --host "$HOST" --port "$PORT")
    [[ "$RELOAD" == true ]] && UVICORN_ARGS+=(--reload)

    if [[ "$FOREGROUND" == true ]]; then
        # Historic behavior (what plain `./start.sh` always did): uvicorn
        # attached to this terminal. It runs as a child, not via `exec` —
        # exec would replace this shell and drop the trap. Ctrl+C/SIGTERM (or
        # uvicorn exiting) runs cleanup, which kills the whole process tree
        # (uv → uvicorn → reload children) then tears the docker stack down
        # if this run started it.
        trap cleanup SIGINT SIGTERM EXIT
        print_endpoints
        log "Press Ctrl+C to stop."
        uv run uvicorn "${UVICORN_ARGS[@]}" &
        APP_PID=$!
        wait "$APP_PID" || true
        exit 0
    fi

    cmd="uv run uvicorn ${UVICORN_ARGS[*]}"
    mkdir -p "$RUN_DIR"
    log "Launching in background: $cmd (log: $LOG_FILE, pid file: $PID_FILE)"
    nohup uv run uvicorn "${UVICORN_ARGS[@]}" >>"$LOG_FILE" 2>&1 &
    echo $! >"$PID_FILE"
    sleep 1
    if kill -0 "$!" 2>/dev/null; then
        log "Started (pid $!) — './start.sh logs' to follow, './start.sh stop' to stop"
    else
        log "WARNING: process (pid $!) exited immediately — check $LOG_FILE"
        rm -f "$PID_FILE"
        return 1
    fi
    print_endpoints
}

do_stop() {
    local pid
    if pid="$(running_pid)"; then
        log "Stopping backend (pid $pid, SIGTERM, timeout ${STOP_TIMEOUT}s)"
        lcc_kill_tree "$pid" "$STOP_TIMEOUT"
        rm -f "$PID_FILE"
        log "Stopped (pid $pid)"
    else
        log "Backend not running (no valid pid file) — skipping app stop"
    fi
    if [[ "$ALL" == true ]]; then
        log "--all: also stopping the docker stack"
        STARTED_DOCKER=1
    fi
    docker_down
}

do_status() {
    local pid rc=0
    if pid="$(running_pid)"; then
        log "Backend running (pid $pid)"
        probe_health
    else
        log "Backend not running"
        rc=1
    fi
    docker_ps
    return $rc
}

# Foreground cleanup (trap on SIGINT/SIGTERM/EXIT): stop the uvicorn tree
# and the health watcher, then the docker stack per STARTED_DOCKER /
# KEEP_DOCKER.
cleanup() {
    trap - SIGINT SIGTERM EXIT
    log "Stopping backend..."
    lcc_kill_tree "${APP_PID:-}" "$STOP_TIMEOUT" 2>/dev/null || true
    lcc_kill_tree "${HEALTH_PID:-}" 2>/dev/null || true
    docker_down
}

case "$COMMAND" in
    start|fg)
        # Our own running backend holds the port: let do_start report it as
        # "Already running" instead of failing the busy-port check.
        running_pid >/dev/null || lcc_check_port "$PORT" "Backend"
        do_start
        ;;
    stop) do_stop ;;
    restart)
        if [[ "$ALL" == true ]]; then
            log "Restarting everything: stop (backend + docker stack) then start"
            do_stop; do_start
        else
            log "Restarting backend only (docker stack untouched — use --all to also bounce it)"
            # Temporarily disable docker so do_stop/do_start leave the stack alone.
            local_save_with=$WITH_DOCKER
            WITH_DOCKER=0
            do_stop
            do_start
            WITH_DOCKER=$local_save_with
        fi
        ;;
    status) do_status ;;
    logs)
        log "Following $LOG_FILE (Ctrl-C to stop)"
        mkdir -p "$RUN_DIR"
        touch "$LOG_FILE"
        tail -f "$LOG_FILE"
        ;;
esac
