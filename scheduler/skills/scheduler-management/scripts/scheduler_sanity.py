#!/usr/bin/env python3
"""
scheduler_sanity — health check & inventory of the scheduler service; prints JSON.

    python3 scheduler_sanity.py [--url URL] [--timeout S] [--json]
                                [--schedule ID ...] [--recent N] [--upcoming N]
                                [--fail-on FAILED|UNREACHABLE|INACTIVE|ALL]

Runs the checks an operator makes before trusting the service (SKILL.md "Process"
steps 1-3, in one call):

    1. health        — service reachable, Temporal behind it OK
    2. list (all)    — inventory of active + inactive schedules (never soft-deleted)
    3. list_deleted  — soft-deleted schedules that still hold history
    4. executions    — per-schedule recent runs, failures, and next run time

Defaults to a human-readable summary; pass --json for the raw machine view. Exit
code is 0 when everything is sane, 1 when checks fail (with --fail-on), so it can
gate scripts or an agent's "is it healthy?" step:

    scheduler_sanity.py                          # overview of every schedule
    scheduler_sanity.py --schedule weekly-report # deep-dive one schedule
    scheduler_sanity.py --fail-on FAILED         # exit 1 if any run failed

Exit code: 0 = sane, 1 = failed checks, 2 = bad arguments,
3 = service unreachable (service down or Temporal unavailable).
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]  # <repo>/skills/scheduler-management/scripts/
FAILED_STATUSES = ("FAILED", "TIMED_OUT", "TERMINATED")


def load_sdk() -> ModuleType:
    """Import scheduler_client from $SCHEDULER_API_SDK_PATH or the repo root."""
    root = Path(os.environ.get("SCHEDULER_API_SDK_PATH") or REPO_ROOT).expanduser()
    if not (root / "scheduler_client" / "__init__.py").is_file():
        raise ImportError(f"scheduler_client not found in {root}: set SCHEDULER_API_SDK_PATH "
                          "to the scheduler repo")
    if str(root) not in sys.path:
        sys.path.append(str(root))
    return importlib.import_module("scheduler_client")


def check_health(client: Any) -> dict[str, Any]:
    """Check 1 — service and Temporal reachable."""
    data = client.health()
    return {"ok": data.get("status") == "ok", "version": data.get("version")}


def collect_schedules(client: Any) -> dict[str, Any]:
    """Checks 2-3 — inventory of live and soft-deleted schedules."""
    live = client.list(status="all")
    deleted = client.list_deleted()
    return {
        "live": [
            {"id": s.id, "state": s.state, "workflow": s.workflow, "task_queue": s.task_queue,
             "summary": s.summary, "next_run": s.next_run.isoformat() if s.next_run else None,
             "last_run": s.last_run.isoformat() if s.last_run else None}
            for s in live
        ],
        "deleted_count": len(deleted),
        "deleted_ids": [s.id for s in deleted],
    }


def check_schedule(client: Any, schedule_id: str, *, limit: int, upcoming: int) -> dict[str, Any]:
    """Check 4 — one schedule's recent runs, failures and upcoming times."""
    report = client.executions(schedule_id, limit=limit, upcoming=upcoming)
    runs = report.executions
    return {
        "id": report.schedule.id,
        "state": report.schedule.state,
        "recent_runs": [
            {"status": e.status, "started_at": e.started_at.isoformat() if e.started_at else None}
            for e in runs[:limit]
        ],
        "failed": sum(1 for e in runs if e.failed),
        "running": sum(1 for e in runs if e.status == "RUNNING"),
        "next_run": report.next_run.isoformat() if report.next_run else None,
    }


def overview(client: Any, *, limit: int, upcoming: int) -> list[dict[str, Any]]:
    """Check 4 for every live schedule (newest failure info first)."""
    return [check_schedule(client, s.id, limit=limit, upcoming=upcoming)
            for s in sorted(client.list(status="all"), key=lambda x: x.id)]


def evaluate(results: dict[str, Any], *, fail_on: str) -> bool:
    """True when the report meets the --fail-on bar."""
    if not results["health"]["ok"]:
        return False
    if fail_on == "UNREACHABLE":  # service answered: unreachable is the only failure
        return True
    failed_runs = sum(s["failed"] for s in results["schedules"])
    if fail_on == "FAILED" and failed_runs:
        return False
    if fail_on in ("INACTIVE", "ALL") and any(s["state"] != "active"
                                              for s in results["schedules"]):
        return False
    if fail_on == "ALL" and failed_runs:
        return False
    return True


def summarize(results: dict[str, Any]) -> str:
    """One human-readable block per check (the JSON view is the same data)."""
    lines: list[str] = []
    h = results["health"]
    lines.append(f"health: {'OK' if h['ok'] else 'DEGRADED'}"
                 f" (version {h.get('version', '?')}, checked {results['checked_at']})")
    inv = results["inventory"]
    lines.append(f"schedules: {len(inv['live'])} live, {inv['deleted_count']} soft-deleted")
    for s in inv["live"]:
        marker = {"active": "+", "inactive": "!"}.get(s["state"], "?")
        nxt = s["next_run"] or "-"
        lines.append(f"  {marker} {s['id']} [{s['state']}] {s['workflow']}@{s['task_queue']}"
                     f" next={nxt}")
    for s in results["schedules"]:
        tail = f", {s['failed']} failed, {s['running']} running" if (s["failed"] or s["running"]) else ""
        lines.append(f"executions {s['id']}: next={s['next_run'] or '-'}{tail}")
        for run in s["recent_runs"]:
            lines.append(f"    {run['status']:<10} {run['started_at'] or '-'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="scheduler_sanity.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help="service base URL (default: $SCHEDULER_API_URL or :8000)")
    ap.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout in s (default 15)")
    ap.add_argument("--json", action="store_true", help="print the machine-readable report")
    ap.add_argument("--schedule", action="append", default=[],
                    help="deep-dive this schedule id (repeatable); default: every live schedule")
    ap.add_argument("--recent", type=int, default=5,
                    help="recent runs shown per schedule (default 5)")
    ap.add_argument("--upcoming", type=int, default=3,
                    help="upcoming run times per schedule (default 3)")
    ap.add_argument("--fail-on", default=None,
                    choices=["FAILED", "UNREACHABLE", "INACTIVE", "ALL"],
                    help="exit 1 when the report shows this; default: never fail on content")
    a = ap.parse_args(argv)
    try:
        sdk = load_sdk()
    except ImportError as err:
        print(json.dumps({"ok": False, "error": "sdk_not_found", "message": str(err)}))
        return 2

    client = sdk.SchedulerClient(a.url, transport=sdk.UrllibTransport(timeout=a.timeout))
    results: dict[str, Any] = {
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    try:
        results["health"] = check_health(client)
        inv = collect_schedules(client)
        results["inventory"] = inv
        targets = a.schedule or [s["id"] for s in inv["live"]]
        results["schedules"] = [check_schedule(client, t, limit=a.recent, upcoming=a.upcoming)
                                for t in targets]
    except sdk.ServiceUnreachableError as err:
        print(json.dumps({"ok": False, "error": "service_unreachable", "message": err.message}))
        return 3
    except sdk.TemporalUnavailableError as err:
        print(json.dumps({"ok": False, "error": "temporal_unavailable", "message": err.message}))
        return 3
    except sdk.NotFoundError as err:
        print(json.dumps({"ok": False, "error": "not_found", "message": err.message}))
        return 1
    except sdk.SchedulerError as err:
        print(json.dumps({"ok": False, "error": err.code, "message": err.message}))
        return 3

    if a.fail_on is not None:
        results["sane"] = evaluate(results, fail_on=a.fail_on)
    if a.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(summarize(results))
    return 0 if a.fail_on is None or results.get("sane") else 1


if __name__ == "__main__":
    sys.exit(main())
