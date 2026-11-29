#!/usr/bin/env python3
"""
Wrap overlong markdown lines to a maximum display width.

Only lines that exceed the width (or that split a link across two lines) are rewrapped;
the rest of the file is left byte-for-byte untouched. Wrapping carries the overflow into
the following lines of the same paragraph and stops as soon as the remaining original
lines fit again, so diffs stay small.

Width is the *rendered* width:
  - [[path/to/page|Name]]  counts as "Name" (the path is not counted)
  - [[page]]               counts as "page"
  - [text](url)            counts as "text"
  - wide/fullwidth chars   count as 2

Links ([[...]], [text](url)) and inline code (`...`) are atomic: a line is never broken
inside them. A link already split across two lines ([[name with\\n line break]]) is
rejoined and placed wholly on the line before or after, wherever it fits.

Rewrapped: paragraphs, list items (continuation indent preserved), blockquotes (prefix
repeated), and folded YAML block scalars in frontmatter (`key: >`, e.g. a skill
`description`). Never touched: fenced code, tables, headings, HTML lines, link reference
definitions, horizontal rules, math blocks, indented code, other frontmatter values.
Hard line breaks (two trailing spaces or a trailing backslash) are kept.

`raw/` and `docs/` directories are skipped (immutable sources / vault rules), unless
--include-skipped is passed.
"""

import re
import sys
import unicodedata
from pathlib import Path

SKIP_DIRS = {'raw', 'docs'}  # never reformat sources or vault rules
DEFAULT_WIDTH = 100

# Atomic spans: wikilinks / embeds, markdown links / images, inline code
PROTECTED = re.compile(r'!?\[\[.*?\]\]|!?\[[^\]\n]*\]\([^)\n]*\)|(`+)(?:(?!\1).)+?\1')
WIKI = re.compile(r'!?\[\[(.*?)\]\]')
MDLINK = re.compile(r'!?\[([^\]\n]*)\]\([^)\n]*\)')

FENCE = re.compile(r'^\s*(```|~~~)')
LIST = re.compile(r'^(\s*)([-*+]|\d+[.)])(\s+)(\[[ xX]\]\s+)?')
QUOTE = re.compile(r'^(\s*(?:>\s?)+)')
HEADING = re.compile(r'^\s{0,3}#{1,6}(\s|$)')
REFDEF = re.compile(r'^\s{0,3}\[[^\]]+\]:\s')
HR = re.compile(r'^\s{0,3}([-*_])(\s*\1){2,}\s*$')
FOLDED_KEY = re.compile(r'^(\s*)[\w.-]+:\s*>[-+]?\s*$')
FM_KEY = re.compile(r'^([\w.-]+):')


# ── width ────────────────────────────────────────────────────────────────────

def display_width(s: str) -> int:
    """Visual width of a string, counting wide/fullwidth chars as 2."""
    return sum(2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1 for ch in s)


def rendered(s: str) -> str:
    """Text as a reader sees it: link targets/paths dropped, link names kept."""
    s = WIKI.sub(lambda m: re.split(r'\\?\|', m.group(1), maxsplit=1)[-1], s)
    return MDLINK.sub(lambda m: m.group(1), s)


def text_width(s: str) -> int:
    return display_width(rendered(s))


# ── tokenizing ───────────────────────────────────────────────────────────────

def split_words(text: str) -> list[tuple[str, int, int]]:
    """Split on spaces, never inside a protected span. Returns (word, start, end)."""
    spans = [(m.start(), m.end()) for m in PROTECTED.finditer(text)]
    words, start, i, si, n = [], None, 0, 0, len(text)
    while i < n:
        if si < len(spans) and i == spans[si][0]:
            if start is None:
                start = i
            i = spans[si][1]
            si += 1
            continue
        if text[i] == ' ':
            if start is not None:
                words.append((text[start:i], start, i))
                start = None
        elif start is None:
            start = i
        i += 1
    if start is not None:
        words.append((text[start:n], start, n))
    return words


# ── block wrapping ───────────────────────────────────────────────────────────

def _hard_break(content: str) -> tuple[str, str]:
    """Split a trailing hard-break marker off a line's content."""
    if content.endswith('\\'):
        return content[:-1].rstrip(), '\\'
    if content.endswith('  ') and content.strip():
        return content.rstrip(), '  '
    return content.rstrip(), ''


def _line_parts(line: str, plain: bool, is_first: bool) -> tuple[str, str]:
    """(prefix, content) of one line of a block."""
    if plain:
        stripped = line.lstrip(' ')
        return line[:len(line) - len(stripped)], stripped
    q = QUOTE.match(line)
    qp = q.group(1) if q else ''
    rest = line[len(qp):]
    if is_first:
        m = LIST.match(rest)
        if m:
            return qp + m.group(0), rest[m.end():]
    stripped = rest.lstrip(' ')
    return qp + rest[:len(rest) - len(stripped)], stripped


def _wrap_segment(raw, prefixes, contents, marker, cont_prefix, width):
    """Rewrap one hard-break segment. Returns new lines (unchanged if nothing to do)."""
    originals = [p + c for p, c in zip(prefixes, contents)]
    joined, starts, pos = [], [], 0
    for c in contents:
        starts.append(pos)
        joined.append(c)
        pos += len(c) + 1
    text = ' '.join(joined)
    words = split_words(text)

    def line_of(offset):
        k = 0
        while k + 1 < len(starts) and starts[k + 1] <= offset:
            k += 1
        return k

    word_line = [line_of(s) for _, s, _ in words]
    crossing = {line_of(s) for _, s, e in words if line_of(s) != line_of(max(e - 1, s))}
    last = len(contents) - 1
    tail = marker  # hard-break marker stays on the segment's last line

    def too_wide(k):
        return text_width(originals[k] + (tail if k == last else '')) > width

    bad = [k for k in range(len(contents)) if too_wide(k) or k in crossing]
    if not bad:
        return list(raw)
    f = bad[0]
    out = list(raw[:f])
    # first word belonging to line f
    w = next((i for i, wl in enumerate(word_line) if wl >= f), len(words))
    # word index -> original line, when that word starts the line cleanly
    line_start = {}
    for k in range(f + 1, len(contents)):
        idx = next((i for i, wl in enumerate(word_line) if wl >= k), None)
        if idx is not None and word_line[idx] == k and words[idx][1] == starts[k]:
            line_start[idx] = k

    def rest_ok(k):
        return all(j not in bad for j in range(k, len(contents)))

    prefix = prefixes[f]
    while w < len(words):
        if w in line_start and rest_ok(line_start[w]):
            out.extend(raw[line_start[w]:])
            return out
        line_words = [words[w][0]]
        merged = w in line_start  # carry has reached the start of an original line
        w += 1
        stop = False
        while w < len(words):
            if w in line_start and merged and rest_ok(line_start[w]):
                stop = True  # carry absorbed one original line; hand back the rest as is
                break
            cand = prefix + ' '.join(line_words + [words[w][0]])
            extra = tail if w == len(words) - 1 else ''
            if text_width(cand + extra) > width:
                break
            line_words.append(words[w][0])
            merged = merged or w in line_start
            w += 1
        out.append(prefix + ' '.join(line_words))
        prefix = cont_prefix
        if stop:
            out.extend(raw[line_start[w]:])
            return out
    if out:
        out[-1] += tail
    return out


def wrap_block(block: list[str], width: int, plain: bool = False) -> list[str]:
    """Rewrap a paragraph / list item / quote / folded-scalar block."""
    parts = [_line_parts(l, plain, i == 0) for i, l in enumerate(block)]
    if len(block) > 1:
        cont_prefix = parts[1][0]
    else:
        first = parts[0][0]
        q = QUOTE.match(first) if not plain else None
        qp = q.group(1) if q else ''
        cont_prefix = qp + ' ' * display_width(first[len(qp):])
        if not plain and not LIST.match(block[0][len(qp):]):
            cont_prefix = first
    out, seg_r, seg_p, seg_c = [], [], [], []
    for line, (prefix, content) in zip(block, parts):
        content, marker = _hard_break(content)
        seg_r.append(line)
        seg_p.append(prefix)
        seg_c.append(content)
        if marker:
            out.extend(_wrap_segment(seg_r, seg_p, seg_c, marker, cont_prefix, width))
            seg_r, seg_p, seg_c = [], [], []
    if seg_c:
        out.extend(_wrap_segment(seg_r, seg_p, seg_c, '', cont_prefix, width))
    return out


# ── line classification ─────────────────────────────────────────────────────

def _is_special(line: str) -> bool:
    s = line.strip()
    return (not s or HEADING.match(line) is not None or s.startswith('|')
            or s.startswith('<') or REFDEF.match(line) is not None
            or HR.match(line) is not None or s.startswith('$$')
            or FENCE.match(line) is not None)


def _quote_prefix(line: str) -> str:
    q = QUOTE.match(line)
    return q.group(1).replace(' ', '') if q else ''


def _starts_item(line: str) -> bool:
    return LIST.match(line[len(QUOTE.match(line).group(1)) if QUOTE.match(line) else 0:]) is not None


def _is_continuation(nxt: str, first: str) -> bool:
    if _is_special(nxt) or _starts_item(nxt):
        return False
    return _quote_prefix(nxt) == _quote_prefix(first)


# ── frontmatter ──────────────────────────────────────────────────────────────

def _wrap_frontmatter(fm: list[str], width: int, warnings: list[str]) -> list[str]:
    out, i, seen = [], 0, {}
    while i < len(fm):
        line = fm[i]
        key = FM_KEY.match(line)
        if key:
            if key.group(1) in seen:
                warnings.append(f"frontmatter: duplicate key '{key.group(1)}' "
                                f"(lines {seen[key.group(1)] + 2} and {i + 2})")
            seen.setdefault(key.group(1), i)
        m = FOLDED_KEY.match(line)
        if not m:
            if display_width(line) > width:
                warnings.append(f"frontmatter: line {i + 2} is {display_width(line)} wide "
                                f"and not a folded scalar (`key: >`) — not wrapped")
            out.append(line)
            i += 1
            continue
        out.append(line)
        i += 1
        key_indent = len(m.group(1))
        while i < len(fm):
            if not fm[i].strip():
                out.append(fm[i])
                i += 1
                continue
            indent = len(fm[i]) - len(fm[i].lstrip(' '))
            if indent <= key_indent:
                break
            j = i + 1
            while (j < len(fm) and fm[j].strip()
                   and len(fm[j]) - len(fm[j].lstrip(' ')) == indent):
                j += 1
            out.extend(wrap_block(fm[i:j], width, plain=True))
            i = j
    return out


# ── file level ───────────────────────────────────────────────────────────────

def wrap_text(text: str, width: int = DEFAULT_WIDTH) -> tuple[str, list[int], list[str]]:
    """Return (new_text, 1-based start lines of changed blocks, warnings)."""
    lines = text.split('\n')
    out, changed, warnings, i, n = [], [], [], 0, len(lines)
    if lines and lines[0].strip() == '---':
        end = next((k for k in range(1, n) if lines[k].strip() in ('---', '...')), None)
        if end is not None:
            fm = lines[1:end]
            new_fm = _wrap_frontmatter(fm, width, warnings)
            if new_fm != fm:
                changed.append(1)
            out = [lines[0]] + new_fm + [lines[end]]
            i = end + 1
    fence = None
    while i < n:
        line = lines[i]
        m = FENCE.match(line)
        if fence:
            out.append(line)
            if m and m.group(1) == fence:
                fence = None
            i += 1
            continue
        if m:
            fence = m.group(1)
            out.append(line)
            i += 1
            continue
        indent = len(line) - len(line.lstrip(' '))
        if _is_special(line) or (indent >= 4 and not _starts_item(line)):
            out.append(line)
            i += 1
            continue
        j = i + 1
        while j < n and _is_continuation(lines[j], line):
            j += 1
        block = lines[i:j]
        new = wrap_block(block, width)
        if new != block:
            changed.append(i + 1)
        out.extend(new)
        i = j
    return '\n'.join(out), changed, warnings


def process_file(path: Path, width: int, dry_run: bool):
    try:
        text = path.read_text(encoding='utf-8')
    except Exception as e:  # noqa: BLE001
        print(f"  Error reading {path}: {e}", file=sys.stderr)
        return [], []
    new, changed, warnings = wrap_text(text, width)
    if changed and not dry_run:
        path.write_text(new, encoding='utf-8')
    return changed, warnings


def main():
    import argparse

    parser = argparse.ArgumentParser(description='Wrap overlong markdown lines to a max rendered width')
    parser.add_argument('path', nargs='?', default='.', help='Directory or file to process')
    parser.add_argument('--width', '-w', type=int, default=DEFAULT_WIDTH,
                        help=f'Max rendered line width (default {DEFAULT_WIDTH})')
    parser.add_argument('--dry-run', '-n', action='store_true', help='Show changes without modifying files')
    parser.add_argument('--verbose', '-v', action='store_true', help='Show each rewrapped block')
    parser.add_argument('--include-skipped', action='store_true',
                        help=f'Also process {sorted(SKIP_DIRS)} directories')
    args = parser.parse_args()

    path = Path(args.path)
    if not path.exists():
        print(f"Error: {path} does not exist", file=sys.stderr)
        sys.exit(1)
    files = [path] if path.is_file() else sorted(path.rglob('*.md'))
    total_blocks = files_changed = 0
    for f in files:
        rel = f.resolve().parts if path.is_file() else f.relative_to(path).parts[:-1]
        if not args.include_skipped and SKIP_DIRS & set(rel):
            continue
        changed, warnings = process_file(f, args.width, args.dry_run)
        if changed or warnings:
            print(f"\n{f}:")
        for w in warnings:
            print(f"  warning: {w}")
        if changed:
            files_changed += 1
            total_blocks += len(changed)
            if args.verbose:
                for ln in changed:
                    print(f"  L{ln}: rewrapped block")
    action = 'Would rewrap' if args.dry_run else 'Rewrapped'
    print(f"\n{action} {total_blocks} block(s) in {files_changed} file(s) at width {args.width}")
    if args.dry_run and total_blocks:
        print("Run without --dry-run to apply changes")


if __name__ == '__main__':
    main()
