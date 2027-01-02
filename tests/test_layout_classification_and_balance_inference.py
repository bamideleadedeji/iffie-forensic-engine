"""Structural Document Layout Classification & Balance-First Inference Regression Suite.

All fixtures are strictly anonymized, institution-neutral structural fragments
organized by document layout phenomenon rather than institution name.
"""
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from iffie.ingestion_pipeline import ingest_document_to_ctl
from iffie.layout_classifier import (
    StatementLayoutClass,
    classify_statement_layout,
    infer_debit_credit_from_evidence,
)


class TestLayoutClassificationAndBalanceInference(unittest.TestCase):
    def test_two_numeric_with_balance_suffix(self) -> None:
        # Structural pattern: 2 monetary amounts followed by Cr/Dr balance indicator (omitted zero column).
        # Expected behavior: classifies TWO_NUMERIC_WITH_BALANCE_INDICATOR and reconciles running balance.
        frag = (
            "18-Jan-2016\n"
            "REF/001\n"
            "OUTWARD TRANSFER BENEFICIARY A 18-Jan-2016 260,105.00 250,964.00 Cr\n"
            "18-Jan-2016\n"
            "REF/002\n"
            "OUTWARD TRANSFER BENEFICIARY B 18-Jan-2016 215,831.00 35,133.00 Cr\n"
            "18-Jan-2016 CLEARING INFLOW 18-Jan-2016 53,000.00 88,133.00 Cr\n"
            "18-Jan-2016 WALLET TOPUP 18-Jan-2016 1,000.00 87,133.00 Cr\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "two_col_suffix.txt"
            fp.write_text(frag, encoding="utf-8")
            _, recs = ingest_document_to_ctl(fp)
            self.assertEqual(len(recs), 4)
            self.assertIn("LAYOUT_CLASS:TWO_NUMERIC_WITH_BALANCE_INDICATOR", recs[0].extraction_rules_applied)
            self.assertEqual(recs[1].debit_ngn, "215831.00")
            self.assertEqual(recs[1].running_balance_ngn, "35133.00")
            self.assertEqual(recs[1].balance_check, "PASS")
            self.assertEqual(recs[2].credit_ngn, "53000.00")
            self.assertEqual(recs[2].balance_check, "PASS")
            self.assertEqual(recs[3].debit_ngn, "1000.00")
            self.assertEqual(recs[3].balance_check, "PASS")

    def test_three_numeric_columns(self) -> None:
        # Structural pattern: explicit 3-column (Debit | Credit | Balance) geometry.
        # Expected behavior: classifies THREE_NUMERIC_COLUMNS cleanly.
        res = classify_statement_layout([
            "01-Feb-2025 OPENING 01-Feb-2025 0.00 50,000.00 50,000.00",
            "05-Feb-2025 TRANSFER OUT 05-Feb-2025 4,000.00 0.00 46,000.00",
        ])
        self.assertEqual(res.layout_class, StatementLayoutClass.THREE_NUMERIC_COLUMNS)

    def test_balance_delta_inference(self) -> None:
        # Structural pattern: running balance arithmetic overrides narration heuristics.
        # Expected behavior: Tier 1 running balance delta determines Debit vs Credit directly.
        dr_inflow, cr_inflow, rule_in = infer_debit_credit_from_evidence(
            raw_amount=Decimal("53000.00"),
            running_balance=Decimal("88133.00"),
            prev_balance=Decimal("35133.00"),
            narration_text="AMBIGUOUS ENTRY",
        )
        self.assertEqual((dr_inflow, cr_inflow, rule_in), (Decimal("0.00"), Decimal("53000.00"), "TIER1_RUNNING_BALANCE_DELTA_CR"))

        dr_outflow, cr_outflow, rule_out = infer_debit_credit_from_evidence(
            raw_amount=Decimal("215831.00"),
            running_balance=Decimal("35133.00"),
            prev_balance=Decimal("250964.00"),
            narration_text="AMBIGUOUS ENTRY",
        )
        self.assertEqual((dr_outflow, cr_outflow, rule_out), (Decimal("215831.00"), Decimal("0.00"), "TIER1_RUNNING_BALANCE_DELTA_DR"))

    def test_metadata_header_anchor(self) -> None:
        # Structural pattern: pre-ledger summary header containing Opening Balance before row 1.
        # Expected behavior: anchors row 1 balance continuity without emitting metadata as a transaction.
        frag = (
            "5/22/26, 11:25 AM\n"
            "Summary Details\n"
            "Currency: NGN Total Credit: 53,000.00 Total Debit: 260,105.00\n"
            "Date Reference Description ValueDate Deposit Withdrawal Balance\n"
            "Opening Balance: 511,069.00 Cr\n"
            "18-Jan-2016 OUTWARD TRANSFER 18-Jan-2016 260,105.00 250,964.00 Cr\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "meta_anchor.txt"
            fp.write_text(frag, encoding="utf-8")
            _, recs = ingest_document_to_ctl(fp)
            self.assertEqual(len(recs), 1)
            self.assertEqual(recs[0].debit_ngn, "260105.00")
            self.assertEqual(recs[0].running_balance_ngn, "250964.00")
            self.assertEqual(recs[0].balance_check, "PASS")

    def test_transaction_boundary_detection(self) -> None:
        # Structural pattern: consecutive multiline rows ending with spaced 'C r' balance indicator.
        # Expected behavior: flushes each transaction at 'C r' so consecutive rows never merge.
        frag = (
            "18-May-2026\n"
            "REF/A1\n"
            "01\n"
            "INFLOW COUNTERPARTY A 17-May-2026 4,706,000.00 14,598,786.34 C r\n"
            "18-May-2026\n"
            "REF/A2\n"
            "25\n"
            "OUTFLOW COUNTERPARTY B 18-May-2026 2,000,000.00 12,598,786.34 C r\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "spaced_cr.txt"
            fp.write_text(frag, encoding="utf-8")
            _, recs = ingest_document_to_ctl(fp)
            self.assertEqual(len(recs), 2)
            self.assertEqual(recs[1].debit_ngn, "2000000.00")
            self.assertEqual(recs[1].running_balance_ngn, "12598786.34")
            self.assertEqual(recs[1].balance_check, "PASS")



    def test_multipage_running_balance_continuity(self) -> None:
        # Structural pattern: page 2 row 1 inherits page 1 closing balance and ignores trailing footer lines.
        from iffie.ingestion_pipeline import DocumentProfile, _reconstruct_from_text_lines
        prof = DocumentProfile(
            source_file="anon.pdf",
            source_sha256="a" * 64,
            doc_class="SEARCHABLE_PDF",
            extraction_route="TEXT_STREAM_THEN_SEMANTIC_RECONSTRUCTION", detected_columns=(), notes="anonymized multipage layout", detected_columns=(), notes="anonymized multipage layout",
            
        )
        p1 = [
            "Opening Balance: 100,000.00 Cr",
            "18-Jan-2016 OUTFLOW A 18-Jan-2016 20,000.00 80,000.00 Cr",
        ]
        p2 = [
            "19-Jan-2016 INFLOW B 19-Jan-2016 15,000.00 95,000.00 Cr",
            "Closing Balance: 95,000.00 Cr",
            "Statement printed on May 22, 2026 11:25:43",
        ]
        r1 = _reconstruct_from_text_lines(p1, prof, "SEMI_STRUCTURED", page_no=1)
        r2 = _reconstruct_from_text_lines(p2, prof, "SEMI_STRUCTURED", page_no=2, initial_prev_bal=None if not r1 else __import__("decimal").Decimal(r1[-1].running_balance_ngn))
        self.assertEqual(len(r1), 1)
        self.assertEqual(len(r2), 1)
        self.assertEqual(r1[0].balance_check, "PASS")
        self.assertEqual(r2[0].credit_ngn, "15000.00")
        self.assertEqual(r2[0].balance_check, "PASS")

if __name__ == "__main__":
    unittest.main()