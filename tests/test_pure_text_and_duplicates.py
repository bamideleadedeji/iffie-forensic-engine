"""Part 2 tests: pure-text multi-line reconstruction and duplicate debit detection."""
from pathlib import Path
import tempfile
import unittest

from iffie.duplicate_detector import detect_duplicate_debits
from iffie.ingestion_pipeline import ingest_document_to_ctl


class TestPureTextAndDuplicates(unittest.TestCase):
    def test_multiline_and_inline_pure_text_reconstruction(self) -> None:
        raw_stmt = (
            "18/12/2026\n"
            "OPENING ENTRY\n"
            "CR NGN 100,000.00\n"
            "BAL NGN 100,000.00\n\n"
            "18/12/2026\n"
            "NIP TRANSFER TO VENDOR\n"
            "REF 987654321\n"
            "DR NGN 10,000.00\n"
            "BAL NGN 90,000.00\n\n"
            "18-Dec-26 NIP TRF SECOND 5000.00DR BAL:85000.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "statement.txt"
            fp.write_text(raw_stmt, encoding="utf-8")
            profile, records = ingest_document_to_ctl(fp)
            self.assertEqual(profile.doc_class, "UNSTRUCTURED_PURE_TEXT")
            self.assertEqual(len(records), 3)
            self.assertEqual(records[0].doc_tier, "UNSTRUCTURED")
            self.assertEqual(records[1].reference, "987654321")
            self.assertEqual(records[1].balance_check, "PASS")
            self.assertEqual(records[2].debit_ngn, "5000.00")
            self.assertEqual(records[2].balance_check, "PASS")

    def test_duplicate_debit_flagged_with_prior_line_evidence(self) -> None:
        raw_stmt = (
            "18/12/2026\n"
            "SMS ALERT FEE\n"
            "REF FEE001\n"
            "DR NGN 10.00\n"
            "BAL NGN 990.00\n\n"
            "18/12/2026\n"
            "SMS ALERT FEE\n"
            "REF FEE001\n"
            "DR NGN 10.00\n"
            "BAL NGN 980.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "dup.txt"
            fp.write_text(raw_stmt, encoding="utf-8")
            _, records = ingest_document_to_ctl(fp)
            dups = detect_duplicate_debits(records)
            self.assertEqual(len(dups), 1)
            self.assertEqual(dups[0].finding_type, "DUPLICATE_DEBIT_CANDIDATE")
            self.assertEqual(dups[0].verification_status, "REQUIRES_HUMAN_REVIEW")
            self.assertIn("FEE001", dups[0].evidence_detail)


if __name__ == "__main__":
    unittest.main()