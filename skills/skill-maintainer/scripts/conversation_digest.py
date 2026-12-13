#!/usr/bin/env python3
"""
conversation_digest — orchestrator: discover sessions, read them, print digests.

Two uses:
  list    show the most recent sessions (both backends), newest first
  digest  read one or more recent sessions and print their digest (JSON)

    python3 conversation_digest.py list [--count N] [--directory DIR] [--json]
    python3 conversation_digest.py digest [--count N] [--directory DIR]
                                          [--session-id ID ...] [--json]

Exit codes: 0 = OK, 1 = no sessions found / read errors only, 2 = bad arguments.
Statuses per session: read | read-error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import conversation_lib as clib


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list recent sessions (both backends)")
    p_list.add_argument("--count", type=int, default=10,
                        help="how many sessions to show (default: 10)")
    p_list.add_argument("--directory", default=None,
                        help="only sessions whose recorded cwd contains this string")
    p_list.add_argument("--db-path", type=Path, default=None,
                        help="override the OpenCode db path (for tests)")
    p_list.add_argument("--json", action="store_true",
                        help="print the report as JSON (for agents)")

    p_digest = sub.add_parser("digest", help="digest recent or named sessions")
    p_digest.add_argument("--count", type=int, default=1,
                          help="how many recent sessions to digest (default: 1)")
    p_digest.add_argument("--directory", default=None,
                          help="only sessions whose recorded cwd contains this string")
    p_digest.add_argument("--session-id", action="append", default=[],
                          help="digest this session id instead of the most recent "
                               "(repeatable)")
    p_digest.add_argument("--db-path", type=Path, default=None,
                          help="override the OpenCode db path (for tests)")
    p_digest.add_argument("--json", action="store_true",
                          help="print the report as JSON (for agents)")

    args = ap.parse_args(argv)
    if args.command == "list" and args.count < 1:
        ap.error("--count must be >= 1")
    if args.command == "digest" and args.count < 1 and not args.session_id:
        ap.error("--count must be >= 1 (or pass --session-id)")
    return args


def list_sessions(count: int, directory: str | None,
                  db_path: Path | None = None) -> tuple[list[dict], int]:
    """List recent sessions. Returns (entries, exit_code)."""
    entries = clib.latest_session(count, directory, db_path=db_path)
    return entries, 0 if entries else 1


def digest_sessions(args) -> tuple[list[dict], int]:
    """Digest the requested sessions. Returns (digests, exit_code)."""
    targets: list[dict] = []
    if args.session_id:
        for session_id in args.session_id:
            backend = "claude" if not session_id.startswith("ses_") else "opencode"
            targets.append({"session_id": session_id, "backend": backend})
    else:
        targets = clib.latest_session(args.count, args.directory, db_path=args.db_path)
        if not targets:
            return [], 1
    results = []
    for target in targets:
        try:
            if target["backend"] == "claude":
                events = clib.read_claude_session(target["session_id"])
            else:
                events = clib.read_opencode_session(target["session_id"],
                                                    db_path=args.db_path)
            results.append({"session": target, "status": "read",
                            "digest": clib.build_digest(events, target)})
        except clib.ConversationReadError as exc:
            results.append({"session": target, "status": "read-error",
                            "error": str(exc)})
    code = 0 if results and all(r["status"] == "read" for r in results) else 1
    return results, code


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    output_json = getattr(args, "json", False)
    if args.command == "list":
        entries, code = list_sessions(args.count, args.directory,
                                      db_path=getattr(args, "db_path", None))
        print(json.dumps({"sessions": entries}, ensure_ascii=False, indent=2))
        return code

    results, code = digest_sessions(args)
    print(json.dumps({"digests": results}, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
