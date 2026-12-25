"""Permanent regression tests for General Forensic Reasoning (v2.2.0):
1. Evidence-based reversal matching (without hardcoding bank names or single keywords).
2. Transient posting-order timing offsets excluded from verified recoverable losses.
3. CBN fee tariff checks scoped strictly to bank fees, charges, commissions, and levies.
4. OCR space-split reference token reconstruction preventing false duplicate collisions.
"""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.forensic_reconciliation import infer_reversal_pairs
from iffie.ingestion_pipeline import ingest_document_to_ctl
from iffie.report_exporter import run_forensic_audit

class TestForensicReasoningV22(unittest.TestCase):
    def test_reversal_timing_offset_and_fee_scoped_cbn_validation(self) -> None:
        stmt = (
            "01-Dec-2025 000001251201083633794495515583 | Transfer to Friend 01-Dec-2025 12000.00 0.00 88000.00\n"
            "Ref: 0000012512010836337944955155831\n"
            "22-Dec-2025 000001251221 154709323cb9dd2259 | Airtime 22-Dec-2025 1000.00 0.00 87000.00\n"
            "Ref: 000001251221 154709323cb9dd22591\n"
            "22-Dec-2025 000001251221 1606456acc3d576b0d | Airtime 22-Dec-2025 1000.00 0.00 86000.00\n"
            "Ref: 000001251221 1606456acc3d576b0d1\n"
            "22-Dec-2025 POS Purchase Merchant X 22-Dec-2025 50000.00 0.00 86000.00\n"
            "Ref: 02005012221356290010710000000010712ISTR88C1\n"
            "22-Dec-2025 REV-POS Purchase Merchant X 22-Dec-2025 0.00 50000.00 136000.00\n"
            "Ref: 02005012221356290010710000000010712ISTR88C3\n"
            "22-Dec-2025 Replacement Transfer Merchant X 22-Dec-2025 50000.00 0.00 36000.00\n"
            "Ref: 0000012512221403543861535333451\n"
            "31-Dec-2025 CARD MAINTENANCE FEE 31-Dec-2025 50.00 0.00 35950.00\n"
            "Ref: FEE-001\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sf = t / "stmt.txt"
            sf.write_text(stmt, encoding="utf-8")

            _, recs = ingest_document_to_ctl(sf, source_bank="GENERIC_BANK")
            self.assertEqual(recs[1].reference, "000001251221154709323cb9dd22591")
            self.assertEqual(recs[2].reference, "0000012512211606456acc3d576b0d1")

            rev_hyps = infer_reversal_pairs(recs)
            self.assertEqual(len(rev_hyps), 1)
            self.assertEqual(rev_hyps[0]["hypothesis"], "CONFIRMED_OR_PROBABLE_REVERSAL")

            _, _, bundle = run_forensic_audit(sf, output_dir=t / "out")
            sc = bundle["summary_counts"]
            # Transient reversal posting-order swaps must NOT inflate true balance breaks
            self.assertEqual(sc["balance_breaks"], 0)
            # Reconstructed full references prevent false duplicate debit flag
            self.assertEqual(sc["duplicate_debit_candidates"], 0)
            # Only the 1 bank fee (CARD MAINTENANCE FEE) triggers CBN rule check—not the transfers/POS purchases
            self.assertEqual(sc["cbn_unverified_pending_rule"], 0)
            self.assertEqual(bundle["derived_interpretations"]["posting_order_timing_offsets"], 2)

if __name__ == "__main__":
    unittest.main()