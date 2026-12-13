#!/usr/bin/env python3
"""Reconcile voice-memo recordings against existing transcripts into a task list.

Reads the JSON lines emitted by `python3 -m voice_memo list --json` on stdin
(or `--recordings-json <file>`), reconciles them against the transcripts
folder, and writes the batch task list as JSON to stdout.

This step is read-only and deterministic: same recordings + same transcripts
folder -> same task list. Test it by feeding fixtures.

Usage:
    PYTHONPATH=scripts python3 batch_plan.py \
        --transcripts-dir <vault>/raw/transcripts \
        [--recordings-json recordings.jsonl] \
        [--language English] [--skip-existing] \
        [--json-out tasks.json]

Input (one JSON object per line, from `voice_memo list --json`):
    {"title": "...", "path": "...", "recording_time": "<iso8601|null>",
     "duration_seconds": 123|null, "file_size_bytes": 456|null}

Output document:
{
  "generated_at": "<iso8601 utc>",
  "transcripts_dir": "...",
  "language": "English",
  "tasks": [
    {"status": "pending", "title": "...", "path": "...",
     "recording_time": "<iso8601|null>", "duration_seconds": ...,
     "file_size_bytes": ...,
     "output_path": ".../<recording-date> <sanitized title>.md",
     "language": "English"},
    {"status": "already-transcribed", "title": "..."},
    {"status": "duplicate-in-run", "title": "..."}
  ],
  "summary": {"pending": 2, "already_transcribed": 3, "duplicate_in_run": 1,
              "stopped_early": false, "failures": 0}
}

Statuses (fixed vocabulary):
    pending              needs transcription, pass 2 will process it
    already-transcribed  a transcript exists for this title
    duplicate-in-run     same sanitized title seen earlier in this run
    stopped-early        mark on the first already-transcribed item that
                         stopped the walk (without --skip-existing)

Exit codes: 0 = plan built (pending may be 0); 2 = bad input.
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

DATE_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2} ")


def sanitize_title(title: str) -> str:
    """Make a title safe as a filename (same rules as batch_transcribe.sh)."""
    sanitized = re.sub(r'[/\\:|?*"]', "-", title)
    sanitized = re.sub(r"\s+", " ", sanitized)
    return sanitized.strip()


def has_transcript(transcripts_dir: Path, sanitized: str) -> bool:
    """True when a "{date} {title}.md" or "{title}.md" exists in transcripts_dir."""
    if not transcripts_dir.is_dir():
        return False
    for f in transcripts_dir.glob("*.md"):
        base = f.name
        if base == f"{sanitized}.md" or base.endswith(f" {sanitized}.md"):
            return True
    return False


def recording_date(recording_time: Optional[str]) -> str:
    """Date prefix for the output filename: the recording's own date.

    Falls back to today only when the recording time is unknown.
    """
    if recording_time:
        try:
            return datetime.fromisoformat(recording_time).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return datetime.now().strftime("%Y-%m-%d")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--transcripts-dir", required=True,
        help="Transcripts folder to reconcile against ({vault}/raw/transcripts)",
    )
    parser.add_argument(
        "--recordings-json", default=None,
        help="JSON-lines file from 'voice_memo list --json' (default: stdin)",
    )
    parser.add_argument("--language", default="English", help="Whisper language")
    parser.add_argument(
        "--skip-existing", action="store_true",
        help="Continue past already-transcribed recordings instead of stopping there",
    )
    parser.add_argument(
        "--json-out", default=None,
        help="Also write the task list JSON to this file",
    )
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    stream = open(args.recordings_json, encoding="utf-8") if args.recordings_json else sys.stdin
    try:
        lines = [ln for ln in stream.read().splitlines() if ln.strip()]
    finally:
        if args.recordings_json:
            stream.close()

    recordings = []
    for ln in lines:
        try:
            recordings.append(json.loads(ln))
        except json.JSONDecodeError as e:
            print(f"Error: invalid JSON line: {e}", file=sys.stderr)
            return 2

    transcripts_dir = Path(args.transcripts_dir)
    tasks = []
    seen = set()
    stopped_early = False

    for rec in recordings:
        title = rec.get("title", "")
        sanitized = sanitize_title(title)

        if has_transcript(transcripts_dir, sanitized):
            tasks.append({"status": "already-transcribed", "title": title})
            if not args.skip_existing:
                stopped_early = True
                break
            continue

        if sanitized in seen:
            tasks.append({"status": "duplicate-in-run", "title": title})
            continue
        seen.add(sanitized)

        recording_time = rec.get("recording_time")
        output_path = str(
            transcripts_dir / f"{recording_date(recording_time)} {sanitized}.md"
        )
        tasks.append({
            "status": "pending",
            "title": title,
            "path": rec.get("path"),
            "recording_time": recording_time,
            "duration_seconds": rec.get("duration_seconds"),
            "file_size_bytes": rec.get("file_size_bytes"),
            "output_path": output_path,
            "language": args.language,
        })

    summary = {
        "pending": sum(1 for t in tasks if t["status"] == "pending"),
        "already_transcribed": sum(1 for t in tasks if t["status"] == "already-transcribed"),
        "duplicate_in_run": sum(1 for t in tasks if t["status"] == "duplicate-in-run"),
        "stopped_early": stopped_early,
        "failures": 0,
    }

    document = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "transcripts_dir": str(transcripts_dir),
        "language": args.language,
        "tasks": tasks,
        "summary": summary,
    }

    out = json.dumps(document, indent=2, ensure_ascii=False)
    print(out)
    if args.json_out:
        Path(args.json_out).write_text(out + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
