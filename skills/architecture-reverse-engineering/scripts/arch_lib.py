#!/usr/bin/env python3
"""
arch_lib — atomic utils for architecture-reverse-engineering (no CLI, no I/O policy).

Each function does one action and raises on error; the scripts (scan_repo.py,
check_diagram.py) decide what to do with the result. Stdlib only.

Groups:
  Signals     load_signals, merge_signals, compile_signals
  Files       glob_matches, file_kind, inventory_reveals, iter_repo_files, is_binary, read_text
  Scanning    redact, scan_text, is_noise, extract_specs
  Documents   template_headings, doc_headings, mermaid_blocks, cited_paths
  Mermaid     lint_mermaid
  Output      project_name, output_path, LEGACY_OUTPUT
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

REQUIRED_KEYS = ("version", "skip_dirs", "skip_files", "file_kinds", "inventory",
                 "categories", "runtime_specs", "secret_key_regex")
TIERS = ("confident", "flag")
SNIPPET_MAX = 160


class SignalsError(ValueError):
    """The signals config is missing, unreadable or has the wrong shape."""


# --------------------------------------------------------------------------- #
# Signals
# --------------------------------------------------------------------------- #

def load_signals(path: Path | str) -> dict:
    """Read and shape-check a signals JSON file; return it as a dict."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SignalsError(f"signals file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SignalsError(f"signals file is not valid JSON: {path}: {exc}") from exc
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise SignalsError(f"signals file {path} lacks keys: {', '.join(missing)}")
    for name, cat in data["categories"].items():
        if "bucket" not in cat:
            raise SignalsError(f"category {name!r} has no bucket")
        if not cat.get("patterns") and not cat.get("flag_patterns"):
            raise SignalsError(f"category {name!r} has neither patterns nor flag_patterns")
    return data


def merge_signals(base: dict, overlay: dict) -> dict:
    """Return base + overlay: lists are appended, categories merged by name.

    An overlay only needs the keys it adds to (e.g. {"categories": {"x": {...}}}).
    Scalars in the overlay (max_file_bytes, secret_key_regex) replace the base value.
    """
    out = json.loads(json.dumps(base))
    for key, value in overlay.items():
        if key in ("version", "description", "rules"):
            continue
        if key == "categories":
            for name, cat in value.items():
                tgt = out["categories"].setdefault(name, {"bucket": cat.get("bucket", "")})
                for k, v in cat.items():
                    if isinstance(v, list):
                        tgt[k] = list(tgt.get(k, [])) + v
                    else:
                        tgt[k] = v
        elif isinstance(value, list):
            out[key] = list(out.get(key, [])) + value
        else:
            out[key] = value
    return out


@dataclass
class Category:
    name: str
    bucket: str
    scopes: tuple[str, ...] | None
    confident: list[re.Pattern]
    flag: list[re.Pattern]


@dataclass
class Compiled:
    skip_dirs: set[str]
    skip_files: list[str]
    max_file_bytes: int
    file_kinds: list[tuple[str, list[str]]]
    inventory: list[tuple[str, str]]
    categories: list[Category]
    noise: list[dict]
    specs: list[dict]
    secret_key: re.Pattern


def compile_signals(signals: dict) -> Compiled:
    """Compile every regex once; raise SignalsError naming the first bad pattern."""
    def rx(pattern: str, where: str, flags: int = re.IGNORECASE) -> re.Pattern:
        try:
            return re.compile(pattern, flags)
        except re.error as exc:
            raise SignalsError(f"bad regex in {where}: {pattern!r}: {exc}") from exc

    cats = []
    for name, cat in signals["categories"].items():
        scopes = tuple(cat["scopes"]) if cat.get("scopes") else None
        cats.append(Category(
            name=name, bucket=cat["bucket"], scopes=scopes,
            confident=[rx(p, f"categories.{name}.patterns") for p in cat.get("patterns", [])],
            flag=[rx(p, f"categories.{name}.flag_patterns") for p in cat.get("flag_patterns", [])],
        ))
    noise = []
    for i, entry in enumerate(signals.get("known_noise", [])):
        noise.append({
            "path": entry.get("path"),
            "match": rx(entry["match"], f"known_noise[{i}]") if entry.get("match") else None,
            "category": entry.get("category"),
        })
    specs = [{"spec": s["spec"], "files": s["files"],
              "regex": rx(s["regex"], f"runtime_specs.{s['spec']}", re.IGNORECASE | re.MULTILINE)}
             for s in signals["runtime_specs"]]
    return Compiled(
        skip_dirs=set(signals["skip_dirs"]),
        skip_files=list(signals["skip_files"]),
        max_file_bytes=int(signals.get("max_file_bytes", 1_000_000)),
        file_kinds=[(k["kind"], k["globs"]) for k in signals["file_kinds"]],
        inventory=[(i["glob"], i["reveals"]) for i in signals["inventory"]],
        categories=cats,
        noise=noise,
        specs=specs,
        secret_key=rx(signals["secret_key_regex"], "secret_key_regex"),
    )


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #

def glob_matches(rel: str, pattern: str) -> bool:
    """Match a repo-relative posix path against a signals glob.

    No '/' in the glob -> match the basename. With '/' -> match the path or any
    sub-path ('helm/*' matches 'helm/values.yaml' and 'deploy/helm/values.yaml').
    """
    if "/" not in pattern:
        return fnmatch.fnmatch(rel.rsplit("/", 1)[-1], pattern)
    return fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(rel, "*/" + pattern)


def file_kind(rel: str, compiled: Compiled) -> str | None:
    """Return the first file kind whose glob matches, or None (file not scanned)."""
    for kind, globs in compiled.file_kinds:
        if any(glob_matches(rel, g) for g in globs):
            return kind
    return None


def inventory_reveals(rel: str, compiled: Compiled) -> str | None:
    """Return what an inventory file reveals, or None if it isn't an inventory file."""
    for glob, reveals in compiled.inventory:
        if glob_matches(rel, glob):
            return reveals
    return None


def iter_repo_files(root: Path, compiled: Compiled) -> Iterator[tuple[str, Path]]:
    """Yield (relative posix path, absolute path) for every file not skipped, sorted."""
    root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in compiled.skip_dirs)
        for name in sorted(filenames):
            if any(fnmatch.fnmatch(name, g) for g in compiled.skip_files):
                continue
            full = Path(dirpath) / name
            if full.is_symlink():
                continue
            rel = full.relative_to(root).as_posix()
            yield rel, full


def is_binary(path: Path) -> bool:
    """True when the first 4 KiB contain a NUL byte."""
    with open(path, "rb") as fh:
        return b"\0" in fh.read(4096)


def read_text(path: Path) -> str:
    """Read a file as UTF-8, replacing undecodable bytes."""
    return path.read_text(encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------- #
# Scanning
# --------------------------------------------------------------------------- #

_ASSIGN = re.compile(r"""^(?P<key>[^:=]*?)(?P<sep>\s*[:=]\s*)(?P<val>.+)$""")
_PLACEHOLDER = re.compile(r"""^["']?(\$\{|\{\{|<|%\(|\$[A-Z_])""")


def redact(line: str, secret_key: re.Pattern) -> str:
    """Hide the value of a `key: value` / `key=value` line whose key looks secret.

    'db.password: hunter2' -> 'db.password: <redacted>'; placeholders such as
    '${DB_PASSWORD}' are kept. The result is trimmed to SNIPPET_MAX characters.
    """
    text = line.strip()
    m = _ASSIGN.match(text)
    if m and secret_key.search(m.group("key")) and not _PLACEHOLDER.match(m.group("val").strip()):
        text = f"{m.group('key')}{m.group('sep')}<redacted>"
    if len(text) > SNIPPET_MAX:
        text = text[:SNIPPET_MAX - 1] + "…"
    return text


def is_noise(rel: str, category: str, matched: str, compiled: Compiled) -> bool:
    """True when a known_noise entry drops this hit (every condition it gives holds)."""
    for entry in compiled.noise:
        if entry["category"] and entry["category"] != category:
            continue
        if entry["path"] and not glob_matches(rel, entry["path"]):
            continue
        if entry["match"] and not entry["match"].search(matched):
            continue
        if entry["path"] or entry["match"]:
            return True
    return False


@dataclass
class Hit:
    bucket: str
    category: str
    tier: str
    path: str
    match: str
    lines: list[int] = field(default_factory=list)
    snippet: str = ""


def scan_text(text: str, rel: str, kind: str, compiled: Compiled) -> list[Hit]:
    """Grep one file's text with every category that applies to its kind.

    One Hit per (category, tier, lower-cased match) in the file, with every line
    number; a line that matches a confident pattern is not reported again as flag
    for the same category. Snippets are redacted.
    """
    hits: dict[tuple[str, str, str], Hit] = {}
    lines = text.splitlines()
    for cat in compiled.categories:
        if cat.scopes is not None and kind not in cat.scopes:
            continue
        for lineno, line in enumerate(lines, start=1):
            confident_here = False
            for tier, patterns in (("confident", cat.confident), ("flag", cat.flag)):
                if tier == "flag" and confident_here:
                    break
                for pat in patterns:
                    m = pat.search(line)
                    if not m:
                        continue
                    matched = m.group(0).strip()
                    if is_noise(rel, cat.name, matched, compiled):
                        continue
                    if tier == "confident":
                        confident_here = True
                    key = (cat.name, tier, matched.lower())
                    hit = hits.get(key)
                    if hit is None:
                        hit = hits[key] = Hit(cat.bucket, cat.name, tier, rel, matched,
                                              snippet=redact(line, compiled.secret_key))
                    if lineno not in hit.lines:
                        hit.lines.append(lineno)
    return list(hits.values())


@dataclass
class Spec:
    spec: str
    value: str
    path: str
    line: int


def extract_specs(text: str, rel: str, compiled: Compiled) -> list[Spec]:
    """Return every runtime spec whose extractor applies to this file."""
    out: list[Spec] = []
    seen: set[tuple[str, str]] = set()
    for ex in compiled.specs:
        if not any(glob_matches(rel, g) for g in ex["files"]):
            continue
        for m in ex["regex"].finditer(text):
            groups = [g for g in m.groups() if g] if m.groups() else []
            value = (groups[0] if groups else m.group(0)).strip()
            value = redact(value, compiled.secret_key)
            if (ex["spec"], value) in seen:
                continue
            seen.add((ex["spec"], value))
            out.append(Spec(ex["spec"], value, rel, text.count("\n", 0, m.start()) + 1))
    return out


# --------------------------------------------------------------------------- #
# Documents
# --------------------------------------------------------------------------- #

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_BRACKETS = re.compile(r"\[[^\]]*\]")


def _norm_heading(text: str) -> str:
    """'Runtime specs [optional]' -> 'runtime specs'."""
    return re.sub(r"\s+", " ", _BRACKETS.sub("", text)).strip().lower()


def template_headings(template: str, level: int = 2) -> list[str]:
    """Headings of the given level inside the template's first ````markdown skeleton.

    Headings are normalised (lower case, [bracketed] guidance removed) so the doc
    may fill them with real text.
    """
    out, inside = [], False
    for line in template.splitlines():
        if not inside and line.startswith("````markdown"):
            inside = True
            continue
        if inside and line.startswith("````"):
            break
        if inside:
            m = _HEADING.match(line)
            if m and len(m.group(1)) == level:
                out.append(_norm_heading(m.group(2)))
    return out


def doc_headings(md: str, level: int = 2) -> list[str]:
    """Normalised headings of the given level in a Markdown doc, outside code fences."""
    out, fence = [], False
    for line in md.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        m = _HEADING.match(line)
        if m and len(m.group(1)) == level:
            out.append(_norm_heading(m.group(2)))
    return out


def mermaid_blocks(md: str) -> list[tuple[int, str]]:
    """Return (first line number, body) for every ```mermaid block."""
    out, start, body = [], None, []
    for lineno, line in enumerate(md.splitlines(), start=1):
        stripped = line.strip()
        if start is None and stripped.startswith("```mermaid"):
            start, body = lineno + 1, []
        elif start is not None and stripped.startswith("```"):
            out.append((start, "\n".join(body)))
            start = None
        elif start is not None:
            body.append(line)
    return out


_CODE_SPAN = re.compile(r"`([^`\n]+)`")
_PATHLIKE = re.compile(r"^[\w.@~-][\w./@+-]*$")


_LINE_SUFFIX = re.compile(r":(\d+)(?:-(\d+))?((?:,\d+)*)$")
_VERSION = re.compile(r"^v?\d+(\.\d+)+$")
_LITERAL = re.compile(r"^[A-Za-z0-9][\w.:@/=+-]*[A-Za-z0-9_]$")


def code_spans(md: str) -> list[tuple[int, str]]:
    """Return (line, text) for every `code span` outside ``` fences."""
    out, fence = [], False
    for lineno, line in enumerate(md.splitlines(), start=1):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        out.extend((lineno, m.group(1).strip()) for m in _CODE_SPAN.finditer(line))
    return out


def as_path(token: str) -> str | None:
    """The repo path a code span cites (':12' / ':12-40' dropped), or None if it isn't one."""
    token = _LINE_SUFFIX.sub("", token)
    if not token or "://" in token or token.startswith(("-", "/", "~")):
        return None
    if not _PATHLIKE.match(token) or "*" in token:
        return None
    if "/" in token or re.search(r"\.[A-Za-z][A-Za-z0-9]{0,9}$", token):
        if _VERSION.match(token):                    # a version, not a file
            return None
        return token
    return None


def strip_line(token: str) -> str:
    """'path:12-40' -> 'path'."""
    return _LINE_SUFFIX.sub("", token)


def cited_line(token: str) -> int | None:
    """The highest line a 'path:12', 'path:12-40' or 'path:3,9' citation points at, else None."""
    m = _LINE_SUFFIX.search(token)
    if not m:
        return None
    nums = [int(m.group(1))] + ([int(m.group(2))] if m.group(2) else [])
    nums += [int(n) for n in m.group(3).split(",") if n]
    return max(nums)


def is_literal(token: str) -> bool:
    """True when a code span names a concrete identifier that must exist in the repo.

    Topic, index, table, slot, group, image and env-var names (`orders.created`,
    `customers_connect`, `kafka:29092`, `APP_DB_USER`): no spaces, placeholders,
    globs or option flags, at least one '.', '_', '-' or ':' separator, and not a
    bare version or number.
    """
    if len(token) < 3 or "://" in token or _VERSION.match(token):
        return False
    if not _LITERAL.match(token) or not re.search(r"[._:-]", token):
        return False
    return not re.fullmatch(r"\d+", re.sub(r"[._:-]", "", token))


def cited_paths(md: str) -> list[tuple[int, str]]:
    """Return (line, path) for every `code span` outside fences that looks like a repo path.

    A path has a '/' or ends in a file extension; a trailing ':12' or ':12-40' is
    dropped. URLs, globs, placeholders and option flags are ignored.
    """
    return [(lineno, p) for lineno, span in code_spans(md) if (p := as_path(span))]


def cited_refs(md: str) -> list[tuple[int, str, str | None]]:
    """Return (line, span, path or None) for every code span outside fences.

    `path` is set when the span cites a repo path (see `cited_paths`); otherwise
    the span is a candidate literal (see `is_literal`).
    """
    return [(lineno, span, as_path(span)) for lineno, span in code_spans(md)]


_ENV_FILE = re.compile(r"^\.env(\..+)?$")
_ENV_KEY = re.compile(r"^\s*(?:#\s*)?(?:export\s+)?([A-Za-z_][A-Za-z0-9_.]*)\s*=", re.M)


GENERATED_MARK = "marks components inferred without code"


def repo_corpus(root: Path, compiled: Compiled, exclude: Path | None = None) -> str:
    """Every readable text file of the repo plus every repo path, joined, for literal lookups.

    Files the signals skip stay unread, except `.env*` files, of which only the
    **key names** are kept (never a value): a doc may cite `APP_DB_USER`
    without the gate ever holding a secret. The checked doc (`exclude`) and any
    other document this skill generated (its header carries GENERATED_MARK) are
    left out, so a doc can't vouch for its own names.
    """
    root = root.resolve()
    skip = exclude.resolve() if exclude else None
    parts: list[str] = []
    for rel, full in iter_repo_files(root, compiled):
        parts.append(rel)
        if skip is not None and full.resolve() == skip:
            continue
        try:
            if full.stat().st_size > compiled.max_file_bytes or is_binary(full):
                continue
            text = read_text(full)
        except OSError:
            continue
        if full.suffix == ".md" and GENERATED_MARK in text[:2000]:
            continue
        parts.append(text)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in compiled.skip_dirs]
        for name in filenames:
            full = Path(dirpath) / name
            if not _ENV_FILE.match(name) or full.is_symlink():
                continue
            try:
                parts.extend(_ENV_KEY.findall(read_text(full)))
            except OSError:
                continue
    return "\n".join(parts)


# --------------------------------------------------------------------------- #
# Mermaid
# --------------------------------------------------------------------------- #

# (opener, closer), longest first so '[(' wins over '['.
_SHAPES = [("[(", ")]"), ("([", "])"), ("[[", "]]"), ("((", "))"), ("{{", "}}"),
           ("[/", "/]"), ("[\\", "\\]"), ("[", "]"), ("(", ")"), ("{", "}")]
_NODE_START = re.compile(r"(?:^|(?<=[\s;&>|-]))([A-Za-z_]\w*)(?=[\[({])")
_EDGE_LABEL = re.compile(r'\|"[^"]*"\||\|[^|]*\|')
_KEYWORDS = {"subgraph", "end", "classdef", "class", "style", "linkstyle", "click",
             "direction", "flowchart", "graph"}


@dataclass
class Finding:
    code: str
    line: int
    message: str


def _node_defs(line: str) -> Iterator[tuple[str, str, bool]]:
    """Yield (node id, label, quoted) for each node definition on a flowchart line.

    Edge labels (|...|) are blanked first; scanning resumes after each shape, so
    text inside a label is never read as another node.
    """
    line = _EDGE_LABEL.sub("||", line)
    pos = 0
    while True:
        m = _NODE_START.search(line, pos)
        if not m:
            return
        node_id, rest = m.group(1), line[m.end():]
        pos = m.end()
        if node_id.lower() in _KEYWORDS:
            continue
        for opener, closer in _SHAPES:
            if not rest.startswith(opener):
                continue
            body = rest[len(opener):]
            if body.startswith('"'):
                end_q = body.find('"', 1)
                label = body[1:end_q] if end_q > 0 else body[1:]
                tail = body.find(closer, end_q + 1 if end_q > 0 else 1)
                quoted = True
            else:
                tail = body.find(closer)
                label = body[:tail] if tail >= 0 else body
                quoted = False
            consumed = len(opener) + (tail + len(closer) if tail >= 0 else len(body))
            pos = m.end() + consumed
            yield node_id, label, quoted
            break


INFERRED_CLASS = "inferred"
INFERRED_MARK = "⚠"
# One link: '-->', '---', '-.->', '-.-', '==>', '--o', '--x', with an optional '|label|' after it.
_ARROW = re.compile(r"<?(?:-\.+-|-{2,}|={2,})([>ox]?)(\|L\|)?")
_TEXT_LABEL = re.compile(r"(?<![-.=])(--|-\.|==)\s+[^-.=|>][^|]*?\s+(-->|\.->|==>|---)")
_SHAPE_BODY = re.compile(r"[\[({][^\[\](){}]*[\])}]")


def _edges(line: str) -> list[tuple[str, str, bool, bool]]:
    """Return (from id, to id, directed, labelled) for each link on a flowchart line."""
    line = _EDGE_LABEL.sub("|L|", line)
    line = _TEXT_LABEL.sub(lambda m: f"{m.group(2) if m.group(2) != '.->' else '-.->'}|L|", line)
    line = re.sub(r'"[^"]*"', "", line)
    prev = None
    while prev != line:                            # peel nested shapes: [(x)] -> [] -> ''
        prev, line = line, _SHAPE_BODY.sub("", line)
    line = re.sub(r":::[\w-]+", "", line)
    parts = _ARROW.split(line)
    # split() with 2 groups yields: seg, head, label, seg, head, label, seg ...
    segs, links = parts[0::3], list(zip(parts[1::3], parts[2::3]))
    out = []
    for i, (head, label) in enumerate(links):
        for a in re.findall(r"[A-Za-z_]\w*", segs[i]):
            for b in re.findall(r"[A-Za-z_]\w*", segs[i + 1]):
                out.append((a, b, bool(head), bool(label)))
    return out


def lint_mermaid(text: str, first_line: int = 1) -> list[Finding]:
    """Static checks on a flowchart block; return findings (empty = clean).

    UNBALANCED        'subgraph' and 'end' counts differ
    DUP_ID            one node id defined with two different labels
    UNQUOTED_CHARS    an unquoted label contains ( ) [ ] { } (wrap it in double quotes)
    UNKNOWN_CLASS     'class x name' or ':::name' uses a classDef that isn't defined
    EDGE_TO_SUBGRAPH  a link starts or ends on a subgraph id instead of a node
    UNLABELLED_EDGE   a directed link has no |label| (say what flows)
    UNDIRECTED_EDGE   a '---' link: show containment by nesting, flow with an arrow
    INFERRED_UNMARKED a node styled 'inferred' has no ⚠ in its label
    """
    findings: list[Finding] = []
    opened = closed = 0
    labels: dict[str, tuple[str, int]] = {}
    class_defs: set[str] = set()
    class_uses: list[tuple[str, int]] = []
    inferred: list[tuple[str, int]] = []
    subgraphs = {m.group(1) for m in re.finditer(r"(?mi)^\s*subgraph\s+([A-Za-z_]\w*)", text)}
    for offset, raw in enumerate(text.splitlines()):
        lineno = first_line + offset
        line = raw.split("%%", 1)[0].strip()
        if not line:
            continue
        low = line.lower()
        if re.match(r"^subgraph\b", low):
            opened += 1
            continue
        if low == "end":
            closed += 1
            continue
        m = re.match(r"^classdef\s+([\w,-]+)", low)
        if m:
            class_defs.update(c for c in line.split()[1].split(","))
            continue
        m = re.match(r"^class\s+(\S+)\s+([\w-]+)", line)
        if m:
            class_uses.append((m.group(2), lineno))
            if m.group(2) == INFERRED_CLASS:
                inferred.extend((n, lineno) for n in m.group(1).split(",") if n)
            continue
        if re.match(r"^(style|linkstyle|click|direction|flowchart|graph)\b", low):
            continue
        for node_id, name in re.findall(r"([A-Za-z_]\w*)(?:[\[({][^:]*?)?:::([\w-]+)", line):
            if name == INFERRED_CLASS:
                inferred.append((node_id, lineno))
        for name in re.findall(r":::([\w-]+)", line):
            class_uses.append((name, lineno))
        for a, b, directed, labelled in _edges(line):
            for end in (a, b):
                if end in subgraphs:
                    findings.append(Finding("EDGE_TO_SUBGRAPH", lineno,
                                            f"link {a} -> {b} ends on subgraph {end}; point it at a node"))
            if not directed:
                findings.append(Finding("UNDIRECTED_EDGE", lineno,
                                        f"'---' between {a} and {b}: nest for containment, use an arrow for flow"))
            elif not labelled:
                findings.append(Finding("UNLABELLED_EDGE", lineno,
                                        f"link {a} -> {b} has no |label|: say what flows"))
        for node_id, label, quoted in _node_defs(line):
            if not quoted and re.search(r"[()\[\]{}]", label):
                findings.append(Finding("UNQUOTED_CHARS", lineno,
                                        f"label of {node_id} has brackets; wrap it in double quotes"))
            prev = labels.get(node_id)
            if prev and prev[0] != label:
                findings.append(Finding("DUP_ID", lineno,
                                        f"{node_id} already defined on line {prev[1]} with another label"))
            elif not prev:
                labels[node_id] = (label, lineno)
    if opened != closed:
        findings.append(Finding("UNBALANCED", first_line,
                                f"{opened} subgraph vs {closed} end"))
    for node_id, lineno in inferred:
        label = labels.get(node_id, ("", 0))[0]
        if INFERRED_MARK not in label:
            findings.append(Finding("INFERRED_UNMARKED", lineno,
                                    f"{node_id} is styled {INFERRED_CLASS} but its label has no {INFERRED_MARK}"))
    for name, lineno in class_uses:
        if name not in class_defs:
            findings.append(Finding("UNKNOWN_CLASS", lineno, f"classDef {name!r} is not defined"))
    return findings


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #

VAULT_RAW = Path("vault") / "raw"
LEGACY_OUTPUT = Path("docs") / "architecture" / "component-diagram.md"


def project_name(repo: Path | str) -> str:
    """Return the repo folder's name: `~/code/orders-service/` -> `orders-service`."""
    name = Path(repo).expanduser().resolve().name
    if not name:
        raise ValueError(f"cannot derive a project name from {str(repo)!r}")
    return name


def output_path(repo: Path | str, cwd: Path | str) -> tuple[Path, str]:
    """Return (doc, location) for the generated document.

    `{cwd}/vault/raw/` exists -> (`{cwd}/vault/raw/components/architecture-{name}.md`, "vault")
    otherwise                -> (`{repo}/docs/architecture-{name}.md`, "project")
    """
    repo = Path(repo).expanduser().resolve()
    file_name = f"architecture-{project_name(repo)}.md"
    raw = Path(cwd).expanduser().resolve() / VAULT_RAW
    if raw.is_dir():
        return raw / "components" / file_name, "vault"
    return repo / "docs" / file_name, "project"
