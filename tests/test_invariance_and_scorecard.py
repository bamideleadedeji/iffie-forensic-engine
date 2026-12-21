"""Unit tests for Document Invariance & 5-Phase Validation Scorecard."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.benchmark import evaluate_real_statement_corpus
from iffie.invariance_tester import run_document_invariance_suite

class TestInvarianceAndScorecard(unittest.TestCase):
    def test_document_invariance_across_four_presentation_variants(self) -> None:
        stmt = (
            "01/12/2026\nOPENING BALANCE\nCR NGN 50,000.00\nBAL NGN 50,000.00\n\n"
            "02/12/2026\nSMS ALERT CHARGE\nREF S01\nDR NGN 10.00\nBAL NGN 49,990.00\n\n"
            "03/12/2026\nNIP TRANSFER TO SUPPLIER\nREF T02\nDR NGN 15,000.00\nBAL NGN 34,990.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "source_stmt.txt"
            fp.write_text(stmt, encoding="utf-8")
            inv = run_document_invariance_suite(fp, source_bank="TEST_BANK")
            self.assertEqual(inv["variants_tested"], 4)
            self.assertEqual(inv["variants_matched"], 4)
            self.assertEqual(inv["invariance_match_rate_pct"], 100.0)

    def test_five_phase_scorecard_recorded_in_corpus_benchmark(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            cdir = t / "corpus"
            cdir.mkdir()
            sf = cdir / "bank_a.csv"
            sf.write_text(
                "Date,Description,Debit,Credit,Balance\n"
                "2026-12-01,OPENING,0.00,20000.00,20000.00\n"
                "2026-12-02,TRANSFER,5000.00,0.00,15000.00\n",
                encoding="utf-8",
            )
            (cdir / "manifest.json").write_text(
                json.dumps({
                    "bank_a.csv": {
                        "expected_doc_class": "STRUCTURED_TABULAR",
                        "ctl_transactions": 2,
                        "balance_breaks": 0,
                    }
                }),
                encoding="utf-8",
            )
            rep = evaluate_real_statement_corpus(cdir, release_tag="v2.1.0", history_path=t / "hist.jsonl")
            sc = rep["five_phase_validation_scorecard"]
            self.assertEqual(sc["phase_1_structural_classification_accuracy_pct"], 100.0)
            self.assertEqual(sc["phase_3_ctl_invariance_match_rate_pct"], 100.0)
            self.assertEqual(sc["phase_5_manifest_forensic_accuracy_pct"], 100.0)

if __name__ == "__main__":
    unittest.main()