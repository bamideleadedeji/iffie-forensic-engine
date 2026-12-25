"""Tests for Forensic Risk Summary and Court-Ready PDF / HTML Investigation Brief."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.litigation_pack import build_litigation_pack_files, compute_recovery_commission_schedule
from iffie.report_exporter import run_forensic_audit

class TestLitigationPack(unittest.TestCase):
    def test_recoverable_cbn_excess_and_valid_pdf_generated(self) -> None:
        raw_stmt = (
            "01/12/2026\n"
            "OPENING DEPOSIT\n"
            "CR NGN 10,000.00\n"
            "BAL NGN 10,000.00\n\n"
            "04/12/2026\n"
            "SMS ALERT CHARGE\n"
            "REF SMS1\n"
            "DR NGN 10.00\n"
            "BAL NGN 9,990.00\n\n"
            "11/12/2026\n"
            "SMS ALERT CHARGE\n"
            "REF SMS2\n"
            "DR NGN 10.00\n"
            "BAL NGN 9,980.00\n"
        )
        rules = [
            {
                "rule_id": "CBN-SMS-2020-001",
                "circular_number": "FPR/DIR/GEN/CIR/07/042",
                "charge_category": "SMS ALERT CHARGE",
                "effective_from": "2020-01-01",
                "effective_to": None,
                "max_fee_ngn": "4.00",
                "source_citation": "CBN Guide to Charges (Jan 2020), Sec. 10.6",
                "approval_status": "APPROVED",
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            stmt_fp = t / "stmt.txt"
            reg_fp = t / "reg.json"
            out_dir = t / "evidence"
            stmt_fp.write_text(raw_stmt, encoding="utf-8")
            reg_fp.write_text(json.dumps(rules), encoding="utf-8")

            _, _, bundle = run_forensic_audit(stmt_fp, registry_path=reg_fp, output_dir=out_dir)
            pdf_fp, html_fp, risk = build_litigation_pack_files(bundle, output_dir=out_dir)

            self.assertEqual(risk["forensic_severity_tier"], "HIGH")
            self.assertEqual(risk["verified_cbn_excess_count"], 2)
            self.assertEqual(risk["verified_cbn_excess_recoverable_ngn"], "11.40")
            self.assertTrue(pdf_fp.exists())
            self.assertTrue(html_fp.exists())
            pdf_bytes = pdf_fp.read_bytes()
            self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
            self.assertIn(b"NGN 11.40", pdf_bytes)
            self.assertIn(b"%%EOF", pdf_bytes)

    def test_commission_schedule_strictly_5_and_10_percent_only(self) -> None:
        bundle = {"summary_counts": {"total_credits_ngn": "1000000.00", "total_debits_ngn": "500000.00", "ctl_transactions": 50}}
        risk = {"verified_cbn_excess_recoverable_ngn": "1000.00", "balance_break_discrepancy_ngn": "50000.00"}

        sched5 = compute_recovery_commission_schedule(bundle, risk, selected_rate_pct="5")
        self.assertEqual(sched5["verified_recoverable_base_ngn"], "1000.00")
        self.assertEqual(sched5["selected_rate_pct"], "5%")
        self.assertEqual(sched5["consultant_commission_ngn"], "50.00")
        self.assertEqual(sched5["net_client_refund_ngn"], "950.00")
        self.assertEqual(len(sched5["calibrated_schedule_5_to_10_pct"]), 2)
        self.assertEqual([r["commission_rate_pct"] for r in sched5["calibrated_schedule_5_to_10_pct"]], ["5%", "10%"])

        sched10 = compute_recovery_commission_schedule(bundle, risk, selected_rate_pct="10")
        self.assertEqual(sched10["consultant_commission_ngn"], "100.00")
        self.assertEqual(sched10["net_client_refund_ngn"], "900.00")

if __name__ == "__main__":
    unittest.main()