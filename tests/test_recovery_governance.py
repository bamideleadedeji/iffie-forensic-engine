"""Permanent regression tests for 4-Bucket Forensic Separation & Recovery Governance.

Enforces:
1. Unreconciled balance discrepancies and timing offsets NEVER inflate Verified Recoverable Base.
2. When Verified CBN Excess == NGN 0.00, 5% fee, 10% fee, and Net Client Refund are strictly NGN 0.00.
3. Only verified excess charges over approved CBN rules compute 5% and 10% schedules.
"""
from pathlib import Path
import tempfile
import unittest

from iffie.litigation_pack import build_litigation_pack_files

class TestRecoveryGovernance(unittest.TestCase):
    def test_balance_discrepancy_alone_yields_zero_refund_and_zero_commission(self) -> None:
        bundle = {
            "generated_utc": "2026-12-22T12:00:00Z",
            "document_profile": {
                "source_file": "stmt.pdf",
                "source_sha256": "a" * 64,
                "doc_class": "SCANNED_IMAGE_PDF",
                "extraction_route": "OCR_THEN_SEMANTIC_PURE_TEXT_RECONSTRUCTION",
            },
            "statement_integrity": {"integrity_score_pct": 96.0, "integrity_verdict": "REQUIRES_MANUAL_REVIEW"},
            "summary_counts": {"ctl_transactions": 60, "total_debits_ngn": "668557.16", "total_credits_ngn": "647709.23", "balance_reconciled_pass": 52},
            "forensic_findings": [
                {
                    "finding_type": "RUNNING_BALANCE_BREAK",
                    "verification_status": "VERIFIED_ARITHMETIC",
                    "tx_date_raw": "22-Dec-2025",
                    "amount_ngn": "53439.00",
                    "rule_citation": "ARITHMETIC_IDENTITY",
                    "evidence_detail": "MISMATCH(expected=64333.14,actual=117772.14)",
                    "page_no": 3,
                    "line_span": "27-29",
                    "raw_text": "POS TEST",
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            _, _, risk = build_litigation_pack_files(bundle, output_dir=Path(tmp), selected_rate_pct="10")
            comm = risk["commission_schedule"]
            self.assertEqual(risk["balance_break_discrepancy_ngn"], "53439.00")
            self.assertEqual(comm["verified_recoverable_base_ngn"], "0.00")
            self.assertEqual(comm["consultant_commission_ngn"], "0.00")
            self.assertEqual(comm["net_client_refund_ngn"], "0.00")
            rates = [r["commission_rate_pct"] for r in comm["calibrated_schedule_5_to_10_pct"]]
            self.assertEqual(rates, ["5%", "10%"])

    def test_verified_cbn_excess_computes_strictly_5_and_10_percent(self) -> None:
        bundle = {
            "generated_utc": "2026-12-22T12:00:00Z",
            "document_profile": {
                "source_file": "fee_stmt.pdf",
                "source_sha256": "b" * 64,
                "doc_class": "SEARCHABLE_PDF",
                "extraction_route": "NATIVE_TEXT_EXTRACTION",
            },
            "statement_integrity": {"integrity_score_pct": 99.0, "integrity_verdict": "VERIFIED"},
            "summary_counts": {"ctl_transactions": 10, "total_debits_ngn": "1000.00", "total_credits_ngn": "5000.00", "balance_reconciled_pass": 9},
            "forensic_findings": [
                {
                    "finding_type": "EXCESS_CHARGE_CANDIDATE",
                    "verification_status": "VERIFIED_AGAINST_APPROVED_RULE",
                    "tx_date_raw": "15-Jan-2026",
                    "amount_ngn": "1000.00",
                    "rule_citation": "CBN-MAINT-001",
                    "evidence_detail": "Debit NGN 1000.00 exceeds approved cap NGN 200.00",
                    "page_no": 1,
                    "line_span": "10-12",
                    "raw_text": "ACCOUNT MAINTENANCE CHARGE",
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            _, _, risk = build_litigation_pack_files(bundle, output_dir=Path(tmp), selected_rate_pct="10")
            comm = risk["commission_schedule"]
            self.assertEqual(comm["verified_recoverable_base_ngn"], "800.00")
            self.assertEqual(comm["consultant_commission_ngn"], "80.00")
            self.assertEqual(comm["net_client_refund_ngn"], "720.00")
            sched = comm["calibrated_schedule_5_to_10_pct"]
            self.assertEqual(sched[0], {"commission_rate_pct": "5%", "consultant_fee_ngn": "40.00", "net_client_refund_ngn": "760.00"})
            self.assertEqual(sched[1], {"commission_rate_pct": "10%", "consultant_fee_ngn": "80.00", "net_client_refund_ngn": "720.00"})

if __name__ == "__main__":
    unittest.main()