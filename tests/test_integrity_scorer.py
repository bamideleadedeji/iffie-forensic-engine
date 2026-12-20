"""Unit tests for deterministic Statement Integrity Score & field completeness."""
from pathlib import Path
import tempfile
import unittest

from iffie.document_classifier import DocumentProfile
from iffie.ingestion_pipeline import CanonicalRecord, ingest_document_to_ctl
from iffie.integrity_scorer import compute_statement_integrity

class TestIntegrityScorer(unittest.TestCase):
    def test_clean_statement_gets_100_percent_verified_integrity(self) -> None:
        stmt = (
            "01/12/2026\nOPENING\nCR NGN 10,000.00\nBAL NGN 10,000.00\n\n"
            "02/12/2026\nTRANSFER\nDR NGN 2,000.00\nBAL NGN 8,000.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "clean.txt"
            fp.write_text(stmt, encoding="utf-8")
            prof, recs = ingest_document_to_ctl(fp)
            res = compute_statement_integrity(prof, recs)
            self.assertEqual(res["integrity_score_pct"], 100.0)
            self.assertEqual(res["integrity_verdict"], "VERIFIED_HIGH_INTEGRITY")
            self.assertEqual(res["flags"], [])

    def test_duplicate_page_and_low_ocr_trigger_manual_review(self) -> None:
        prof = DocumentProfile(
            source_file="scan.pdf",
            source_sha256="a" * 64,
            doc_class="SCANNED_IMAGE_PDF",
            extraction_route="OCR_RECONSTRUCTION",
            detected_columns=[],
            notes="",
        )
        r1 = CanonicalRecord(
            tx_date_raw="01/12/2026",
            value_date_raw=None,
            description="DEBIT ITEM",
            debit_ngn="500.00",
            credit_ngn="0.00",
            running_balance_ngn="9500.00",
            reference=None,
            channel="UNCLASSIFIED",
            source_bank="TEST",
            source_file="scan.pdf",
            source_sha256="a" * 64,
            doc_tier="UNSTRUCTURED",
            extraction_strategy="OCR_RECONSTRUCTION",
            extraction_rules_applied=("OCR_TESSERACT_PAGE",),
            ocr_confidence=72.0,
            page_no=1,
            line_span="1-2",
            raw_text="01/12/2026 DEBIT ITEM",
            balance_check="OPENING_OR_UNANCHORED",
        )
        r2_dup_page = CanonicalRecord(**{**r1.to_dict(), "page_no": 2})
        res = compute_statement_integrity(prof, [r1, r2_dup_page])
        self.assertEqual(res["integrity_verdict"], "REQUIRES_MANUAL_REVIEW")
        self.assertTrue(any("duplicate page" in fl.lower() for fl in res["flags"]))

if __name__ == "__main__":
    unittest.main()