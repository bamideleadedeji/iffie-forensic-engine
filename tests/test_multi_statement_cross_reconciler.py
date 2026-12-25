"""Permanent regression tests for Multi-Statement Cross-Bank Reconciliation (merged monthly A vs consolidated B)."""
from pathlib import Path
import tempfile
import unittest

from iffie.cross_reconciler import reconcile_two_ledgers
from iffie.ingestion_pipeline import ingest_document_to_ctl
from iffie.timeline_merger import merge_statement_timelines

class TestMultiStatementCrossReconciler(unittest.TestCase):
    def test_merges_multiple_monthly_statements_a_and_reconciles_against_consolidated_b(self) -> None:
        jan_a = (
            "2026-01-01\nOPENING\nCR NGN 100,000.00\nBAL NGN 100,000.00\n\n"
            "2026-01-15\nTRF TO RECEIVER BANK\nREF XFER1001\nDR NGN 40,000.00\nBAL NGN 60,000.00\n"
        )
        feb_a = (
            "2026-02-01\nOPENING\nCR NGN 60,000.00\nBAL NGN 60,000.00\n\n"
            "2026-02-10\nTRF TO RECEIVER BANK\nREF XFER2002\nDR NGN 25,000.00\nBAL NGN 35,000.00\n"
        )
        q1_b = (
            "2026-01-01\nOPENING\nCR NGN 5,000.00\nBAL NGN 5,000.00\n\n"
            "2026-01-15\nINFLOW FROM SENDER BANK\nREF XFER1001\nCR NGN 40,000.00\nBAL NGN 45,000.00\n\n"
            "2026-02-11\nINFLOW FROM SENDER BANK\nREF XFER2002\nCR NGN 25,000.00\nBAL NGN 70,000.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            fa1 = t / "jan_a.txt"
            fa2 = t / "feb_a.txt"
            fb = t / "q1_b.txt"
            fa1.write_text(jan_a, encoding="utf-8")
            fa2.write_text(feb_a, encoding="utf-8")
            fb.write_text(q1_b, encoding="utf-8")

            _, r_jan = ingest_document_to_ctl(fa1, source_bank="BANK_A_JAN")
            _, r_feb = ingest_document_to_ctl(fa2, source_bank="BANK_A_FEB")
            _, r_b = ingest_document_to_ctl(fb, source_bank="BANK_B_Q1")

            merged_a = merge_statement_timelines([("jan_a.txt", r_jan), ("feb_a.txt", r_feb)])["merged_records"]
            res = reconcile_two_ledgers(merged_a, r_b, max_day_gap=2)
            self.assertEqual(res["summary"]["matched_exact"], 2)
            self.assertEqual(res["summary"]["uncredited_outflows"], 0)

if __name__ == "__main__":
    unittest.main()