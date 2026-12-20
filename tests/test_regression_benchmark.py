"""Tests for empirical real-statement corpus benchmark & release-over-release regression tracking."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.benchmark import evaluate_real_statement_corpus, init_corpus_workspace

class TestEmpiricalBenchmark(unittest.TestCase):
    def test_init_corpus_creates_schema_without_synthetic_statements(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "corpus"
            schema_fp = init_corpus_workspace(cdir)
            self.assertTrue(schema_fp.exists())
            empty_res = evaluate_real_statement_corpus(cdir, history_path=None)
            self.assertEqual(empty_res["status"], "EMPTY_CORPUS")
            self.assertEqual(empty_res["statements_evaluated"], 0)

    def test_tracks_release_over_release_accuracy_and_flags_regression(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            cdir = t / "real_corpus"
            cdir.mkdir()
            hist_fp = t / "benchmark_history.jsonl"

            stmt_fp = cdir / "client_a.csv"
            stmt_fp.write_text(
                "Date,Description,Debit,Credit,Balance\n"
                "2026-12-01,OPENING,0.00,10000.00,10000.00\n"
                "2026-12-02,TRANSFER,2000.00,0.00,8000.00\n",
                encoding="utf-8",
            )
            (cdir / "manifest.json").write_text(
                json.dumps({"client_a.csv": {"ctl_transactions": 2, "balance_breaks": 0}}),
                encoding="utf-8",
            )

            r1 = evaluate_real_statement_corpus(cdir, release_tag="v1.1.0", history_path=hist_fp)
            self.assertEqual(r1["manifest_accuracy_pct"], 100.0)
            self.assertEqual(r1["regression_status"], "BASELINE_RECORDED")

            r2 = evaluate_real_statement_corpus(cdir, release_tag="v2.0.0-alpha", history_path=hist_fp)
            self.assertEqual(r2["manifest_accuracy_pct"], 100.0)
            self.assertEqual(r2["regression_status"], "IMPROVED_OR_STABLE")

            # Simulate a manifest expectation mismatch in a candidate build to verify regression alert
            (cdir / "manifest.json").write_text(
                json.dumps({"client_a.csv": {"ctl_transactions": 99, "balance_breaks": 0}}),
                encoding="utf-8",
            )
            r3 = evaluate_real_statement_corpus(cdir, release_tag="v2.0.0-bad", history_path=hist_fp)
            self.assertEqual(r3["manifest_accuracy_pct"], 0.0)
            self.assertEqual(r3["regression_status"], "REGRESSION_DETECTED")

if __name__ == "__main__":
    unittest.main()