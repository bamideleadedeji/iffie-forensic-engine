"""Part 1 tests: dynamic CSV ingestion, swapped DR/CR detection, and balance breaks."""
from pathlib import Path
import tempfile
import unittest

from iffie.forensic_reconciliation import check_balance_breaks
from iffie.ingestion_pipeline import ingest_document_to_ctl


class TestStructuredIngestion(unittest.TestCase):
    def test_swapped_debit_credit_columns_auto_corrected(self) -> None:
        csv_text = (
            "Bank Statement Extract\n"
            "Date,Particulars,Credit,Debit,Running Balance\n"
            "2026-12-01,Opening Balance,0.00,0.00,1000.00\n"
            "2026-12-02,POS Purchase,200.00,0.00,800.00\n"
            "2026-12-03,Transfer In,0.00,500.00,1300.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "swapped.csv"
            fp.write_text(csv_text, encoding="utf-8")
            profile, records = ingest_document_to_ctl(fp)
            self.assertEqual(profile.doc_class, "STRUCTURED_TABULAR")
            self.assertEqual(len(records), 3)
            self.assertEqual(records[1].debit_ngn, "200.00")
            self.assertEqual(records[1].balance_check, "PASS")
            self.assertEqual(records[2].credit_ngn, "500.00")
            self.assertEqual(records[2].balance_check, "PASS")
            self.assertEqual(check_balance_breaks(records), [])

    def test_balance_mismatch_flagged_with_evidence(self) -> None:
        csv_text = (
            "Date,Narration,Debit,Credit,Balance\n"
            "2026-12-01,Opening,0.00,0.00,1000.00\n"
            "2026-12-02,Unexplained Deduction,50.00,0.00,900.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "mismatch.csv"
            fp.write_text(csv_text, encoding="utf-8")
            _, records = ingest_document_to_ctl(fp)
            findings = check_balance_breaks(records)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].finding_type, "RUNNING_BALANCE_BREAK")
            self.assertEqual(findings[0].verification_status, "UNRESOLVED_CONTINUITY_EXCEPTION")
            self.assertEqual(len(findings[0].source_sha256), 64)


if __name__ == "__main__":
    unittest.main()