"""Regression unit test enforcing 100% baseline accuracy on IFFIE v1.0.0."""
import unittest

from iffie.benchmark import run_v1_regression_benchmark

class TestRegressionBenchmark(unittest.TestCase):
    def test_v1_baseline_benchmark_passes_all_cases(self) -> None:
        report = run_v1_regression_benchmark()
        self.assertEqual(report["total_cases"], report["passed_cases"])
        self.assertEqual(report["overall_benchmark_accuracy_pct"], 100.0)

if __name__ == "__main__":
    unittest.main()