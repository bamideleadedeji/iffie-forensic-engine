"""Tests for empirical real-statement corpus benchmark (zero synthetic fixtures)."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.benchmark import evaluate_real_statement_corpus

class TestEmpiricalBenchmark(unittest.TestCase):
    def test_empty_or_missing_corpus_returns_explicit_status_without_fake_data(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing_dir = Path(tmp) / "missing_corpus"
            res = evaluate_real_statement_corpus(missing_dir)
            self.assertEqual(res["benchmark_mode"], "EMPIRICAL_REAL_CORPUS_ONLY")
            self.assertEqual(res["status"], "NO_CORPUS_DIRECTORY")
            self.assertEqual(res["statements_evaluated"], 0)

    def test_evaluates_investigator_supplied_corpus_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cdir = Path(tmp) / "real_corpus"
            cdir.mkdir()
            stmt_fp = cdir / "client_sample.csv"
            stmt_fp.write_text(
                "Date,Description,Debit,Credit,Balance\n"
                "2026-12-01,OPENING,0.00,10000.00,10000.00\n"
                "2026-12-02,TRANSFER,2000.00,0.00,8000.00\n",
                encoding="utf-8",
            )
            (cdir / "manifest.json").write_text(
                json.dumps({"client_sample.csv": {"ctl_transactions": 2, "balance_breaks": 0}}),
                encoding="utf-8",
            )
            res = evaluate_real_statement_corpus(cdir)
            self.assertEqual(res["statements_evaluated"], 1)
            self.assertEqual(res["manifest_accuracy_pct"], 100.0)

if __name__ == "__main__":
    unittest.main()