#!/usr/bin/env python3
"""Compare two transcripts of the same recording and decide if they differ.

Used by the orchestration flow: when an MPS transcript is suspected corrupted,
the same audio is re-transcribed on CPU and both outputs are compared. If the
two diverge substantially, the MPS result cannot be trusted.

Usage:
    compare_transcripts.py <transcript_a.txt> <transcript_b.txt> [--json]

Exit codes:
    0 - transcripts are SIMILAR (MPS output trustworthy)
    1 - transcripts are DIFFERENT (MPS output suspect)
    2 - usage error / file missing

Method (cheap, deterministic, no LLM):
    1. Length ratio  - word counts wildly different => corruption on one side
    2. Line-level similarity - Bag-of-Words Jaccard on lowercased word sets
       of the whole transcripts, plus fuzzy line containment (difflib) for a
       sequence-aware view. Distinct real transcripts of the same audio share
       most content words; a hallucination loop shares almost nothing.
"""

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

# Word-count ratio threshold: min/max below this => different
LENGTH_RATIO_MIN = 0.5

# Jaccard similarity of whole-transcript word sets above this => similar
JACCARD_SIMILAR = 0.55

# SequenceMatcher ratio on word sequences above this => similar
SEQ_SIMILAR = 0.55

WORD_RE = re.compile(r"[a-zA-Z']{2,}")

# Very common hallucination-loop lines that carry no signal; they are excluded
# so a loop on one side doesn't inflate similarity (loops make outputs look
# different anyway, but this keeps stats honest)
STOPWORDS = {
    "the", "and", "to", "of", "a", "i", "it", "is", "that", "in", "for", "on",
    "you", "so", "we", "they", "this", "but", "with", "as", "at", "be", "are",
    "was", "have", "has", "ok", "okay", "yeah", "thank", "thanks", "bye",
}


def words(text: str) -> list[str]:
    return [w for w in WORD_RE.findall(text.lower()) if w not in STOPWORDS]


def compare(text_a: str, text_b: str) -> dict:
    wa, wb = words(text_a), words(text_b)
    sa, sb = set(wa), set(wb)

    n_a, n_b = len(wa), len(wb)
    length_ratio = min(n_a, n_b) / max(n_a, n_b) if max(n_a, n_b) else 1.0

    union = sa | sb
    jaccard = len(sa & sb) / len(union) if union else 1.0

    sm = difflib.SequenceMatcher(a=wa, b=wb, autojunk=False)
    seq_ratio = sm.ratio()

    # Containment: how much of the smaller transcript's vocab appears in the
    # larger one (a real-vs-hallucinated pair scores low even at equal length)
    if sa and sb:
        containment = len(sa & sb) / min(len(sa), len(sb))
    else:
        containment = 0.0

    similar = (
        length_ratio >= LENGTH_RATIO_MIN
        and (jaccard >= JACCARD_SIMILAR or seq_ratio >= SEQ_SIMILAR)
        and containment >= JACCARD_SIMILAR
    )

    return {
        "similar": similar,
        "word_count_a": n_a,
        "word_count_b": n_b,
        "length_ratio": round(length_ratio, 3),
        "jaccard": round(jaccard, 3),
        "sequence_ratio": round(seq_ratio, 3),
        "containment": round(containment, 3),
        "thresholds": {
            "length_ratio_min": LENGTH_RATIO_MIN,
            "jaccard_similar": JACCARD_SIMILAR,
            "seq_similar": SEQ_SIMILAR,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare two transcripts")
    parser.add_argument("transcript_a", type=str)
    parser.add_argument("transcript_b", type=str)
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    pa, pb = Path(args.transcript_a), Path(args.transcript_b)
    for p in (pa, pb):
        if not p.exists():
            if args.json:
                print(json.dumps({"error": f"file not found: {p}"}))
                return 0
            print(f"Error: file not found: {p}", file=sys.stderr)
            return 2

    result = compare(pa.read_text(errors="replace"), pb.read_text(errors="replace"))

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    verdict = "SIMILAR" if result["similar"] else "DIFFERENT"
    print(f"VERDICT: {verdict}")
    for k in ("word_count_a", "word_count_b", "length_ratio", "jaccard", "sequence_ratio", "containment"):
        print(f"  {k}: {result[k]}")
    return 0 if result["similar"] else 1


if __name__ == "__main__":
    sys.exit(main())
