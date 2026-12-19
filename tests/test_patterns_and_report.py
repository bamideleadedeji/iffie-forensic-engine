"""Part 3 tests: recurring pattern detection and SHA-256 evidence report export."""
from pathlib import Path
import tempfile
import unittest

from iffie.report_exporter import run_forensic_audit

class TestPatternsAndReport(unittest.TestCase):
    def test_recurring_pattern_and_report_files_created(self) -> None:
        raw_stmt = (
            "01/12/2026\n"
            "OPENING DEPOSIT\n"
            "CR NGN 10,000.00\n"
            "BAL NGN 10,000.00\n\n"
            "05/12/2026\n"
            "WEEKLY MAINTENANCE FEE\n"
            "DR NGN 50.00\n"
            "BAL NGN 9,950.00\n\n"
            "12/12/2026\n"
            "WEEKLY MAINTENANCE FEE\n"
            "DR NGN 50.00\n"
            "BAL NGN 9,900.00\n\n"
            "19/12/2026\n"
            "WEEKLY MAINTENANCE FEE\n"
            "DR NGN 50.00\n"
            "BAL NGN 9,850.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            stmt_fp = tmp_path / "recurring.txt"
            reg_fp = tmp_path / "empty_registry.json"
            out_dir = tmp_path / "evidence_out"
            stmt_fp.write_text(raw_stmt, encoding="utf-8")
            reg_fp.write_text("[]\n", encoding="utf-8")

            json_fp, md_fp, bundle = run_forensic_audit(
                statement_path=stmt_fp,
                registry_path=reg_fp,
                output_dir=out_dir,
                source_bank="SAMPLE BANK",
            )
            self.assertTrue(json_fp.exists())
            self.assertTrue(md_fp.exists())
            counts = bundle["summary_counts"]
            self.assertEqual(counts["ctl_transactions"], 4)
            self.assertEqual(counts["balance_reconciled_pass"], 3)
            self.assertEqual(counts["recurring_deduction_patterns"], 1)
            self.assertEqual(counts["cbn_unverified_pending_rule"], 3)
            md_text = md_fp.read_text(encoding="utf-8")
            self.assertIn("RECURRING_DEDUCTION_PATTERN", md_text)
            self.assertIn("WEEKLY MAINTENANCE FEE", md_text)

if __name__ == "__main__":
    unittest.main()