#!/usr/bin/env python3
"""
run_evals — deterministic eval pass over synthetic conversation fixtures.

Builds a throwaway OpenCode-shaped db (3 sessions) and a Claude-shaped jsonl,
then asserts the digest contract end to end:

  E1  list --count 3 --directory <fixture>  -> exit 0, 3 sessions, ordered newest first
  E2  digest --count 1                      -> exit 0, exactly 1 session, has user_prompts
  E3  digest --count 3                      -> exit 0, 3 sessions, prompts never cross sessions
  E4  digest --session-id <missing>         -> exit 1, status read-error
  E5  digest --count 0                      -> exit 2 (argparse error)

    python3 run_evals.py [--json]

Exit code: 0 = all evals pass, 1 = at least one eval failed.
"""

from __future__ import annotations

import argparse
import io
import json
import sqlite3
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import conversation_digest as orch

SESSIONS = [
    ("ses_a000000000000000000000", "Skill request: widget parser", "/proj/widgets",
     1700000003000,
     [("text", '{"type":"text","text":"Create a widget parser skill"}'),
      ("text", '{"type":"text","text":"Done: widget parser skill created"}')]),
    ("ses_b000000000000000000000", "Fix widget exporter bug", "/proj/widgets",
     1700000002000,
     [("text", '{"type":"text","text":"The exporter drops empty rows"}')]),
    ("ses_c000000000000000000000", "Widget folder refactor", "/proj/widgets",
     1700000001000,
     [("text", '{"type":"text","text":"Split widgets into subfolders"}')]),
]


def make_fixture_db(db_path: Path) -> None:
    """Build the synthetic 3-session OpenCode db."""
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE session (id text PRIMARY KEY, title text, directory text,
                              time_updated integer);
        CREATE TABLE message (id text PRIMARY KEY, session_id text, time_created integer,
                              data text);
        CREATE TABLE part (id text PRIMARY KEY, message_id text, session_id text,
                           time_created integer, data text);
    """)
    for sid, title, directory, ts, parts in SESSIONS:
        conn.execute("INSERT INTO session VALUES (?,?,?,?)", (sid, title, directory, ts))
        for i, (ptype, pdata) in enumerate(parts):
            mid = f"{sid}_m{i}"
            conn.execute("INSERT INTO message VALUES (?,?,?,?)",
                         (mid, sid, ts + i * 1000,
                          json.dumps({"role": "user" if i == 0 else "assistant"})))
            conn.execute("INSERT INTO part VALUES (?,?,?,?,?)",
                         (f"{sid}_p{i}", mid, sid, ts + i * 1000, pdata))
    conn.commit()
    conn.close()


def run(argv: list[str], db_path: Path) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        code = orch.main(argv + ["--db-path", str(db_path)])
    return code, out.getvalue()


def eval_e1(db: Path) -> tuple[bool, str]:
    code, stdout = run(["list", "--count", "3", "--directory", "/proj/widgets"], db)
    sessions = json.loads(stdout)["sessions"]
    ok = (code == 0 and len(sessions) == 3
          and sessions[0]["session_id"] == "ses_a000000000000000000000")
    return ok, f"exit={code} sessions={len(sessions)} first={sessions[0]['session_id'][:8]}"


def eval_e2(db: Path) -> tuple[bool, str]:
    code, stdout = run(["digest", "--count", "1"], db)
    digests = json.loads(stdout)["digests"]
    digest = digests[0]["digest"]
    ok = (code == 0 and len(digests) == 1
          and digest["user_prompts"]
          and digest["user_prompts"][0].startswith("Create a widget parser skill"))
    return ok, f"exit={code} sessions={len(digests)} prompt={digest['user_prompts'][0][:40]!r}"


def eval_e3(db: Path) -> tuple[bool, str]:
    code, stdout = run(["digest", "--count", "3"], db)
    digests = json.loads(stdout)["digests"]
    prompts_per_session = [len(d["digest"]["user_prompts"]) for d in digests]
    all_prompts = [p for d in digests for p in d["digest"]["user_prompts"]]
    no_cross = len(all_prompts) == 3 and len(set(all_prompts)) == 3
    ok = code == 0 and len(digests) == 3 and prompts_per_session == [1, 1, 1] and no_cross
    return ok, f"exit={code} per-session prompts={prompts_per_session}"


def eval_e4(db: Path) -> tuple[bool, str]:
    code, stdout = run(["digest", "--session-id", "ses_missing"], db)
    digests = json.loads(stdout)["digests"]
    ok = code == 1 and digests[0]["status"] == "read-error"
    return ok, f"exit={code} status={digests[0]['status']}"


def eval_e5(db: Path) -> tuple[bool, str]:
    err = io.StringIO()
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            orch.main(["digest", "--count", "0", "--db-path", str(db)])
        return False, "no SystemExit raised"
    except SystemExit as exc:
        ok = exc.code == 2
        return ok, f"SystemExit={exc.code}"


EVALS = [("E1 list-3-sessions", eval_e1), ("E2 digest-default-1", eval_e2),
         ("E3 digest-3-no-cross", eval_e3), ("E4 missing-session", eval_e4),
         ("E5 bad-args-exit-2", eval_e5)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.parse_args(argv)

    results = []
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "fixture.db"
        make_fixture_db(db)
        for name, fn in EVALS:
            ok, detail = fn(db)
            results.append({"eval": name, "pass": ok, "detail": detail})
            print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}", file=sys.stderr)
    passed = sum(1 for r in results if r["pass"])
    if argv and "--json" in argv:
        print(json.dumps({"passed": passed, "total": len(results), "results": results},
                         ensure_ascii=False, indent=2))
    else:
        print(f"evals: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
