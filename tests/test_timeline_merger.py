"""Unit tests for Multi-Statement Continuous Timeline (Jan -> Feb -> Mar)."""
from pathlib import Path
import tempfile
import unittest

from iffie.timeline_merger import merge_statements_timeline

class TestTimelineMerger(unittest.TestCase):
    def test_merges_monthly_statements_detects_cross_month_gap_and_dormancy(self) -> None:
        jan = (
            "05/01/2026\nOPENING\nCR NGN 50,000.00\nBAL NGN 50,000.00\n\n"
            "20/01/2026\nMONTHLY FEE\nDR NGN 100.00\nBAL NGN 49,900.00\n"
        )
        feb = (
            "20/02/2026\nMONTHLY FEE\nDR NGN 100.00\nBAL NGN 49,800.00\n"
        )
        # March has a gap (opening balance jumps from 49,800 to 49,000 before debit) + 38-day dormancy
        mar = (
            "30/03/2026\nMONTHLY FEE\nDR NGN 100.00\nBAL NGN 48,900.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            p_jan = t / "01_jan.txt"
            p_feb = t / "02_feb.txt"
            p_mar = t / "03_mar.txt"
            p_jan.write_text(jan, encoding="utf-8")
            p_feb.write_text(feb, encoding="utf-8")
            p_mar.write_text(mar, encoding="utf-8")

            out = merge_statements_timeline(
                [p_mar, p_jan, p_feb],
                dormant_days_threshold=30,
            )
            s = out["timeline_summary"]
            self.assertEqual(s["statements_merged"], 3)
            self.assertEqual(s["total_ctl_transactions"], 4)
            self.assertEqual(s["cross_statement_balance_gaps"], 1)
            self.assertEqual(s["dormant_periods_detected"], 2)
            self.assertEqual(s["recurring_patterns_across_months"], 1)

if __name__ == "__main__":
    unittest.main()