#!/usr/bin/env python3
"""Transcript quality guard: detect Whisper hallucination/corruption patterns.

A transcript is CORRUPTED when the model looped on non-speech audio. Two proven
signals from a real failure (2026-11-10 "1-1-Andy" memo, 11 failed attempts):

1. Repetition loop - the same short line repeats many times ("Let's go." x60,
   "I'm going to eat the rice." x20). Real speech never repeats a full
   sentence-punctuated line more than a few times.

2. Non-content dominance - the transcript is mostly ASR markers (*sad music*,
   *chewing*), interjections ("so", "okay", "thank you"), or near-empty lines,
   while real meetings have long content words (nouns/verbs) in flowing text.

Usage:
    quality_guard.py <transcript.txt> [--json]

Exit codes:
    0 - transcript looks healthy
    1 - transcript looks CORRUPTED (hallucination loop / non-content)
    2 - usage error / file missing

With --json, prints a machine-readable verdict and exits 0 either way.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ASR sound-event markers like *sad music*, [chewing], (silence)
MARKER_RE = re.compile(r"^\s*[\*\[\(][a-z ,_-]+[\*\]\)]\s*$", re.IGNORECASE)

# Lines that carry no topical content
FILLER_RE = re.compile(
    r"^\s*(so|okay|ok|yeah|yep|no|thanks|thank you|bye|um|uh|oh|wow|hello|hi|"
    r"alright|right|let's go|let's go\.|i don't know|i'm not sure|sure|"
    r"and|but|you know)[\s\.\!,]*$",
    re.IGNORECASE,
)

# Words that indicate real content (>= 5 letters, not filler verbs)
CONTENT_WORD_RE = re.compile(r"[a-zA-Z]{5,}")

# A line repeating this many times (case-insensitive, trimmed) is a loop
REPEAT_LOOP_THRESHOLD = 6

# A repetition loop confined to the tail (last TAIL_LOOP_MAX_FRACTION of lines)
# with a healthy body is a "tail loop": real meeting ended, model looped on
# post-meeting noise. Verdict: usable, warn only.
TAIL_LOOP_MAX_FRACTION = 0.25

# Minimum distinct lines for a healthy transcript of any size
MIN_DISTINCT_LINES = 5

# Fraction of lines allowed to be markers/filler before "non-content" verdict
NON_CONTENT_MAX_FRACTION = 0.60

# Minimum average content words per non-filler line (real prose: ~6+)
MIN_AVG_CONTENT_WORDS = 2.0

# Minimum ratio unique-lines/total (loops drive this to ~1/n)
MIN_UNIQUE_RATIO = 0.30


@dataclass
class QualityVerdict:
    """Result of transcript quality analysis."""

    corrupted: bool
    reasons: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(
            {
                "corrupted": self.corrupted,
                "warnings": self.warnings,
                "reasons": self.reasons,
                "stats": self.stats,
            },
            indent=2,
        )


def analyze(text: str) -> QualityVerdict:
    """Analyze raw transcript text for hallucination/corruption patterns."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    stats = {
        "total_lines": len(lines),
        "distinct_lines": len(set(ln.lower() for ln in lines)),
    }

    if not lines:
        return QualityVerdict(
            corrupted=True, reasons=["empty transcript"], stats=stats
        )

    # Signal 1: repetition loop on full lines
    from collections import Counter

    counts = Counter(ln.lower().strip(" .!?,") for ln in lines)
    loop_line, loop_count = counts.most_common(1)[0]
    stats["most_repeated_line"] = loop_line[:60]
    stats["most_repeated_count"] = loop_count

    reasons = []
    warnings = []

    # Distinguish a tail loop (healthy body, loop only in the last fraction of
    # lines - post-meeting noise) from a whole-transcript loop.
    tail_window = max(1, int(len(lines) * TAIL_LOOP_MAX_FRACTION))
    body = lines[:-tail_window] if len(lines) > tail_window * 2 else lines
    tail = lines[-tail_window:] if len(lines) > tail_window * 2 else []

    body_counts = Counter(ln.lower().strip(" .!?,") for ln in body)
    tail_counts = Counter(ln.lower().strip(" .!?,") for ln in tail)

    body_loop_line, body_loop_count = (
        body_counts.most_common(1)[0] if body_counts else ("", 0)
    )
    tail_loop_line, tail_loop_count = (
        tail_counts.most_common(1)[0] if tail_counts else ("", 0)
    )

    stats["most_repeated_line"] = loop_line[:60]
    stats["most_repeated_count"] = loop_count

    body_loop = body_loop_count >= REPEAT_LOOP_THRESHOLD
    tail_only_loop = (
        not body_loop
        and tail_loop_count >= REPEAT_LOOP_THRESHOLD
        and len(tail) > 0
        and body_loop_count < REPEAT_LOOP_THRESHOLD
    )

    if body_loop:
        reasons.append(
            f"repetition loop: {body_loop_count}x '{body_loop_line[:50]}' "
            f"(threshold {REPEAT_LOOP_THRESHOLD})"
        )
    elif tail_only_loop:
        warnings.append(
            f"tail loop (ignorable): {tail_loop_count}x '{tail_loop_line[:50]}' "
            f"confined to last {len(tail)} of {len(lines)} lines - "
            f"post-meeting noise; trim before ingesting"
        )

    # Unique ratio computed on the body (loop-free view)
    unique_ratio = len(body_counts) / len(body) if body else 0.0
    stats["unique_ratio"] = round(unique_ratio, 3)
    if len(body) >= MIN_DISTINCT_LINES and unique_ratio < MIN_UNIQUE_RATIO:
        reasons.append(
            f"unique-line ratio {unique_ratio:.2f} < {MIN_UNIQUE_RATIO} "
            f"({len(body_counts)} distinct of {len(body)})"
        )

    # Signal 2: non-content dominance (on the body)
    marker_lines = sum(1 for ln in body if MARKER_RE.match(ln))
    filler_lines = sum(1 for ln in body if FILLER_RE.match(ln))
    non_content = marker_lines + filler_lines
    non_content_fraction = non_content / len(body) if body else 1.0
    stats["marker_lines"] = marker_lines
    stats["filler_lines"] = filler_lines
    stats["non_content_fraction"] = round(non_content_fraction, 3)

    if non_content_fraction > NON_CONTENT_MAX_FRACTION:
        reasons.append(
            f"non-content dominance: {non_content}/{len(body)} lines "
            f"({non_content_fraction:.0%}) are markers/filler "
            f"(max {NON_CONTENT_MAX_FRACTION:.0%})"
        )

    # Signal 3: content density in the remaining lines
    content_lines = [
        ln for ln in body if not MARKER_RE.match(ln) and not FILLER_RE.match(ln)
    ]
    if content_lines:
        total_content_words = sum(
            len(CONTENT_WORD_RE.findall(ln)) for ln in content_lines
        )
        avg_content_words = total_content_words / len(content_lines)
        stats["avg_content_words"] = round(avg_content_words, 2)
        if avg_content_words < MIN_AVG_CONTENT_WORDS and len(body) >= MIN_DISTINCT_LINES:
            reasons.append(
                f"content density {avg_content_words:.1f} words/line "
                f"< {MIN_AVG_CONTENT_WORDS} (real speech averages ~6)"
            )

    return QualityVerdict(
        corrupted=bool(reasons), reasons=reasons, stats=stats, warnings=warnings
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Transcript quality guard")
    parser.add_argument("transcript", type=str, help="Path to .txt transcript")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    path = Path(args.transcript)
    if not path.exists():
        if args.json:
            print(json.dumps({"error": f"file not found: {path}"}))
            return 0
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 2

    verdict = analyze(path.read_text(encoding="utf-8", errors="replace"))

    if args.json:
        print(verdict.to_json())
        return 0

    for w in verdict.warnings:
        print(f"WARNING: {w}")

    if verdict.corrupted:
        print("VERDICT: CORRUPTED")
        for r in verdict.reasons:
            print(f"  - {r}")
        return 1

    print("VERDICT: OK")
    for k, v in verdict.stats.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
