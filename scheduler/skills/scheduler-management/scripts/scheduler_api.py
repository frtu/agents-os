#!/usr/bin/env python3
"""
scheduler_api — call any scheduler_client SDK method from the shell; prints JSON.

    python3 scheduler_api.py [--url URL] [--dry-run] <method> [VALUE ...] [key=VALUE ...]

<method> is a SchedulerClient method (list them with --help). Bare values are positional
arguments, key=VALUE are keyword arguments. Each VALUE is parsed as JSON when it can be
(42, true, null, [..], {..}), else taken as a string. Examples:

    scheduler_api.py list status=all
    scheduler_api.py get weekly-report
    scheduler_api.py create name="Weekly report" workflow=ReportWorkflow task_queue=reports \\
        'recurrence={"kind":"weekly","days":["mon","wed"],"at":"09:30"}' timezone=Europe/Paris
    scheduler_api.py update weekly-report name="Weekly report (EU)"
    scheduler_api.py --dry-run soft_delete weekly-report reason=replaced
    scheduler_api.py executions weekly-report limit=10

Output (stdout): {"ok": true, "data": <API JSON>}, or with --dry-run
{"ok": true, "data": {"dry_run": true, "method", "url", "query", "body"}}, or
{"ok": false, "status": <http|null>, "error": <code>, "message": ...[, "conflicts": [...]]}.

The SDK (scheduler_client, in the scheduler repo) is imported from $SCHEDULER_API_SDK_PATH,
else from the repo this skill lives in. Base URL: --url, else $SCHEDULER_API_URL, else
http://localhost:8000 (the SDK's default).

Exit code: 0 = OK, 1 = the API refused (4xx), 2 = bad method/arguments or SDK not found,
3 = service unreachable, 4 = Temporal unavailable or failing (5xx).
"""

from __future__ import annotations

import argparse
import importlib
import inspect
import json
import os
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]  # <repo>/skills/scheduler-management/scripts/


def load_sdk() -> ModuleType:
    """Import scheduler_client from $SCHEDULER_API_SDK_PATH or the repo root."""
    root = Path(os.environ.get("SCHEDULER_API_SDK_PATH") or REPO_ROOT).expanduser()
    if not (root / "scheduler_client" / "__init__.py").is_file():
        raise ImportError(f"scheduler_client not found in {root}: set SCHEDULER_API_SDK_PATH "
                          "to the scheduler repo")
    if str(root) not in sys.path:
        sys.path.append(str(root))
    return importlib.import_module("scheduler_client")


def methods(sdk: ModuleType) -> dict[str, Any]:
    """Public SchedulerClient methods, by name."""
    return {n: f for n, f in inspect.getmembers(sdk.SchedulerClient, inspect.isfunction)
            if not n.startswith("_")}


def parse_value(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def split_args(tokens: list[str]) -> tuple[list[Any], dict[str, Any]]:
    """['x', 'a=1', 'b=hi'] -> (['x'], {'a': 1, 'b': 'hi'})."""
    args, kwargs = [], {}
    for t in tokens:
        key, sep, value = t.partition("=")
        if sep and key.isidentifier():
            kwargs[key] = parse_value(value)
        else:
            args.append(parse_value(t))
    return args, kwargs


def to_json(result: Any) -> Any:
    if isinstance(result, list):
        return [to_json(x) for x in result]
    return getattr(result, "raw", result)  # SDK models keep the API JSON in .raw


def emit(payload: dict[str, Any], code: int = 0) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return code


def fail(code: int, error: str, message: str, **extra: Any) -> int:
    return emit({"ok": False, "status": extra.pop("status", None), "error": error,
                 "message": message, **extra}, code)


def help_text(sdk: ModuleType | None) -> str:
    if sdk is None:
        return __doc__
    lines = [__doc__, "Methods (scheduler_client.SchedulerClient):"]
    for name, fn in methods(sdk).items():
        sig = (str(inspect.signature(fn)).replace("(self, ", "(").replace("(self)", "()")
               .replace("'", ""))
        doc = (inspect.getdoc(fn) or "").split("\n")[0]
        lines.append(f"  {name}{sig}\n      {doc}")
    lines.append("\nRecurrence objects: see scheduler_client.recurrence "
                 "(python3 -m pydoc scheduler_client.recurrence).")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    try:
        sdk, sdk_error = load_sdk(), ""
    except ImportError as err:
        sdk, sdk_error = None, str(err)
    ap = argparse.ArgumentParser(prog="scheduler_api.py", description=help_text(sdk),
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help="service base URL (default: $SCHEDULER_API_URL or :8000)")
    ap.add_argument("-n", "--dry-run", action="store_true", help="print the request, send nothing")
    ap.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout in s (default 15)")
    ap.add_argument("method", help="SchedulerClient method, e.g. list, create, executions")
    ap.add_argument("values", nargs="*", help="VALUE (positional) or key=VALUE (keyword)")
    a = ap.parse_args(argv)
    if sdk is None:
        return fail(2, "sdk_not_found", sdk_error)

    if a.method not in methods(sdk):
        return fail(2, "bad_arguments", f"unknown method {a.method!r}; one of: "
                    + ", ".join(methods(sdk)))
    transport = (sdk.RecordingTransport(dry_run=True) if a.dry_run
                 else sdk.UrllibTransport(timeout=a.timeout))
    client = sdk.SchedulerClient(a.url, transport=transport)
    args, kwargs = split_args(a.values)
    try:
        return emit({"ok": True, "data": to_json(getattr(client, a.method)(*args, **kwargs))})
    except sdk.DryRun as stop:
        req = stop.request
        return emit({"ok": True, "data": {"dry_run": True, "method": req.method, "url": req.url,
                                          "query": req.query, "body": req.body}})
    except (TypeError, ValueError) as err:  # wrong arguments, SDK-side validation
        return fail(2, "bad_arguments", str(err))
    except sdk.ServiceUnreachableError as err:
        return fail(3, err.code, err.message)
    except sdk.SchedulerError as err:
        extra = {"conflicts": to_json(err.conflicts)} if getattr(err, "conflicts", None) else {}
        return fail(4 if (err.status or 0) >= 500 else 1, err.code, err.message,
                    status=err.status, **extra)


if __name__ == "__main__":
    sys.exit(main())
