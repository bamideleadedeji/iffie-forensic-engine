"""Unit tests for Enriched Canonical Transaction Ledger (CTL v2)."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.report_exporter import run_forensic_audit

class TestCtlV2Enrichment(unittest.TestCase):
    def test_ctl_v2_populates_category_evidence_link_rule_and_status(self) -> None:
        stmt = (
            "01/12/2026\nOPENING\nCR NGN 10,000.00\nBAL NGN 10,000.00\n\n"
            "02/12/2026\nSMS ALERT CHARGE\nREF S01\nDR NGN 10.00\nBAL NGN 9,990.00\n"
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
            ctl = bundle["canonical_transaction_ledger"]
            self.assertEqual(ctl[0]["normalized_category"], "DEPOSIT_OR_INFLOW")
            self.assertTrue(str(ctl[0]["evidence_link_id"]).startswith("EVID-"))
            self.assertEqual(ctl[1]["normalized_category"], "FEE_OR_CHARGE")
            self.assertEqual(ctl[1]["applicable_rule_id"], "FPR/DIR/GEN/CIR/07/042")
            self.assertEqual(ctl[1]["investigation_status"], "EXCESS_CHARGE_FLAGGED")
            self.assertIn("EXCESS_CHARGE_CANDIDATE", ctl[1]["anomaly_flags"])

if __name__ == "__main__":
    unittest.main()