"""Tests for OCR adapter mean word confidence and ingestion integration."""
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from iffie.ingestion_pipeline import ingest_document_to_ctl
from iffie.ocr_adapter import OcrPageResult

class TestOcrAdapter(unittest.TestCase):
    def test_image_scan_populates_ocr_confidence_and_rule_tag(self) -> None:
        fake_page = OcrPageResult(
            page_no=1,
            text=(
                "18/12/2026\n"
                "NIP TRANSFER TO VENDOR\n"
                "REF 555123\n"
                "DR NGN 12,500.00\n"
                "BAL NGN 87,500.00\n"
            ),
            mean_confidence=94.5,
            word_count=12,
        )
        fake_mod = types.ModuleType("iffie.ocr_adapter")
        fake_mod.OcrPageResult = OcrPageResult
        fake_mod.extract_ocr_pages = lambda path: [fake_page]

        with tempfile.TemporaryDirectory() as tmp:
            img_fp = Path(tmp) / "scan.png"
            img_fp.write_bytes(b"\x89PNG\r\n\x1a\n")
            with patch.dict(sys.modules, {"iffie.ocr_adapter": fake_mod}):
                profile, records = ingest_document_to_ctl(img_fp, source_bank="TEST BANK")
                self.assertEqual(profile.doc_class, "IMAGE_SCAN")
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0].ocr_confidence, 94.5)
                self.assertEqual(records[0].debit_ngn, "12500.00")
                self.assertIn("OCR_TESSERACT_PAGE", records[0].extraction_rules_applied)

if __name__ == "__main__":
    unittest.main()