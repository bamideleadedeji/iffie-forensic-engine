"""Part 3 tests: approval-gated and date-effective CBN rule validation."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.cbn_validator import validate_against_cbn_rules
from iffie.ingestion_pipeline import ingest_document_to_ctl


class TestCbnRuleGovernance(unittest.TestCase):
    def test_pending_and_out_of_date_rules_never_fire(self) -> None:
        raw_stmt = (
            "15/03/2025\n"
            "TEST TRANSFER FEE\n"
            "DR NGN 150.00\n"
            "BAL NGN 9,850.00\n"
        )
        rules = [
            {
                "rule_id": "R-PENDING",
                "circular_number": "SAMPLE-CIRC-001",
                "charge_category": "TEST TRANSFER FEE",
                "effective_from": "2025-01-01",
                "effective_to": None,
                "max_fee_ngn": "50.00",
                "source_citation": "Test fixture only",
                "approval_status": "PENDING",
            },
            {
                "rule_id": "R-FUTURE",
                "circular_number": "SAMPLE-CIRC-002",
                "charge_category": "TEST TRANSFER FEE",
                "effective_from": "2026-05-01",
                "effective_to": None,
                "max_fee_ngn": "50.00",
                "source_citation": "Test fixture only",
                "approval_status": "APPROVED",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            stmt_fp = Path(tmp) / "stmt.txt"
            reg_fp = Path(tmp) / "registry.json"
            stmt_fp.write_text(raw_stmt, encoding="utf-8")
            reg_fp.write_text(json.dumps(rules), encoding="utf-8")
            _, records = ingest_document_to_ctl(stmt_fp)
            findings = validate_against_cbn_rules(records, registry_path=reg_fp)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].verification_status, "LEGALLY_INDETERMINATE — Pending Approved CBN Rule")

    def test_approved_in_window_rule_flags_excess_debit(self) -> None:
        raw_stmt = (
            "18/12/2026\n"
            "TEST TRANSFER FEE\n"
            "DR NGN 150.00\n"
            "BAL NGN 9,850.00\n"
        )
        rules = [
            {
                "rule_id": "R-ACTIVE",
                "circular_number": "SAMPLE-CIRC-003",
                "charge_category": "TEST TRANSFER FEE",
                "effective_from": "2026-05-01",
                "effective_to": None,
                "max_fee_ngn": "50.00",
                "source_citation": "Test fixture only",
                "approval_status": "APPROVED",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            stmt_fp = Path(tmp) / "stmt.txt"
            reg_fp = Path(tmp) / "registry.json"
            stmt_fp.write_text(raw_stmt, encoding="utf-8")
            reg_fp.write_text(json.dumps(rules), encoding="utf-8")
            _, records = ingest_document_to_ctl(stmt_fp)
            findings = validate_against_cbn_rules(records, registry_path=reg_fp)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].finding_type, "EXCESS_CHARGE_CANDIDATE")
            self.assertEqual(findings[0].verification_status, "VERIFIED_AGAINST_APPROVED_RULE")
            self.assertIn("SAMPLE-CIRC-003", findings[0].rule_citation)


if __name__ == "__main__":
    unittest.main()