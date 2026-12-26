"""Permanent regression tests for Cross-Reconciler Counterparty Isolation & Coverage Window."""
from pathlib import Path
import tempfile
import unittest

from iffie.cross_reconciler import reconcile_two_ledgers
from iffie.ingestion_pipeline import ingest_document_to_ctl

class TestCrossReconcilerScopeAndCounterparty(unittest.TestCase):
    def test_isolates_out_of_period_and_third_party_transfers_from_uncredited_outflows(self) -> None:
        stmt_a = (
            "2026-01-01\nOPENING\nCR NGN 200,000.00\nBAL NGN 200,000.00\n\n"
            "2026-01-10\nTransfer from SENDER ONE to ACME TRADING CORP\nREF REF1\nDR NGN 50,000.00\nBAL NGN 150,000.00\n\n"
            "2026-01-12\nTransfer from SENDER ONE to UNRELATED VENDOR LTD\nREF REF2\nDR NGN 30,000.00\nBAL NGN 120,000.00\n\n"
            "2026-01-15\nTransfer from SENDER ONE to ACME TRADING CORP\nREF REF3\nDR NGN 25,000.00\nBAL NGN 95,000.00\n\n"
            "2026-03-10\nTransfer from SENDER ONE to ACME TRADING CORP\nREF REF4\nDR NGN 40,000.00\nBAL NGN 55,000.00\n"
        )
        stmt_b = (
            "2026-01-01\nOPENING ACME TRADING CORP\nCR NGN 10,000.00\nBAL NGN 10,000.00\n\n"
            "2026-01-10\nINFLOW FROM SENDER ONE TO ACME TRADING CORP\nREF REF1\nCR NGN 50,000.00\nBAL NGN 60,000.00\n\n"
            "2026-01-31\nCLOSING ACME TRADING CORP\nCR NGN 0.00\nBAL NGN 60,000.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            pa, pb = t / "a.txt", t / "b.txt"
            pa.write_text(stmt_a, encoding="utf-8")
            pb.write_text(stmt_b, encoding="utf-8")
            _, ra = ingest_document_to_ctl(pa, source_bank="BANK_A")
            _, rb = ingest_document_to_ctl(pb, source_bank="BANK_B")
            out = reconcile_two_ledgers(ra, rb, max_day_gap=2)
            s = out["summary"]
            self.assertEqual(s["matched_exact"], 1)
            self.assertEqual(s["third_party_or_fee_debits"], 1)
            self.assertEqual(s["outside_statement_b_period"], 1)
            self.assertEqual(s["uncredited_outflows"], 1)
            self.assertEqual(s["uncredited_total_ngn"], "25000.00")

if __name__ == "__main__":
    unittest.main()
