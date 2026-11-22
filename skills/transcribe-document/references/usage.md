# transcribe-document — usage reference (humans & AI agents)

Writes `<name>.md` next to every `<name>.pdf` or image (`.png .jpg .jpeg .heic .heif .tif .tiff .gif .bmp .webp`), holding the full text of every page. An image is one page, read by OCR.

Formerly `transcribe-pdf` (env vars `TRANSCRIBE_PDF_*`, JSON key `pdf`). `.md` files it wrote are still recognised as ours.

- **Humans** read [Quick start](#quick-start) and [Options](#options).
- **Agents** read [Agent contract](#agent-contract): run with `--json`, then act on `status`.

## Quick start

```bash
S=<skills-dir>/transcribe-document/scripts

$S/transcribe-document.sh ~/Documents/reports             # every PDF and image in the folder
$S/transcribe-document.sh ~/Documents -r                  # … and in sub-folders
$S/transcribe-document.sh a.pdf IMG_1234.HEIC shot.png    # specific files
$S/transcribe-document.sh ~/Documents/reports --dry-run   # what would happen, writes nothing
$S/transcribe-document.sh --test                          # unit tests
```

On the first run, `transcribe-document.sh` creates a private venv (`~/.cache/transcribe-document/venv`) and installs
`scripts/requirements.txt` from binary wheels only, so no compiler is needed. When
`requirements.txt` changes, the next run reinstalls automatically.

Run it again at any time: unchanged files are skipped (`skipped-up-to-date`).

## Options

| Option | Default | Effect |
| --- | --- | --- |
| `-r`, `--recursive` | off | Also process sub-folders (hidden folders are always skipped) |
| `-f`, `--force` | off | Rewrite even if up to date, **and** overwrite `.md` files the tool did not create |
| `-n`, `--dry-run` | off | Extract and report, write nothing |
| `--ocr auto\|always\|never` | `auto` | `auto`: OCR only PDF pages whose text layer has fewer than `--min-chars` characters, and every image. `always`: OCR every PDF page and keep the richer result. `never`: no OCR, so images come out `written-empty` |
| `--min-chars N` | `20` | Below this many non-space characters, a page counts as "no text" |
| `--languages L` | auto-detect | OCR languages: Vision `en-US,fr-FR,zh-Hans`; tesseract `eng,fra,chi_sim` |
| `--prefer layout\|plain` | `layout` | Preferred text mode when both modes find text |
| `--body fenced\|raw` | `fenced` | `fenced` keeps column alignment inside a ```` ```text ```` block. `raw` writes the text as Markdown prose |
| `--squeeze` | off | Collapse runs of 3 or more spaces (smaller file, loses alignment) |
| `--suffix S` | `.md` | Output suffix, e.g. `.pdf.md` to avoid clashing with existing notes, or `.png.md` to transcribe an image whose name clashes with a PDF |
| `--template PATH` | `references/templates/markdown-output.md` | Output template for the Markdown body (see [Output format](#output-format)) |
| `--password P` | none | **Explicit override** for one run: password to try on encrypted PDFs (repeatable). The normal source is `$TRANSCRIBE_DOCUMENT_PASSWORD` |
| `--json` | off | Machine-readable report on stdout. Progress goes to stderr |
| `-q`, `--quiet` | off | Print the summary line only |

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `TRANSCRIBE_DOCUMENT_VENV` | `~/.cache/transcribe-document/venv` | Where the venv lives |
| `TRANSCRIBE_DOCUMENT_CACHE` | `~/.cache/transcribe-document` | Holds the compiled macOS OCR helper |
| `TRANSCRIBE_DOCUMENT_PASSWORD` | none | Password tried on encrypted PDFs: the default way to pass it |
| `TRANSCRIBE_DOCUMENT_ENV_FILE` | `~/.config/transcribe-document/.env` | Optional `KEY=VALUE` file loaded by `transcribe-document.sh` before anything else (only `TRANSCRIBE_DOCUMENT_*` keys; a variable already set in the shell wins). Template: [`.env.example`](./.env.example) |
| `TRANSCRIBE_DOCUMENT_PYTHON` | `python3` | Interpreter used to create the venv |
| `TRANSCRIBE_DOCUMENT_TEST_OCR` | unset | Set to `1` to include the slow real-OCR tests (PDF, and PNG + HEIC on macOS) in `--test` |

### Passwords

The script always reads the password from `TRANSCRIBE_DOCUMENT_PASSWORD`. Highest precedence first:

1. **Explicit override:** `--password '…'` on the command line, or a password the user explicitly gives the agent (the agent passes it inline as `TRANSCRIBE_DOCUMENT_PASSWORD='…'` for that run only)
2. `TRANSCRIBE_DOCUMENT_PASSWORD` already set in the shell
3. Optional `~/.config/transcribe-document/.env`, loaded by `transcribe-document.sh`

```bash
# Optional, once: a private .env file (start from the example)
mkdir -p ~/.config/transcribe-document
cp <skills-dir>/transcribe-document/references/.env.example ~/.config/transcribe-document/.env
chmod 600 ~/.config/transcribe-document/.env          # then edit TRANSCRIBE_DOCUMENT_PASSWORD in your editor

# One-off override
$S/transcribe-document.sh locked.pdf --password '…'
```

No password works → status `locked`. Nothing ever prompts. Agents never guess a password. Rules: `_references_/secret-configuration.md` in the skills library.

## How each file is handled

```text
path missing, or not a PDF/image/folder ..... invalid-input
two sources, same .md (a.pdf + a.png) ....... skipped-conflict for all but one (PDF wins, then name order)
.md exists, not made by this tool ........... skipped-foreign      (unless --force)
.md made by us from the same file (sha256) .. skipped-up-to-date   (unless --force)
image ....................................... OCR the whole image (macOS Vision: EXIF rotation applied,
                                              transparency flattened; else tesseract, HEIC/WebP via sips)
encrypted ................................... try "" (owner-only lock), then the passwords → else locked
each page ................................... pypdf "layout" vs "plain": keep the richer one
  page still has < --min-chars characters ... OCR it (macOS Vision, else tesseract+pdftoppm)
write <name>.md atomically .................. written | written-empty (no text anywhere)
```

PDF only — why two text modes: `layout` keeps columns aligned (tables, invoices, forms) but misses text
nested inside Form XObjects. `plain` reads those. Picking per page covers both kinds of PDF.

## Output format

The frontmatter is built in code (it's a machine contract: `source_sha256` and `generator` drive the skip/overwrite decisions). The body comes from [`templates/markdown-output.md`](./templates/markdown-output.md): edit it to change headings or the per-page layout, no code change needed. Placeholders: `{{TITLE}}`, `{{PAGES}}`, `{{PAGE_NUMBER}}`, `{{METHOD}}`, `{{TEXT}}`. Already-extracted files keep their old body until the PDF changes, so re-run with `--force` to apply a template edit. With the default template:

```markdown
---
source: "sample-report.pdf"
source_type: "pdf"            # pdf | image
source_sha256: "…"            # used to detect changes on re-run
generator: "transcribe-document"      # marks the file as safe to regenerate
generator_version: "2.0.0"
extracted_at: "2024-01-01T12:00:00"
pages: 1
methods: "plain"              # per-page methods used: layout, plain, ocr-vision, ocr-tesseract, none
pdf_title: ""                 # pdf_* fields stay empty for images
pdf_author: ""
pdf_producer: ""
pdf_created: "2024-01-01"
encrypted: false
---

# <PDF title, or file name>

## Page 1

<!-- method: plain -->

```text
…full page text…
```
```

## Agent contract

Run with `--json`. Stdout is a single JSON document:

```json
{
  "summary": {"written": 47, "skipped-up-to-date": 2},
  "results": [
    {"source": "/abs/a.pdf", "md": "/abs/a.md", "status": "written",
     "pages": 1, "methods": "plain", "chars": 612,
     "notes": ["…optional…"], "error": "…when status is error, invalid-input or skipped-conflict…"}
  ]
}
```

| `status` | Meaning | Agent action |
| --- | --- | --- |
| `written` | `.md` created or updated | none |
| `written-empty` | Written, but no text found (no OCR available, `--ocr never` on an image, or OCR returned nothing) | Report it. Suggest OCR setup if `notes` says so |
| `dry-run` | Would be written | none |
| `skipped-up-to-date` | Already extracted from this exact PDF | none |
| `skipped-foreign` | A `.md` the tool didn't write exists | Ask before `--force` |
| `skipped-conflict` | Another source with the same name writes this `.md` (see `error`) | Ask the user to rename one, or re-run this file with `--suffix` |
| `locked` | Encrypted, no working password | Ask the user to set `TRANSCRIBE_DOCUMENT_PASSWORD` (shell or `.env`), or to give the password explicitly; then re-run. Never guess |
| `error` | Unreadable or corrupt file; see `error` | Report it |
| `invalid-input` | The input path doesn't exist, or is a file that isn't a PDF or supported image; see `error` (`not found` / `not a PDF, image or directory`) | Check the path with the user |

`notes` lists non-fatal issues, such as `OCR needed but no backend available` or `OCR failed: …`.

Exit codes: `0` = everything written or skipped · `1` = bad arguments, unreadable template, or an `invalid-input` · `2` = at least one `locked`, `error` or `skipped-conflict` (wins over `1`).

## Reusing the library from another skill

`scripts/pdf_lib.py` (PDF + shared) and `scripts/image_lib.py` (images) hold small single-purpose functions, with no loops over files and no CLI:

| Function | Does |
| --- | --- |
| `target_md_path(pdf, suffix=".md")` | Output path next to the PDF |
| `file_sha256(path)` · `write_text_atomic(path, text)` | Hashing, safe write |
| `read_frontmatter(md)` · `is_generated_by_us(md)` · `is_up_to_date(pdf, md, sha)` | Ownership and staleness checks |
| `open_pdf(pdf, passwords)` → reader (raises `PdfLockedError`) | Open and decrypt |
| `pdf_metadata(reader)` | Title, author, producer, created, pages, encrypted |
| `extract_page_text(page, "layout"\|"plain")` · `extract_page_best(page)` | Text layer |
| `count_chars` · `has_enough_text` · `clean_text` | Text helpers |
| `ocr_backend()` · `ocr_pages(pdf, [1,3], backend, languages)` | OCR of PDF pages |
| `image_lib.is_image(path)` · `image_lib.image_metadata(path)` | Supported image check, one-page metadata for `render_markdown` |
| `image_lib.ocr_backend()` · `image_lib.ocr_image(path, backend, languages)` | OCR of an image file |
| `PageResult` · `render_markdown(name, meta, pages, sha, body, template=None)` | Markdown output |
| `load_template(path=None)` · `fill(text, values)` | Read an output template (raises `ValueError` if a section is missing) · fill `{{PLACEHOLDERS}}` in one pass |

```python
import sys; sys.path.insert(0, "<skills-dir>/transcribe-document/scripts")
import pdf_lib as lib
reader = lib.open_pdf("x.pdf")
text, method = lib.extract_page_best(reader.pages[0])
```

Run it with the skill's venv interpreter (`~/.cache/transcribe-document/venv/bin/python`) so `pypdf` is available.

## Files

```text
transcribe-document/
├── SKILL.md                 # caller only: when to run, which flags, how to report
├── references/
│   ├── usage.md             # this file
│   ├── .env.example         # every TRANSCRIBE_DOCUMENT_* key, placeholders (copy to ~/.config/transcribe-document/.env)
│   └── templates/markdown-output.md   # body format of the generated .md (edit freely)
└── scripts/
    ├── transcribe-document.sh       # entry point: .env loading + venv bootstrap + run / --test
    ├── transcribe_to_md.py         # orchestrator: discovery, loops, skip/OCR decisions, report
    ├── pdf_lib.py           # low-level reusable functions: PDF + shared (paths, rendering, Vision helper)
    ├── image_lib.py         # low-level reusable functions: images (formats, OCR)
    ├── ocr_macos.swift      # Vision OCR helper for PDF pages and images (compiled once into the cache)
    ├── requirements.txt     # pypdf, pycryptodome (binary wheels)
    ├── test_pdf_lib.py
    ├── test_image_lib.py
    ├── test_transcribe_to_md.py
    └── test_transcribe_document_sh.py   # entry point: --help, .env loading
```
