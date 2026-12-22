"""Permanent regression tests for Ledger Continuity Analysis (Reversal Timing vs Posting Order vs Unresolved)."""
from pathlib import Path
import tempfile
import unittest

from iffie.litigation_pack import build_litigation_pack_files
from iffie.report_exporter import run_forensic_audit

class TestLedgerContinuityAnalysis(unittest.TestCase):
    def test_reversal_timing_and_posting_order_offsets_yield_zero_net_ledger_difference(self) -> None:
        stmt = (
            "22-Dec-2025 Prior Deposit 22-Dec-2025 0.00 117772.14 117772.14\n"
            "Ref: R1000\n"
            "22-Dec-2025 POS Purchase Merchant A 22-Dec-2025 53439.00 0.00 117772.14\n"
            "Ref: R1001\n"
            "22-Dec-2025 REV-POS Purchase Merchant A 22-Dec-2025 0.00 53439.00 171211.14\n"
            "Ref: R1002\n"
            "22-Dec-2025 Transfer Merchant A 22-Dec-2025 53439.41 0.00 64332.73\n"
            "Ref: R1003\n"
            "31-Dec-2025 CARD MAINTENANCE FEE 31-Dec-2025 50.00 0.00 64278.98\n"
            "Ref: FEE01\n"
            "31-Dec-2025 VAT on CARD MAINTENANCE FEE 31-Dec-2025 3.75 0.00 64328.98\n"
            "Ref: VAT01\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sf = t / "continuity.txt"
            sf.write_text(stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, output_dir=t / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=t / "ev")

            self.assertEqual(bundle["summary_counts"]["balance_breaks"], 0)
            self.assertEqual(risk["balance_break_discrepancy_ngn"], "0.00")
            self.assertEqual(risk["forensic_severity_tier"], "LOW_OR_UNVERIFIED")
            self.assertEqual(risk["reversal_timing_count"], 2)
            self.assertEqual(risk["posting_order_count"], 2)

if __name__ == "__main__":
    unittest.main()