#!/usr/bin/env python3
"""
shorten_wikilinks — rewrite long path-style wikilinks to the short slug form.

Obsidian sometimes rewrites links to the full vault path, e.g.
    [[Workspaces/x/vault/wiki/concepts/yyy|YYY]]            ->  [[yyy|YYY]]
    [[a/b/slug\\|Alias]]                                    ->  [[slug\\|Alias]]
    [[a/b/slug#Heading|Alias]]                              ->  [[slug#Heading|Alias]]
    [[a/b/slug.md]]                                         ->  [[slug]]
    ![[a/b/slug]]                                           ->  ![[slug]]

A link is shortened only when its basename is unambiguous: at most one `<slug>.md`
exists across the scanned path and every `--vault` root. Links to non-note files
(images, PDFs, …), links inside fenced code blocks or inline code, and files under
a `raw/` directory (immutable sources) or a `docs/` directory (vault rules) are never touched.

    python3 shorten_wikilinks.py <file-or-dir> [--vault DIR]... [--dry-run] [--verbose]

Per-link status (shown with --verbose):
    shortened  the link was (or, with --dry-run, would be) rewritten
    ambiguous  several `<slug>.md` files exist; left as is

Exit code: 0 = OK (even when links are left as ambiguous), 2 = bad arguments.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

# [[target(#anchor)?(\|  or  |)alias?]] with an optional leading ! for embeds.
WIKILINK = re.compile(
    r"(?P<bang>!?)\[\[(?P<target>[^\]|#\\]+)(?P<anchor>#[^\]|\\]*)?(?P<rest>(?:\\?\|[^\]]*)?)\]\]"
)
FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"`[^`\n]*`")
SKIP_DIRS = {"raw", "docs", ".git", ".obsidian", "node_modules"}


# --------------------------------------------------------------------------- #
# Utils
# --------------------------------------------------------------------------- #

def slug_counts(roots: list[Path]) -> dict[str, int]:
    """Return {slug: number of distinct `<slug>.md` files} across all roots."""
    seen: dict[str, set[Path]] = {}
    for root in roots:
        files = [root] if root.is_file() else root.rglob("*.md")
        for f in files:
            if f.suffix == ".md":
                seen.setdefault(f.stem, set()).add(f.resolve())
    return {k: len(v) for k, v in seen.items()}


def short_target(target: str) -> str | None:
    """Return the short slug for a path-style note target, or None if not shortenable.

    `a/b/slug` -> `slug`; `a/b/slug.md` -> `slug`; `slug` -> None; `a/img.png` -> None.
    """
    target = target.strip()
    has_path = "/" in target
    base = target.rsplit("/", 1)[-1]
    if base.endswith(".md"):
        base = base[:-3]
    elif "." in base and not has_path:
        return None
    elif "." in base and re.search(r"\.[A-Za-z0-9]{2,5}$", base):
        return None  # image, pdf, canvas, …: not a note
    if not base or (not has_path and base == target):
        return None
    return base


def shorten_line(line: str, counts: dict[str, int]) -> tuple[str, list[tuple[str, str]]]:
    """Shorten every eligible wikilink in one line (inline code protected).

    Returns (new_line, [(status, original_link), ...]).
    """
    events: list[tuple[str, str]] = []
    protected = [(m.start(), m.end()) for m in INLINE_CODE.finditer(line)]

    def repl(m: re.Match) -> str:
        if any(s <= m.start() < e for s, e in protected):
            return m.group(0)
        slug = short_target(m.group("target"))
        if slug is None:
            return m.group(0)
        if counts.get(slug, 0) > 1:
            events.append(("ambiguous", m.group(0)))
            return m.group(0)
        events.append(("shortened", m.group(0)))
        return f"{m.group('bang')}[[{slug}{m.group('anchor') or ''}{m.group('rest')}]]"

    return WIKILINK.sub(repl, line), events


def shorten_text(text: str, counts: dict[str, int]) -> tuple[str, list[tuple[int, str, str]]]:
    """Shorten links in a markdown document, skipping fenced code blocks.

    Returns (new_text, [(line_number, status, original_link), ...]).
    """
    out, events, in_fence = [], [], False
    for n, line in enumerate(text.split("\n"), 1):
        if FENCE.match(line):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence or "[[" not in line:
            out.append(line)
            continue
        new, ev = shorten_line(line, counts)
        out.append(new)
        events += [(n, s, link) for s, link in ev]
    return "\n".join(out), events


def write_atomic(path: Path, text: str) -> None:
    """Write text to path via a temp file in the same folder + rename."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".shorten-", suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def discover(path: Path) -> list[Path]:
    """Return markdown files under path, excluding raw/ (sources), docs/ (vault rules) and tool folders."""
    if path.is_file():
        return [] if SKIP_DIRS & set(path.parts) else [path]
    return sorted(p for p in path.rglob("*.md") if not SKIP_DIRS & set(p.relative_to(path).parts))


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", default=".", help="file or directory to fix (default: .)")
    ap.add_argument("--vault", action="append", default=[], metavar="DIR",
                    help="extra root checked for slug collisions (repeatable), e.g. a "
                         "dependent vault's wiki; the scanned path is always included")
    ap.add_argument("-n", "--dry-run", action="store_true", help="report, write nothing")
    ap.add_argument("-v", "--verbose", action="store_true", help="show each link and its status")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    path = Path(args.path)
    if not path.exists():
        print(f"error: {path} does not exist", file=sys.stderr)
        return 2
    roots = [path] + [Path(v) for v in args.vault]
    counts = slug_counts(roots)

    shortened = ambiguous = files_changed = 0
    for f in discover(path):
        try:
            text = f.read_text(encoding="utf-8")
        except OSError as e:
            print(f"  error reading {f}: {e}", file=sys.stderr)
            continue
        new, events = shorten_text(text, counts)
        if not events:
            continue
        s = sum(1 for _, st, _ in events if st == "shortened")
        a = len(events) - s
        shortened, ambiguous = shortened + s, ambiguous + a
        if new != text:
            files_changed += 1
            if not args.dry_run:
                write_atomic(f, new)
        print(f"{f}: {s} shortened" + (f", {a} ambiguous" if a else ""))
        if args.verbose:
            for n, st, link in events:
                print(f"  L{n} {st}: {link}")

    action = "Would shorten" if args.dry_run else "Shortened"
    print(f"\n{action} {shortened} link(s) in {files_changed} file(s); {ambiguous} ambiguous left as is")
    return 0


if __name__ == "__main__":
    sys.exit(main())
