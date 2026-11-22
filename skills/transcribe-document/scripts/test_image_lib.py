#!/usr/bin/env python3
"""Unit tests for image_lib.py (run: ./transcribe-document.sh --test)."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import image_lib as img
from test_pdf_lib import make_pdf


class TmpDirCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()


class TestFormats(unittest.TestCase):
    def test_is_image_case_insensitive(self):
        for name in ("a.png", "b.JPG", "c.jpeg", "d.HEIC", "e.heif", "f.tif", "g.TIFF", "h.webp"):
            self.assertTrue(img.is_image(Path(name)), name)
        for name in ("a.pdf", "b.svg", "c.md", "noext"):
            self.assertFalse(img.is_image(Path(name)), name)

    def test_metadata_is_one_page_image(self):
        meta = img.image_metadata(Path("x.png"))
        self.assertEqual((meta["type"], meta["pages"], meta["encrypted"]), ("image", 1, False))


class TestOcrDispatch(TmpDirCase):
    def test_no_backend_raises(self):
        with self.assertRaises(RuntimeError):
            img.ocr_image(self.dir / "a.png", backend="none")

    def test_tesseract_reads_png_directly(self):
        src = self.dir / "a.png"
        src.write_bytes(b"x")
        done = subprocess.CompletedProcess([], 0, stdout="hello\n", stderr="")
        with mock.patch.object(img.subprocess, "run", return_value=done) as run:
            self.assertEqual(img.ocr_image(src, "tesseract", "eng,fra"), "hello\n")
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0], ["tesseract", str(src), "-", "-l", "eng+fra"])

    def test_tesseract_converts_heic_with_sips(self):
        src = self.dir / "a.HEIC"
        src.write_bytes(b"x")
        done = subprocess.CompletedProcess([], 0, stdout="text", stderr="")
        with mock.patch.object(img.shutil, "which", return_value="/usr/bin/sips"), \
             mock.patch.object(img.subprocess, "run", return_value=done) as run:
            img.ocr_image(src, "tesseract")
        self.assertEqual([c.args[0][0] for c in run.call_args_list], ["sips", "tesseract"])

    def test_tesseract_heic_without_sips_fails_clearly(self):
        src = self.dir / "a.heic"
        src.write_bytes(b"x")
        with mock.patch.object(img.shutil, "which", return_value=None), \
             self.assertRaises(RuntimeError) as cm:
            img.ocr_image(src, "tesseract")
        self.assertIn("sips", str(cm.exception))


@unittest.skipUnless(img.ocr_backend() == "vision" and shutil.which("sips")
                     and os.environ.get("TRANSCRIBE_DOCUMENT_TEST_OCR"),
                     "set TRANSCRIBE_DOCUMENT_TEST_OCR=1 on macOS to run the (slow) image OCR test")
class TestRealOcr(TmpDirCase):
    def test_vision_reads_png_and_heic(self):
        pdf = make_pdf(self.dir / "o.pdf", ["IMAGE OCR SAMPLE 67890"])
        for fmt, ext in (("png", "png"), ("heic", "heic")):
            out = self.dir / f"o.{ext}"
            subprocess.run(["sips", "-s", "format", fmt, "-Z", "2400", str(pdf), "--out", str(out)],
                           check=True, capture_output=True)
            self.assertIn("67890", img.ocr_image(out), ext)


if __name__ == "__main__":
    unittest.main()
