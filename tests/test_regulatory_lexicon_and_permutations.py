"""Permanent regression tests for Regulatory Lexicon (Statutory Aliases) & Local Permutation Continuity."""
from pathlib import Path
import tempfile
import unittest

from iffie.cbn_validator import classify_rule_eligibility
from iffie.ingestion_pipeline import CanonicalRecord
from iffie.report_exporter import run_forensic_audit

def _rec(desc: str, debit: str = "50.00") -> CanonicalRecord:
    return CanonicalRecord(
        tx_date_raw="05-Jan-2026",
        value_date_raw="05-Jan-2026",
        description=desc,
        debit_ngn=debit,
        credit_ngn="0.00",
        running_balance_ngn="1000.00",
        reference="REF01",
        channel="FEE_OR_TAX",
        source_bank="UNSPECIFIED",
        source_file="stmt.pdf",
        source_sha256="c" * 64,
        doc_tier="TIER_1",
        extraction_strategy="NATIVE",
        extraction_rules_applied=("RULE_1",),
        ocr_confidence=None,
        page_no=1,
        line_span="1-1",
        raw_text=desc,
        balance_check="PASS",
        normalized_category="FEE_OR_CHARGE",
    )

class TestRegulatoryLexiconAndPermutations(unittest.TestCase):
    def test_statutory_lexicon_maps_emt_variants_and_stamp_duty_to_statutory_levy(self) -> None:
        for label in ("EMT CHARGE - Transfer", "Govt Levy (FIRS) - EMT", "STAMP DUTY - Transfer", "EMTL Levy"):
            elig, _ = classify_rule_eligibility(_rec(label))
            self.assertEqual(elig, "ELIGIBLE_STATUTORY_LEVY", f"Failed on {label}")

    def test_local_permutation_window_resolves_out_of_order_posting_and_keeps_genuine_break(self) -> None:
        # 1. Opening 73668.98
        # 2-3. Swapped pair: Transfer 10000 -> bal 63618.98, EMT CHARGE 50 -> bal 73618.98 (valid permutation: EMT first -> 73618.98, Transfer second -> 63618.98)
        # 4. Genuine unexplained break: Debit 1000 -> bal 50000.00 (off by 12618.98!)
        raw_stmt = (
            "2026-01-02\nOPENING\nCR NGN 73,668.98\nBAL NGN 73,668.98\n\n"
            "2026-01-05\nTRANSFER TO BENEFICIARY\nREF T1\nDR NGN 10,000.00\nBAL NGN 63,618.98\n\n"
            "2026-01-05\nEMT CHARGE - TRANSFER\nREF T2\nDR NGN 50.00\nBAL NGN 73,618.98\n\n"
            "2026-01-06\nUNEXPLAINED DEBIT\nREF T3\nDR NGN 1,000.00\nBAL NGN 50,000.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sf = t / "perm.txt"
            sf.write_text(raw_stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, output_dir=t / "ev")
            sc = bundle["summary_counts"]
            # Only the 1 genuine unexplained break remains unresolved; the swapped pair is explained!
            self.assertEqual(sc["balance_breaks"], 1)
            # EMT CHARGE is routed as statutory levy, never unverified CBN bank fee
            self.assertEqual(sc["cbn_unverified_pending_rule"], 0)

if __name__ == "__main__":
    unittest.main()