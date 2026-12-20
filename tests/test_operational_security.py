"""Operational robustness, resilience, and performance tests for IFFIE v1.1.0."""
from pathlib import Path
import tempfile
import time
import unittest

from iffie.audit_ledger import verify_audit_ledger
from iffie.benchmark import run_v1_regression_benchmark
from iffie.report_exporter import run_forensic_audit

class TestOperationalSecurity(unittest.TestCase):
    def test_missing_file_raises_clean_file_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nonexistent_statement.pdf"
            with self.assertRaises(FileNotFoundError):
                run_forensic_audit(missing, output_dir=Path(tmp) / "out")

    def test_benchmark_suite_completes_under_two_seconds_and_verifies_ledger(self) -> None:
        t0 = time.perf_counter()
        report = run_v1_regression_benchmark()
        elapsed = time.perf_counter() - t0
        self.assertEqual(report["overall_benchmark_accuracy_pct"], 100.0)
        self.assertLess(elapsed, 2.0)

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "evidence"
            fixture = Path(__file__).resolve().parent / "fixtures" / "02_pure_text_duplicate.txt"
            run_forensic_audit(fixture, output_dir=out_dir)
            ok, count, _ = verify_audit_ledger(out_dir / "immutable_audit_ledger.jsonl")
            self.assertTrue(ok)
            self.assertEqual(count, 1)

if __name__ == "__main__":
    unittest.main()