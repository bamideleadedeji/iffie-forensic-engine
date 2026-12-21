"""Unit tests for Confidence Analytics & Institutional KPI Dashboard."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.case_manager import seal_investigation_case
from iffie.kpi_analytics import compute_confidence_distribution, compute_institutional_kpis
from iffie.report_exporter import run_forensic_audit

class TestKpiAnalytics(unittest.TestCase):
    def test_confidence_distribution_reflects_actual_ctl_metrics(self) -> None:
        stmt = (
            "01/12/2026\nOPENING\nCR NGN 10,000.00\nBAL NGN 10,000.00\n\n"
            "02/12/2026\nSMS ALERT CHARGE\nDR NGN 10.00\nBAL NGN 9,990.00\n"
        )
        rules = [
            {
                "rule_id": "CBN-SMS-2020-001",
                "circular_number": "FPR/DIR/GEN/CIR/07/042",
                "charge_category": "SMS ALERT CHARGE",
                "effective_from": "2020-01-01",
                "effective_to": None,
                "max_fee_ngn": "4.00",
                "source_citation": "CBN Guide to Charges Sec 10.6",
                "approval_status": "APPROVED",
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sf = t / "stmt.txt"
            rf = t / "rules.json"
            sf.write_text(stmt, encoding="utf-8")
            rf.write_text(json.dumps(rules), encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, registry_path=rf, output_dir=t / "out")
            conf = bundle["confidence_analytics"]
            self.assertEqual(conf["parser_completeness_pct"], 100.0)
            self.assertEqual(conf["balance_verification_pct"], 100.0)
            self.assertEqual(conf["rule_coverage_pct"], 100.0)

    def test_institutional_kpis_aggregate_audits_and_sealed_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            ev = t / "evidence"
            sf = t / "stmt.txt"
            sf.write_text("01/12/2026\nOPENING\nCR NGN 5,000.00\nBAL NGN 5,000.00\n", encoding="utf-8")
            json_fp, _, _ = run_forensic_audit(sf, output_dir=ev)
            seal_investigation_case(
                case_id="CASE-KPI-01",
                customer_name="CLIENT_KPI",
                investigator="AUDITOR",
                accounts_covered=["ACCT-1"],
                evidence_sha256_list=["c" * 64],
                final_report_path=json_fp,
                vault_dir=ev,
            )
            kpis = compute_institutional_kpis(ev)
            self.assertEqual(kpis["statements_processed"], 1)
            self.assertEqual(kpis["sealed_investigation_cases"], 1)

if __name__ == "__main__":
    unittest.main()