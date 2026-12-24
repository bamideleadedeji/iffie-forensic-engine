"""Permanent regression tests for Charging Units (PER_MESSAGE denominator),
Slash-Month Dates (%d/%b/%Y), and Page-Footer Dash-Zero Column Pairs.
"""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.cbn_validator import validate_against_cbn_rules
from iffie.ingestion_pipeline import ingest_document_to_ctl
from iffie.litigation_pack import build_litigation_pack_files
from iffie.report_exporter import run_forensic_audit

class TestChargingUnitsAndSlashDates(unittest.TestCase):
    def test_periodic_sms_without_message_count_emits_insufficient_evidence_not_false_refund(self) -> None:
        stmt = (
            "06/May/2026 06/May/2026 2911676294 - SMS NOTIFICATION CHARGE FOR 2026 April 1ST-7TH April 2026 - NGN - 70.95 17,432.25\n"
            "06/May/2026 07/May/2026 2915247261 - SMS NOTIFICATION CHARGE FOR 2026 April 15TH-21ST April 2026 - NGN - 32.25 14,393.55\n1\n"
        )
        rules = [{
            "rule_id": "CBN-SMS-2020-001",
            "circular_number": "FPR/DIR/GEN/CIR/07/042",
            "charge_category": "SMS ALERT CHARGE",
            "effective_from": "2020-01-01",
            "effective_to": None,
            "max_fee_ngn": "4.00",
            "charging_unit": "PER_MESSAGE",
            "evidence_required": "Number of SMS alerts delivered during the billing period",
            "source_citation": "CBN Guide to Charges (Jan 2020), Sec. 10.6",
            "approval_status": "APPROVED",
        }]
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sf = t / "may_sms.txt"
            rf = t / "reg.json"
            sf.write_text(stmt, encoding="utf-8")
            rf.write_text(json.dumps(rules), encoding="utf-8")

            _, recs = ingest_document_to_ctl(sf, source_bank="GENERIC_BANK")
            self.assertEqual(len(recs), 2)
            # Page-footer trailing page number '1' did not break extraction of the last transaction
            self.assertEqual((recs[1].debit_ngn, recs[1].running_balance_ngn), ("32.25", "14393.55"))

            _, _, bundle = run_forensic_audit(sf, registry_path=rf, output_dir=t / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=t / "ev")
            self.assertEqual(risk["verified_cbn_excess_recoverable_ngn"], "0.00")
            statuses = [f["verification_status"] for f in bundle["forensic_findings"]]
            self.assertTrue(any(s.startswith("INSUFFICIENT_EVIDENCE") for s in statuses))

    def test_explicit_message_count_verifies_per_message_excess_accurately(self) -> None:
        stmt = (
            "08/Jun/2026 08/Jun/2026 REF899 OPENING DEPOSIT 9,000.00 - 9,000.00\n09/Jun/2026 09/Jun/2026 REF900 SMS ALERT CHARGE (2 MESSAGES) - 10.00 8,990.00\n"
        )
        rules = [{
            "rule_id": "CBN-SMS-2020-001",
            "circular_number": "FPR/DIR/GEN/CIR/07/042",
            "charge_category": "SMS ALERT CHARGE",
            "effective_from": "2020-01-01",
            "effective_to": None,
            "max_fee_ngn": "4.00",
            "charging_unit": "PER_MESSAGE",
            "evidence_required": "Number of SMS alerts delivered during the billing period",
            "source_citation": "CBN Guide to Charges (Jan 2020), Sec. 10.6",
            "approval_status": "APPROVED",
        }]
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sf = t / "jun_sms.txt"
            rf = t / "reg.json"
            sf.write_text(stmt, encoding="utf-8")
            rf.write_text(json.dumps(rules), encoding="utf-8")

            _, _, bundle = run_forensic_audit(sf, registry_path=rf, output_dir=t / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=t / "ev")
            # 2 messages * NGN 4.00 = NGN 8.00 cap -> NGN 10.00 - NGN 8.00 = NGN 2.00 verified excess
            self.assertEqual(risk["verified_cbn_excess_recoverable_ngn"], "2.00")

if __name__ == "__main__":
    unittest.main()
