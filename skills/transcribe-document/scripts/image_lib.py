#!/usr/bin/env python3
"""
image_lib — low-level, reusable building blocks for turning an image into text.

An image has no text layer, so its only extraction method is OCR. Every function
here does ONE thing; the orchestrator (`transcribe_to_md.py`) decides when to call
them. Shared pieces (paths, ownership, rendering, the compiled Vision helper) stay
in `pdf_lib.py`.

    import sys; sys.path.insert(0, "<skills-dir>/transcribe-document/scripts")
    from image_lib import is_image, ocr_image

Groups:
  - formats ............. IMAGE_SUFFIXES, is_image
  - metadata ............ image_metadata
  - OCR ................. ocr_backend, ocr_image
"""

from __future__ import annotations

import json
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

import pdf_lib

# --------------------------------------------------------------------------- #
# Formats
# --------------------------------------------------------------------------- #

IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".heic", ".heif", ".tif", ".tiff",
                            ".gif", ".bmp", ".webp"})
# Formats tesseract (leptonica) reads directly; the others are converted to PNG with `sips`.
TESSERACT_NATIVE = frozenset({".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".bmp"})


def is_image(path: Path) -> bool:
    """True if the path has a supported image extension (case-insensitive)."""
    return Path(path).suffix.lower() in IMAGE_SUFFIXES


# --------------------------------------------------------------------------- #
# Metadata
# --------------------------------------------------------------------------- #

def image_metadata(path: Path) -> dict:
    """Metadata for render_markdown: an image is one page, with no title or encryption."""
    return {"type": "image", "title": None, "author": None, "producer": None, "created": None,
            "pages": 1, "encrypted": False}


# --------------------------------------------------------------------------- #
# OCR
# --------------------------------------------------------------------------- #

def ocr_backend() -> str | None:
    """
    Return the OCR backend for images on this machine, or None:
      "vision"    — macOS Vision via the bundled Swift helper (reads HEIC natively)
      "tesseract" — `tesseract` on PATH (HEIC/HEIF/WebP need `sips` to convert)
    """
    if platform.system() == "Darwin" and (shutil.which("swiftc") or shutil.which("swift")):
        return "vision"
    if shutil.which("tesseract"):
        return "tesseract"
    return None


def _ocr_vision(path: Path, languages: str | None) -> str:
    cmd = [*pdf_lib.vision_binary(), str(path), "1"]
    if languages:
        cmd.append(languages)
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if res.returncode != 0:
        raise RuntimeError(f"vision OCR failed: {res.stderr.strip()[:300]}")
    return json.loads(res.stdout).get("1", "")


def _ocr_tesseract(path: Path, languages: str | None) -> str:
    lang = (languages or "eng").replace(",", "+")
    with tempfile.TemporaryDirectory() as tmp:
        src = path
        if path.suffix.lower() not in TESSERACT_NATIVE:
            if not shutil.which("sips"):
                raise RuntimeError(f"tesseract cannot read {path.suffix} and `sips` is not available")
            src = Path(tmp) / "image.png"
            subprocess.run(["sips", "-s", "format", "png", str(path), "--out", str(src)],
                           check=True, capture_output=True)
        res = subprocess.run(["tesseract", str(src), "-", "-l", lang], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"tesseract failed: {res.stderr.strip()[:300]}")
        return res.stdout


def ocr_image(path: Path, backend: str | None = None, languages: str | None = None) -> str:
    """
    OCR one image file. Returns its text.
    `languages`: comma list, e.g. "en-US,fr-FR,zh-Hans" (Vision) or "eng,fra" (tesseract).
    Raises RuntimeError when no backend is available or OCR fails.
    """
    backend = backend or ocr_backend()
    if backend == "vision":
        return _ocr_vision(Path(path), languages)
    if backend == "tesseract":
        return _ocr_tesseract(Path(path), languages)
    raise RuntimeError("no OCR backend (macOS Vision, or tesseract)")
