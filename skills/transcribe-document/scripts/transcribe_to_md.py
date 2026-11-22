#!/usr/bin/env python3
"""
transcribe_to_md — orchestrator: write a full Markdown file next to every PDF or image.

High-level only: discovery, loops, skip/overwrite decisions, choosing when
to call OCR, reporting. All transformations live in `pdf_lib.py` and `image_lib.py`; the Markdown
body format lives in `references/templates/markdown-output.md`.

    transcribe-document.sh <file-or-dir> [...] [options]

Per input, the decision flow is:

Inputs: PDF files, image files (.png .jpg .jpeg .heic .heif .tif .tiff .gif .bmp .webp)
and directories of them.

    path missing, or not a PDF/image/dir  "invalid-input"
    two sources -> same .md (a.pdf+a.png) "skipped-conflict" for all but one (PDF wins,
                                          then name order); rename one or use --suffix
    target exists & not ours ............ skip "skipped-foreign" (unless --force)
    target ours & same source sha256 .... skip "skipped-up-to-date" (unless --force)
  PDF:
    encrypted ........................... try "" then --password / $TRANSCRIBE_DOCUMENT_PASSWORD
                                          -> "locked" if none works
    per page: pypdf layout vs plain ..... keep the richer one
    page text < --min-chars ............. OCR that page (--ocr auto, default)
    --ocr always ........................ OCR every page;  --ocr never: no OCR
  Image (one page, no text layer):
    OCR it (auto and always alike) ...... --ocr never: nothing to extract -> "written-empty"
    write <same-name>.md atomically ..... "written" | "written-empty" (or "dry-run")
    unreadable / corrupt file ........... "error"

Secrets: the password is read from $TRANSCRIBE_DOCUMENT_PASSWORD, optionally pre-filled from
~/.config/transcribe-document/.env by transcribe-document.sh (keys: references/.env.example).
--password is an explicit override for one run. Nothing ever prompts.

Exit code: 0 = all written or skipped
           1 = bad arguments, unreadable template, or an input path is invalid
           2 = at least one file is locked, failed or in conflict (takes precedence over 1)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import image_lib as img
import pdf_lib as lib


# --------------------------------------------------------------------------- #
# Discovery
# --------------------------------------------------------------------------- #

def is_source(p: Path) -> bool:
    """True for a file this tool transcribes: a PDF or a supported image."""
    return p.is_file() and (p.suffix.lower() == ".pdf" or img.is_image(p))


def invalid_inputs(inputs: list[str]) -> list[tuple[str, str]]:
    """Return (input, reason) for each input that is neither a PDF, an image nor a directory."""
    bad = []
    for raw in inputs:
        p = Path(raw).expanduser()
        if not p.exists():
            bad.append((raw, "not found"))
        elif not p.is_dir() and not is_source(p):
            bad.append((raw, "not a PDF, image or directory"))
    return bad


def discover_sources(inputs: list[str], recursive: bool) -> list[Path]:
    """Expand files/dirs into a sorted, de-duplicated list of PDFs and images (hidden files
    skipped). Invalid inputs are ignored here; `invalid_inputs` reports them."""
    found: set[Path] = set()
    for raw in inputs:
        p = Path(raw).expanduser()
        if is_source(p):
            found.add(p.resolve())
        elif p.is_dir():
            it = p.rglob("*") if recursive else p.iterdir()
            for f in it:
                if is_source(f) and not any(part.startswith(".") for part in f.relative_to(p).parts):
                    found.add(f.resolve())
    return sorted(found)


def find_conflicts(sources: list[Path], suffix: str) -> dict[Path, Path]:
    """Map each source that would write the same .md as another one to the source that wins.
    The PDF wins, then the first name in sort order (e.g. a.pdf beats a.png, a.jpg beats a.png)."""
    groups: dict[Path, list[Path]] = {}
    for src in sources:
        groups.setdefault(lib.target_md_path(src, suffix), []).append(src)
    losers: dict[Path, Path] = {}
    for group in groups.values():
        if len(group) > 1:
            winner = min(group, key=lambda f: (f.suffix.lower() != ".pdf", f.name))
            losers.update({f: winner for f in group if f != winner})
    return losers


# --------------------------------------------------------------------------- #
# One source (PDF or image)
# --------------------------------------------------------------------------- #

def decide_skip(src: Path, md: Path, sha: str, force: bool) -> str | None:
    """Return a skip status, or None to process."""
    if force or not md.exists():
        return None
    if not lib.is_generated_by_us(md):
        return "skipped-foreign"
    if lib.is_up_to_date(src, md, sha):
        return "skipped-up-to-date"
    return None


def extract_pages(pdf: Path, reader, args) -> list[lib.PageResult]:
    """Text layer first, then OCR for pages that need it (per --ocr policy)."""
    pages: list[lib.PageResult] = []
    for i, page in enumerate(reader.pages, start=1):
        text, method = lib.extract_page_best(page, prefer=args.prefer)
        pages.append(lib.PageResult(i, lib.clean_text(text, args.squeeze), method))

    if args.ocr == "never":
        return pages
    need = [p.number for p in pages
            if args.ocr == "always" or not lib.has_enough_text(p.text, args.min_chars)]
    if not need:
        return pages

    backend = lib.ocr_backend()
    if backend is None:
        for p in pages:
            if p.number in need:
                p.notes.append("OCR needed but no backend available")
        return pages
    try:
        ocr = lib.ocr_pages(pdf, need, backend, args.languages)
    except Exception as exc:  # keep the text layer result, report the OCR failure
        for p in pages:
            if p.number in need:
                p.notes.append(f"OCR failed: {exc}")
        return pages
    for p in pages:
        if p.number in ocr and lib.count_chars(ocr[p.number]) > lib.count_chars(p.text):
            p.text, p.method = lib.clean_text(ocr[p.number]), f"ocr-{backend}"
    return pages


def extract_image(path: Path, args) -> list[lib.PageResult]:
    """An image is one page with no text layer: OCR it unless --ocr never."""
    page = lib.PageResult(1, "", "none")
    if args.ocr == "never":
        page.notes.append("OCR disabled (--ocr never): an image has no text layer")
        return [page]
    backend = img.ocr_backend()
    if backend is None:
        page.notes.append("OCR needed but no backend available")
        return [page]
    try:
        text = img.ocr_image(path, backend, args.languages)
    except Exception as exc:
        page.notes.append(f"OCR failed: {exc}")
        return [page]
    if lib.count_chars(text):
        page.text, page.method = lib.clean_text(text, args.squeeze), f"ocr-{backend}"
    return [page]


def process_source(src: Path, args, passwords: list[str], template: dict[str, str]) -> dict:
    """Convert one PDF or image. Returns a result record (never raises)."""
    md = lib.target_md_path(src, args.suffix)
    rec = {"source": str(src), "md": str(md), "status": "", "pages": 0, "methods": "", "chars": 0}
    try:
        sha = lib.file_sha256(src)
        skip = decide_skip(src, md, sha, args.force)
        if skip:
            rec["status"] = skip
            return rec
        if img.is_image(src):
            meta = img.image_metadata(src)
            pages = extract_image(src, args)
        else:
            reader = lib.open_pdf(src, passwords)
            meta = {**lib.pdf_metadata(reader), "type": "pdf"}
            pages = extract_pages(src, reader, args)
        rec["pages"] = len(pages)
        rec["methods"] = ",".join(sorted({p.method for p in pages}))
        rec["chars"] = sum(lib.count_chars(p.text) for p in pages)
        notes = sorted({n for p in pages for n in p.notes})
        if notes:
            rec["notes"] = notes
        text = lib.render_markdown(src.name, meta, pages, sha, body=args.body,
                                  template=template)
        if args.dry_run:
            rec["status"] = "dry-run"
        else:
            lib.write_text_atomic(md, text)
            rec["status"] = "written" if rec["chars"] else "written-empty"
    except lib.PdfLockedError:
        rec["status"] = "locked"
    except Exception as exc:
        rec["status"] = "error"
        rec["error"] = f"{type(exc).__name__}: {exc}"
    return rec


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

class _Parser(argparse.ArgumentParser):
    """argparse exits 2 on bad arguments; exit 1 instead, so 2 always means a file failed."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = _Parser(prog="transcribe-document.sh", description=__doc__,
                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="PDF files, image files and/or directories")
    ap.add_argument("-r", "--recursive", action="store_true", help="descend into sub-directories")
    ap.add_argument("-f", "--force", action="store_true",
                    help="overwrite even up-to-date or non-generated .md files")
    ap.add_argument("-n", "--dry-run", action="store_true", help="extract but do not write")
    ap.add_argument("--ocr", choices=["auto", "always", "never"], default="auto",
                    help="auto: OCR PDF pages with too little text, and every image (default)")
    ap.add_argument("--min-chars", type=int, default=20,
                    help="a page with fewer non-space chars counts as 'no text' (default 20)")
    ap.add_argument("--languages", default=None,
                    help='OCR languages, e.g. "en-US,fr-FR,zh-Hans" (Vision) or "eng,fra"')
    ap.add_argument("--prefer", choices=["layout", "plain"], default="layout",
                    help="preferred pypdf mode when both yield text (default layout)")
    ap.add_argument("--body", choices=["fenced", "raw"], default="fenced",
                    help="fenced: page text in ```text blocks (keeps alignment, default)")
    ap.add_argument("--squeeze", action="store_true", help="collapse runs of 3+ spaces")
    ap.add_argument("--suffix", default=".md", help='output suffix (default ".md")')
    ap.add_argument("--template", default=None,
                    help="output template (default references/templates/markdown-output.md)")
    ap.add_argument("--password", action="append", default=[],
                    help="explicit override: password to try on encrypted PDFs (repeatable). "
                         "Normal source: $TRANSCRIBE_DOCUMENT_PASSWORD")
    ap.add_argument("--json", action="store_true", help="print the report as JSON (for agents)")
    ap.add_argument("-q", "--quiet", action="store_true", help="print only the summary")
    return ap.parse_args(argv)


def print_report(results: list[dict], as_json: bool, quiet: bool) -> None:
    counts: dict[str, int] = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    if as_json:
        print(json.dumps({"summary": counts, "results": results}, ensure_ascii=False, indent=2))
        return
    if not quiet:
        for r in results:
            extra = r.get("error") or "; ".join(r.get("notes", []))
            line = f"{r['status']:<20} {r['pages']:>3}p  {r['methods'] or '-':<14} {Path(r['source']).name}"
            print(line + (f"  ({extra})" if extra else ""))
    print("summary: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())) if counts
          else "summary: no PDF or image found")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    passwords = list(args.password)
    if os.environ.get("TRANSCRIBE_DOCUMENT_PASSWORD"):
        passwords.append(os.environ["TRANSCRIBE_DOCUMENT_PASSWORD"])

    try:
        template = lib.load_template(args.template)
    except (OSError, ValueError) as exc:
        print(f"transcribe-document.sh: error: cannot use template: {exc}", file=sys.stderr)
        return 1

    results = [{"source": raw, "md": "", "status": "invalid-input", "pages": 0, "methods": "",
                "chars": 0, "error": reason} for raw, reason in invalid_inputs(args.inputs)]
    sources = discover_sources(args.inputs, args.recursive)
    conflicts = find_conflicts(sources, args.suffix)
    for src in sources:
        if src in conflicts:
            rec = {"source": str(src), "md": str(lib.target_md_path(src, args.suffix)),
                   "status": "skipped-conflict", "pages": 0, "methods": "", "chars": 0,
                   "error": f"same output as {conflicts[src].name}: rename one, or use --suffix"}
        else:
            rec = process_source(src, args, passwords, template)
        results.append(rec)
        if not args.json and not args.quiet:
            print(f"… {rec['status']}: {src.name}", file=sys.stderr)
    print_report(results, args.json, args.quiet)
    if any(r["status"] in ("error", "locked", "skipped-conflict") for r in results):
        return 2
    return 1 if any(r["status"] == "invalid-input" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
