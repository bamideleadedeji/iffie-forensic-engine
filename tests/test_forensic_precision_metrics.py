"""Permanent regression tests for Quantitative Forensic Precision Metrics & 2-Row Posting-Order Swap."""
from pathlib import Path
import tempfile
import unittest

from iffie.litigation_pack import build_litigation_pack_files
from iffie.report_exporter import run_forensic_audit

class TestForensicPrecisionMetrics(unittest.TestCase):
    def test_four_quantitative_precision_buckets_and_two_row_fee_vat_swap(self) -> None:
        raw_stmt = (
            "2026-01-01\nOPENING\nCR NGN 23,772.73\nBAL NGN 23,772.73\n\n"
            "2026-01-10\nTRANSFER TO VENDOR\nREF TRF1\nDR NGN 1,000.00\nBAL NGN 22,772.73\n\n"
            "2026-01-31\nCARD MAINTENANCE FEE\nREF FEE1\nDR NGN 50.00\nBAL NGN 22,718.98\n\n"
            "2026-01-31\nVAT ON CARD MAINTENANCE FEE\nREF VAT1\nDR NGN 3.75\nBAL NGN 22,768.98\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sf = t / "jan_check.txt"
            sf.write_text(raw_stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, output_dir=t / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=t / "ev")

            self.assertEqual(bundle["summary_counts"]["balance_breaks"], 0)
            self.assertEqual(risk["balance_break_discrepancy_ngn"], "0.00")
            self.assertEqual(risk["forensic_severity_tier"], "LOW_OR_UNVERIFIED")

            prec = risk["forensic_precision_metrics"]
            self.assertEqual(prec["extraction_precision"]["ctl_transactions_extracted"], 4)
            self.assertEqual(prec["regulatory_precision"]["ineligible_non_fee_rejected"], 4)
            self.assertEqual(prec["regulatory_precision"]["eligible_fee_or_levy_items"], 0)
            self.assertEqual(prec["ledger_continuity_precision"]["continuity_classification_rate_pct"], 100.0)
            self.assertEqual(prec["recovery_precision"]["verified_recoverable_ngn"], "0.00")

if __name__ == "__main__":
    unittest.main()