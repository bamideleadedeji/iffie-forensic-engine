"""Unit tests for cross-statement & multi-bank reconciliation."""
from pathlib import Path
import tempfile
import unittest

from iffie.cross_reconciler import reconcile_two_ledgers
from iffie.ingestion_pipeline import ingest_document_to_ctl

class TestCrossReconciler(unittest.TestCase):
    def test_exact_split_and_uncredited_transfers(self) -> None:
        stmt_a = (
            "01/12/2026\nOPENING\nCR NGN 100,000.00\nBAL NGN 100,000.00\n\n"
            "02/12/2026\nNIP TRANSFER 1\nREF TRF100\nDR NGN 25,000.00\nBAL NGN 75,000.00\n\n"
            "03/12/2026\nNIP TRANSFER 2\nREF TRF200\nDR NGN 10,000.00\nBAL NGN 65,000.00\n\n"
            "04/12/2026\nNIP TRANSFER 3\nREF TRF300\nDR NGN 15,000.00\nBAL NGN 50,000.00\n"
        )
        stmt_b = (
            "02/12/2026\nINWARD NIP\nREF TRF100\nCR NGN 25,000.00\nBAL NGN 25,000.00\n\n"
            "03/12/2026\nPART SETTLEMENT A\nCR NGN 6,000.00\nBAL NGN 31,000.00\n\n"
            "04/12/2026\nPART SETTLEMENT B\nCR NGN 4,000.00\nBAL NGN 35,000.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            fa = t / "sender.txt"
            fb = t / "receiver.txt"
            fa.write_text(stmt_a, encoding="utf-8")
            fb.write_text(stmt_b, encoding="utf-8")
            _, recs_a = ingest_document_to_ctl(fa, source_bank="BANK A")
            _, recs_b = ingest_document_to_ctl(fb, source_bank="BANK B")

            out = reconcile_two_ledgers(recs_a, recs_b, max_day_gap=2)
            s = out["summary"]
            self.assertEqual(s["matched_exact"], 1)
            self.assertEqual(s["split_credit_candidates"], 1)
            self.assertEqual(s["uncredited_outflows"], 1)
            self.assertEqual(s["uncredited_total_ngn"], "15000.00")

if __name__ == "__main__":
    unittest.main()