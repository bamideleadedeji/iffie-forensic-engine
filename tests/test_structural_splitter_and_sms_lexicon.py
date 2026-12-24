"""Permanent regression tests for Structural-Only Narration Splitting, PASS-Anchored Continuity,
and SMS Regulatory Concept Lexicon (passing the 4-Question Architectural Gate).
"""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.cbn_validator import validate_against_cbn_rules
from iffie.ingestion_pipeline import CanonicalRecord, ingest_document_to_ctl
from iffie.report_exporter import run_forensic_audit

class TestStructuralSplitterAndSmsLexicon(unittest.TestCase):
    def test_structural_ref_terminator_splits_column_major_ocr_without_keywords(self) -> None:
        col_ocr = (
            "16-Mar-2026\n17-Mar-2026\n"
            "16-Mar-2026\n17-Mar-2026\n"
            "Merchant Alpha Purchase Ref: ABC123456789\n"
            "Merchant Beta Settlement Ref: XYZ987654321\n"
            "500.00\n1200.00\n"
            "0.00\n0.00\n"
            "9500.00\n8300.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "col_struct.txt"
            fp.write_text(col_ocr, encoding="utf-8")
            _, recs = ingest_document_to_ctl(fp, source_bank="GENERIC_BANK")
            self.assertEqual(len(recs), 2)
            self.assertIn("Merchant Alpha Purchase", recs[0].description)
            self.assertIn("Merchant Beta Settlement", recs[1].description)

    def test_sms_notification_charge_maps_to_approved_sms_alert_rule(self) -> None:
        rec = CanonicalRecord(
            tx_date_raw="30-Mar-2026",
            value_date_raw="30-Mar-2026",
            description="SMS NOTIFICATION CHARGE (1 MESSAGE) FOR NOVEMBER 2025",
            debit_ngn="50.00",
            credit_ngn="0.00",
            running_balance_ngn="22426.62",
            reference="SMS-001",
            channel="FEE_OR_TAX",
            source_bank="GENERIC_BANK",
            source_file="stmt.pdf",
            source_sha256="d" * 64,
            doc_tier="TIER_1",
            extraction_strategy="NATIVE",
            extraction_rules_applied=("RULE_1",),
            ocr_confidence=None,
            page_no=1,
            line_span="1-1",
            raw_text="SMS NOTIFICATION CHARGE (1 MESSAGE) FOR NOVEMBER 2025",
            balance_check="PASS",
            normalized_category="FEE_OR_CHARGE",
        )
        rules = [{
            "rule_id": "CBN-SMS-2020-001",
            "circular_number": "FPR/DIR/GEN/CIR/07/042",
            "charge_category": "SMS ALERT CHARGE",
            "effective_from": "2020-01-01",
            "effective_to": None,
            "max_fee_ngn": "4.00",
            "source_citation": "CBN Guide to Charges (Jan 2020), Sec. 10.6",
            "approval_status": "APPROVED",
        }]
        with tempfile.TemporaryDirectory() as tmp:
            rf = Path(tmp) / "reg.json"
            rf.write_text(json.dumps(rules), encoding="utf-8")
            findings = validate_against_cbn_rules([rec], registry_path=rf)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].finding_type, "EXCESS_CHARGE_CANDIDATE")
            self.assertIn("6Q_PROOF=", findings[0].evidence_detail)

if __name__ == "__main__":
    unittest.main()