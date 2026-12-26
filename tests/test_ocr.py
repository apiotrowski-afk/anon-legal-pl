import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from anon_legal_pl.ocr import pdf_na_tekst


class PdfTest(unittest.TestCase):
    def test_missing_pymupdf_reports_a_file_error(self):
        with patch.dict(sys.modules, {"pymupdf": None}):
            with self.assertRaisesRegex(RuntimeError, r"PyMuPDF>=1\.24\.3"):
                pdf_na_tekst("test.pdf")

    @unittest.skipUnless(find_spec("pymupdf"), "Test wymaga opcjonalnej zależności PDF")
    def test_native_pdf_uses_the_documented_import(self):
        import pymupdf

        source = "To test odczytu tekstu z dokumentu PDF."
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "test.pdf"
            with pymupdf.open() as doc:
                doc.new_page().insert_text((72, 72), source)
                doc.save(path)
            self.assertEqual(pdf_na_tekst(path), source)
