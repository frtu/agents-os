#!/usr/bin/env python3
"""Execute the batch task list produced by batch_plan.py.

Stateless: everything it does comes from the JSON document given with
--tasks (batch_plan.py output). It holds no discovery logic and no state
between runs; a run is reproducible from the same tasks file.

For each pending task it runs:

    transcribe.sh <path> <language> <output_path>

With --dry-run it only logs each task (source, output, language) and exits —
no transcription, no file written.

Usage:
    PYTHONPATH=scripts python3 batch_execute.py --tasks tasks.json [--dry-run]

Statuses per task (stdout, one line each):
    transcribed    transcribe.sh exited 0
    failed         transcribe.sh exited non-zero (logged, batch continues)
    would-run      --dry-run: logged the command, did nothing
    skipped-<x>    non-pending statuses from the plan (already-transcribed, ...)

Exit codes: 0 = no failures; 1 = at least one task failed.
"""

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

TRANSCRIBE_SH = Path(__file__).resolve().parent / "transcribe.sh"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--tasks", required=True,
        help="Task list JSON from batch_plan.py (or a path; '-' reads stdin)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Log what would run per task; transcribe nothing, write nothing",
    )
    parser.add_argument(
        "--transcribe", default=str(TRANSCRIBE_SH),
        help="Transcription command to run per task (default: scripts/transcribe.sh)",
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    if args.tasks == "-":
        document = json.loads(sys.stdin.read())
    else:
        tasks_path = Path(args.tasks)
        if tasks_path.exists() and tasks_path.is_file():
            document = json.loads(tasks_path.read_text(encoding="utf-8"))
        else:
            document = json.loads(args.tasks)

    tasks = document.get("tasks", [])
    dry_run = args.dry_run
    if dry_run:
        print("Dry run: no transcription will run, no file will be written.")

    completed = 0
    failures = 0
    for task in tasks:
        status = task.get("status")
        if status != "pending":
            print(f"skipped-{status}: {task.get('title', '')}")
            continue

        title = task.get("title", "")
        source = task.get("path", "")
        output_path = task.get("output_path", "")
        language = task.get("language", "English")

        if dry_run:
            print(f"[dry-run] would transcribe: {title}")
            print(f"[dry-run]   from: {source}")
            print(f"[dry-run]   to:   {output_path} (language: {language})")
            continue

        print("=" * 64)
        print(title)
        print("=" * 64)
        result = subprocess.run(
            ["bash", args.transcribe, source, language, output_path],
        )
        if result.returncode == 0:
            completed += 1
            print("transcribed")
        else:
            failures += 1
            print(f"Warning: transcription failed for: {title}", file=sys.stderr)
            print("failed")
        print()

    document.setdefault("summary", {})["failures"] = failures
    document.setdefault("summary", {})["executed_at"] = datetime.now(timezone.utc).isoformat()

    if dry_run:
        pending = sum(1 for t in tasks if t.get("status") == "pending")
        print(f"Dry run complete: {pending} pending, no file written.")
        return 0

    print(f"Batch complete: {completed} succeeded, {failures} failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
