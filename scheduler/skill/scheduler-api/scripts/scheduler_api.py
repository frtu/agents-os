#!/usr/bin/env python3
"""
scheduler_api — CLI for the scheduler service's REST API (Temporal schedules).

Read, create, modify, toggle, run, soft delete / restore schedules and check their
executions, through the scheduler HTTP API (Swagger UI at <base-url>/api).

    python3 scheduler_api.py [--url URL] [--json] <command> [options]

Commands
    health                       is the service up?
    list [--status S]            schedules: active (default) | inactive | all (never deleted)
    deleted                      soft-deleted schedules (DELETED-<id>)
    get ID                       one schedule (deleted ones too)
    create --name … --workflow … --task-queue … <recurrence> [options]
    update ID <fields to change> [--force]
    activate ID | deactivate ID  toggle
    run ID                       start one run now
    delete ID [--reason R]       soft delete → DELETED-<id> (there is no hard delete)
    restore ID [--active true|false]
    executions ID [--limit N] [--upcoming N]   recent runs (newest first) + next runs
    overview [--status S]        last run + next run of every schedule

Recurrence (create / update), exactly one of:
    --weekly mon,wed --at 09:30      --daily --at 07:00 [--weekdays-only]
    --monthly 15 --at 08:00          --monthly-weekday 2:tue --at 08:00
    --yearly 03-01 --at 00:00        --once 2027-01-05T10:00
    --every 15m|2h|1d                --cron "0 9 * * 1-5"
    --recurrence '{"kind": …}'       (raw JSON, any kind the API accepts)

Mutating commands (create, update, activate, deactivate, run, delete, restore) accept
--dry-run: print the request that would be sent, send nothing.

Output: readable text on stdout; --json prints {"ok": bool, "status": <http>, "data": …} or
{"ok": false, "status": …, "error": <code>, "message": …, "conflicts": […]}.
Error codes from the API: not_found, conflict, deleted, rejected, validation,
temporal_unavailable, temporal_error.

Environment
    SCHEDULER_API_URL   base URL of the service (default http://localhost:8000); --url wins.

Exit code: 0 = OK, 1 = the API refused the request (4xx), 2 = bad arguments,
3 = service unreachable (not running / wrong URL), 4 = Temporal unavailable or failing (5xx).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import scheduler_api_lib as lib

DEFAULT_URL = "http://localhost:8000"
MUTATING = {"create", "update", "activate", "deactivate", "run", "delete", "restore"}
STATUSES = ("active", "inactive", "all")
OVERLAPS = ("skip", "buffer_one", "buffer_all", "cancel_other", "terminate_other", "allow_all")


# --------------------------------------------------------------------------- #
# Arguments
# --------------------------------------------------------------------------- #

def _bool(text: str) -> bool:
    if text.lower() in ("true", "yes", "1", "on"):
        return True
    if text.lower() in ("false", "no", "0", "off"):
        return False
    raise argparse.ArgumentTypeError("use true or false")


def _add_recurrence(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("recurrence (exactly one; calendar kinds need --at)")
    g.add_argument("--weekly", metavar="DAYS", help="weekly on these days, e.g. mon,wed")
    g.add_argument("--daily", action="store_true", help="every day")
    g.add_argument("--weekdays-only", action="store_true", help="with --daily: Mon–Fri only")
    g.add_argument("--monthly", type=int, metavar="DAY", help="monthly on day 1–31")
    g.add_argument("--monthly-weekday", metavar="N:DAY", help="Nth weekday, e.g. 2:tue (N=1–4)")
    g.add_argument("--yearly", metavar="MM-DD", help="annually, e.g. 03-01")
    g.add_argument("--once", metavar="DATETIME", help="single run, e.g. 2027-01-05T10:00")
    g.add_argument("--every", metavar="DURATION", help="fixed interval: 15m, 2h, 1d, 90s")
    g.add_argument("--cron", metavar="EXPR", help='raw cron fallback, e.g. "0 9 * * 1-5"')
    g.add_argument("--recurrence", metavar="JSON", help="raw recurrence JSON object")
    g.add_argument("--at", metavar="HH:MM", help="wall-clock time in --tz (calendar kinds)")


def _add_fields(p: argparse.ArgumentParser) -> None:
    p.add_argument("--arg", action="append", metavar="VALUE", dest="arg_list",
                   help="workflow argument, repeatable; JSON if it parses, else a string")
    p.add_argument("--args", metavar="JSON", help="workflow arguments as a JSON array")
    p.add_argument("--tz", metavar="ZONE", help="IANA time zone, e.g. Europe/Paris (default UTC)")
    p.add_argument("--starts-at", metavar="ISO", help="no run before (aware ISO datetime)")
    p.add_argument("--ends-at", metavar="ISO", help="no run after (aware ISO datetime)")
    p.add_argument("--task-queue", help="Temporal task queue of the workflow")
    p.add_argument("--overlap", choices=OVERLAPS, help="when a run is due while one still runs")
    p.add_argument("--note", help="free-text note shown with the schedule")
    p.add_argument("--body", metavar="JSON|@FILE|-",
                   help="base JSON body (inline, @file or - for stdin); flags override it")
    p.add_argument("--force", action="store_true",
                   help="create / modify even if a similar schedule exists (default: refuse)")
    p.add_argument("-n", "--dry-run", action="store_true", help="print the request, send nothing")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="scheduler_api.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help=f"service base URL (default: $SCHEDULER_API_URL or {DEFAULT_URL})")
    ap.add_argument("--json", action="store_true", help="machine-readable JSON output")
    ap.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout in s (default 15)")
    sub = ap.add_subparsers(dest="command", required=True, metavar="command")
    # --url / --json also accepted after the command (`list --json`); SUPPRESS keeps the
    # top-level value when the subcommand doesn't repeat them.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--url", default=argparse.SUPPRESS, help="service base URL")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="machine-readable JSON output")

    def add(name: str, **kw: Any) -> argparse.ArgumentParser:
        return sub.add_parser(name, parents=[common], **kw)

    add("health", help="is the service up?")
    p = add("list", help="list schedules")
    p.add_argument("--status", choices=STATUSES, default="active", help="default: active")
    add("deleted", help="list soft-deleted schedules")
    p = add("get", help="get one schedule")
    p.add_argument("id")

    p = add("create", help="create a schedule",
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", help="human name (the id is derived from it unless --id)")
    p.add_argument("--id", dest="schedule_id", help="explicit schedule id")
    p.add_argument("--workflow", help="workflow type to start")
    p.add_argument("--max-runs", type=int, help="stop after N runs")
    p.add_argument("--inactive", action="store_true", help="create it deactivated")
    _add_fields(p)
    _add_recurrence(p)

    p = add("update", help="modify a schedule (only the fields given)")
    p.add_argument("id")
    p.add_argument("--name", help="new human name")
    p.add_argument("--clear-ends-at", action="store_true", help="remove the end bound")
    _add_fields(p)
    _add_recurrence(p)

    for name, text in (("activate", "activate a schedule"), ("deactivate", "deactivate it"),
                       ("run", "start one run now")):
        p = add(name, help=text)
        p.add_argument("id")
        p.add_argument("-n", "--dry-run", action="store_true", help="print the request only")
    p = add("delete", help="soft delete (→ DELETED-<id>)")
    p.add_argument("id")
    p.add_argument("--reason", help="why; stored in the deleted schedule's note")
    p.add_argument("-n", "--dry-run", action="store_true", help="print the request only")
    p = add("restore", help="restore a soft-deleted schedule")
    p.add_argument("id", help="DELETED-<id> or the original id")
    p.add_argument("--active", type=_bool, help="true|false (default: state when deleted)")
    p.add_argument("-n", "--dry-run", action="store_true", help="print the request only")

    p = add("executions", help="recent runs and next runs of a schedule")
    p.add_argument("id")
    p.add_argument("--limit", type=int, default=20, help="runs to show (default 20)")
    p.add_argument("--upcoming", type=int, default=5, help="future times to show (default 5)")
    p = add("overview", help="last run + next run of every schedule")
    p.add_argument("--status", choices=STATUSES, default="active", help="default: active")
    p.add_argument("--limit", type=int, default=1, help="runs per schedule (default 1)")
    return ap.parse_args(argv)


# --------------------------------------------------------------------------- #
# Request building
# --------------------------------------------------------------------------- #

def _read_body(spec: str | None) -> dict[str, Any] | None:
    if not spec:
        return None
    text = sys.stdin.read() if spec == "-" else (
        open(spec[1:], encoding="utf-8").read() if spec.startswith("@") else spec)
    body = json.loads(text)
    if not isinstance(body, dict):
        raise ValueError("--body must be a JSON object")
    return body


def _workflow_args(a: argparse.Namespace) -> list[Any] | None:
    if a.args and a.arg_list:
        raise ValueError("use --args or --arg, not both")
    if a.args:
        value = json.loads(a.args)
        if not isinstance(value, list):
            raise ValueError("--args must be a JSON array")
        return value
    return [lib.parse_arg_value(v) for v in a.arg_list] if a.arg_list else None


def _recurrence(a: argparse.Namespace) -> dict[str, Any] | None:
    return lib.build_recurrence(
        weekly=a.weekly, daily=a.daily, weekdays_only=a.weekdays_only, monthly=a.monthly,
        monthly_weekday=a.monthly_weekday, yearly=a.yearly, once=a.once, every=a.every,
        cron=a.cron, raw=a.recurrence, at=a.at,
    )


def build_call(a: argparse.Namespace) -> tuple[str, str, dict[str, Any], Any]:
    """(method, path, query, body) for the parsed command. Raises ValueError on bad input."""
    c = a.command
    if c == "health":
        return "GET", "/health", {}, None
    if c == "list":
        return "GET", "/schedules", {"status": a.status}, None
    if c == "deleted":
        return "GET", "/schedules/deleted", {}, None
    if c == "get":
        return "GET", lib.schedule_path(a.id), {}, None
    if c == "create":
        body = lib.build_create_body(
            _read_body(a.body), name=a.name, schedule_id=a.schedule_id, workflow=a.workflow,
            task_queue=a.task_queue, args=_workflow_args(a), recurrence=_recurrence(a),
            timezone=a.tz, starts_at=a.starts_at, ends_at=a.ends_at, max_runs=a.max_runs,
            overlap=a.overlap, inactive=a.inactive, note=a.note,
        )
        return "POST", "/schedules", {"force": a.force or None}, body
    if c == "update":
        body = lib.build_update_body(
            _read_body(a.body), name=a.name, args=_workflow_args(a), recurrence=_recurrence(a),
            timezone=a.tz, starts_at=a.starts_at, ends_at=a.ends_at,
            clear_ends_at=a.clear_ends_at, task_queue=a.task_queue, overlap=a.overlap,
            note=a.note,
        )
        return "PATCH", lib.schedule_path(a.id), {"force": a.force or None}, body
    if c in ("activate", "deactivate", "run"):
        return "POST", lib.schedule_path(a.id, c), {}, None
    if c == "delete":
        return "DELETE", lib.schedule_path(a.id), {"reason": a.reason}, None
    if c == "restore":
        return "POST", lib.schedule_path(a.id, "restore"), {"active": a.active}, None
    if c == "executions":
        return ("GET", lib.schedule_path(a.id, "executions"),
                {"limit": a.limit, "upcoming": a.upcoming}, None)
    if c == "overview":
        return "GET", "/executions", {"status": a.status, "limit": a.limit}, None
    raise ValueError(f"unknown command {c!r}")


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #

def render(command: str, data: Any) -> str:
    """Human text for a successful answer."""
    if command == "health":
        return f"scheduler service up (version {data.get('version')})"
    if command in ("list", "deleted"):
        return lib.format_list(data)
    if command == "run":
        return f"run triggered for {data['schedule_id']}"
    if command == "executions":
        return lib.format_executions(data)
    if command == "overview":
        return lib.format_overview(data)
    prefix = {"create": "created", "update": "updated", "activate": "activated",
              "deactivate": "deactivated", "delete": "soft-deleted", "restore": "restored"}
    head = f"{prefix[command]}:\n" if command in prefix else ""
    return head + lib.format_view(data)


def _emit(as_json: bool, payload: dict[str, Any], text: str, err: bool = False) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(text, file=sys.stderr if err else sys.stdout)


def main(argv: list[str] | None = None) -> int:
    a = parse_args(argv)
    base = a.url or os.environ.get("SCHEDULER_API_URL") or DEFAULT_URL
    try:
        method, path, query, body = build_call(a)
    except (ValueError, OSError) as err:  # json.JSONDecodeError is a ValueError
        _emit(a.json, {"ok": False, "status": None, "error": "bad_arguments",
                       "message": str(err)}, f"error: {err}", err=True)
        return 2

    if a.command in MUTATING and getattr(a, "dry_run", False):
        q = {k: v for k, v in query.items() if v is not None}
        plan = {"dry_run": True, "method": method, "url": base.rstrip("/") + path,
                "query": q, "body": body}
        text = f"DRY RUN — would send {method} {plan['url']}"
        if q:
            text += f"  query={json.dumps(q)}"
        if body is not None:
            text += "\n" + json.dumps(body, ensure_ascii=False, indent=2)
        _emit(a.json, {"ok": True, "status": None, "data": plan}, text)
        return 0

    try:
        status, data = lib.request(base, method, path, query=query, body=body,
                                   timeout=a.timeout)
    except lib.ServiceUnreachable as err:
        _emit(a.json, {"ok": False, "status": None, "error": "service_unreachable",
                       "message": str(err)},
              f"error: {err}\nStart it from the scheduler project: ./start.sh start", err=True)
        return 3
    except lib.ApiError as err:
        conflicts = err.body.get("conflicts") or []
        text = f"error: {err}"
        if conflicts:
            text += "\nconflicting schedules:\n" + lib.format_list(conflicts)
        _emit(a.json, {"ok": False, "status": err.status, "error": err.error,
                       "message": err.message, "conflicts": conflicts}, text, err=True)
        return 4 if err.status >= 500 else 1

    _emit(a.json, {"ok": True, "status": status, "data": data}, render(a.command, data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
