---
name: transcribe-document
description: >
  Extract the full text of PDFs and images (PNG, JPEG, HEIC/HEIF, TIFF, GIF, BMP,
  WebP) into a Markdown file written next to each one, with the same file name
  (`Report.pdf` -> `Report.md`, `IMG_1234.HEIC` -> `IMG_1234.md`). Handles text PDFs,
  text nested in form objects, owner-locked/encrypted PDFs, scanned pages (OCR
  fallback), and photos or screenshots of documents (OCR, rotation-aware). Use when
  the user says "transcribe this PDF", "transcribe this image", "OCR this photo",
  "extract text from this screenshot / HEIC", "convert PDFs to markdown", "make an md
  next to each pdf", "PDF to text", "image to text", or points at a folder of PDFs or
  images (invoices, receipts, statements, reports, scans) to read or ingest. Formerly
  `transcribe-pdf`. Produces a faithful
  raw transcript; for summarising or filing the content into a wiki, run
  /second-brain-ingest on the .md afterwards.
allowed-tools: Bash(*transcribe-document/scripts/transcribe-document.sh*) Read
version: 2.0.0
---

# Transcribe document

Turn each PDF or image into a full-text `.md` with the same name in the same folder. This file
only **calls** the scripts. All the extraction logic and decisions live in `scripts/`.

## Files

| File | Load when |
| --- | --- |
| `scripts/transcribe-document.sh` | Always: the single entry point (creates its own venv on first run) |
| `references/usage.md` | When you need an option not listed below, the output format, the status meanings, or reuse of the library from another skill |
| `references/templates/markdown-output.md` | Only when the user wants to change how the `.md` body looks (headings, per-page layout). Edit the template, not the scripts, then re-run with `--force` |

Never read the Python sources to run the skill. The `--help` output and `references/usage.md` are enough.

## Process

1. **Resolve inputs.** Collect the PDF files, image files and/or folders the user named. A folder picks up both PDFs and images. Ask once only if none was given. Add `-r` if the user says "and sub-folders" / "recursively".
2. **Preview (optional).** For a large folder, or when `.md` files already exist there, run a dry run first and show the user the summary:
   ```bash
   <skills-dir>/transcribe-document/scripts/transcribe-document.sh "<path>" [-r] --dry-run --json
   ```
3. **Run.**
   ```bash
   <skills-dir>/transcribe-document/scripts/transcribe-document.sh "<path>" [...] [-r] --json
   ```
   Pass through only what the user asked for:
   - `--force`: regenerate even when up to date, or overwrite a hand-written `.md`
   - `--ocr always|never`: force or forbid OCR (default `auto` = PDF pages with no text, and every image; `never` leaves images empty)
   - `--languages "en-US,fr-FR,zh-Hans"`: OCR languages when known
   - `--body raw`: prose output instead of fenced blocks (for prose-only documents)
   - Passwords: the script reads `TRANSCRIBE_DOCUMENT_PASSWORD` from the environment, optionally pre-filled from `~/.config/transcribe-document/.env` (keys: `references/.env.example`). Use a password **only** if the user explicitly gives it in this conversation, and then only for the run asked: pass it inline, `TRANSCRIBE_DOCUMENT_PASSWORD='…' <skills-dir>/transcribe-document/scripts/transcribe-document.sh …`. Never guess or try likely passwords, never look for one in other files, never write it to `.env`, memory or notes, never repeat it in your reply.
4. **Report.** Read the JSON `summary` and turn it into a short report: counts by status, then one line for each file that is `locked`, `error`, `invalid-input`, `skipped-conflict`, `written-empty`, or has `notes`. Exit code: `0` all fine, `1` bad arguments or an invalid input path, `2` at least one file locked, failed or in conflict. Do not print the extracted text unless the user asks.
5. **Follow up on failures:**
   - `locked` → tell the user which PDFs are locked and ask them either to set `TRANSCRIBE_DOCUMENT_PASSWORD` (shell or `~/.config/transcribe-document/.env`, see `references/.env.example`) or to give you the password explicitly. Then re-run those files.
   - `invalid-input` → the path doesn't exist or isn't a PDF, a supported image or a folder (see `error`). Check the path with the user.
   - `skipped-conflict` → two sources share a name (`scan.pdf` + `scan.png`) and would write the same `.md`; the PDF won. Ask the user to rename one, or re-run that file with `--suffix` (e.g. `--suffix .png.md`).
   - `written-empty` / "OCR needed but no backend" → tell the user OCR is unavailable (macOS Vision, or `tesseract` (+ `pdftoppm` for PDFs, `sips` for HEIC/WebP)). An image that is `written-empty` with OCR available simply had no readable text.
   - `skipped-foreign` → a `.md` the tool didn't write already exists. Re-run with `--force` only after the user confirms it can be overwritten.

## Rules

- The script never overwrites a `.md` it didn't generate unless `--force` is passed, and it skips sources whose `.md` is already up to date (checked by SHA-256). Re-running is safe and cheap.
- Output is a faithful transcript: no summarising, reformatting or "fixing" of numbers. Interpretation belongs to the next step.
- PDFs and photos often hold personal data (payslips, IDs, receipts). Keep the extracted text local: don't paste it into external services.

## Chaining

- `/lint-unformat`: clean up the Markdown if it will be kept as a document.
