"""Operational robustness, resilience, and performance tests for IFFIE."""
from pathlib import Path
import tempfile
import time
import unittest

from iffie.audit_ledger import verify_audit_ledger
from iffie.report_exporter import run_forensic_audit

class TestOperationalSecurity(unittest.TestCase):
    def test_missing_file_raises_clean_file_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nonexistent_statement.pdf"
            with self.assertRaises(FileNotFoundError):
                run_forensic_audit(missing, output_dir=Path(tmp) / "out")

    def test_audit_and_ledger_verification_complete_rapidly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            out_dir = t / "evidence"
            stmt = t / "op_test.txt"
            stmt.write_text(
                "01/12/2026\nOPENING\nCR NGN 10,000.00\nBAL NGN 10,000.00\n",
                encoding="utf-8",
            )
            t0 = time.perf_counter()
            run_forensic_audit(stmt, output_dir=out_dir)
            elapsed = time.perf_counter() - t0
            self.assertLess(elapsed, 2.0)
            ok, count, _ = verify_audit_ledger(out_dir / "immutable_audit_ledger.jsonl")
            self.assertTrue(ok)
            self.assertEqual(count, 1)

if __name__ == "__main__":
    unittest.main()