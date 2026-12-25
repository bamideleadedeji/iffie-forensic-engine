"""Permanent regression tests for LEGALLY_INDETERMINATE evidentiary classification."""
from pathlib import Path
import tempfile
import unittest

from iffie.cbn_validator import validate_against_cbn_rules
from iffie.ingestion_pipeline import CanonicalRecord, classify_normalized_category

def _mk_fee(desc: str, debit: str) -> CanonicalRecord:
    return CanonicalRecord(
        tx_date_raw="06-May-2026",
        value_date_raw="06-May-2026",
        description=desc,
        debit_ngn=debit,
        credit_ngn="0.00",
        running_balance_ngn="49900.00",
        reference="REF99",
        channel="FEE_OR_TAX",
        source_bank="GENERIC_BANK",
        source_file="stmt.pdf",
        source_sha256="f" * 64,
        doc_tier="SEMI_STRUCTURED",
        extraction_strategy="TEXT_STREAM",
        extraction_rules_applied=("RULE_1",),
        ocr_confidence=None,
        page_no=1,
        line_span="1-1",
        raw_text=desc,
        balance_check="PASS",
        normalized_category=classify_normalized_category(desc, debit, "0.00"),
    )

class TestLegallyIndeterminateStatus(unittest.TestCase):
    def test_missing_denominator_and_unmapped_fee_emit_legally_indeterminate(self) -> None:
        recs = [
            _mk_fee("SMS NOTIFICATION CHARGE FOR APRIL 2026", "70.95"),
            _mk_fee("UPSL CHARGES", "26.88"),
        ]
        findings = validate_against_cbn_rules(recs)
        statuses = [f.verification_status for f in findings]
        self.assertEqual(len(statuses), 2)
        self.assertTrue(all(s.startswith("LEGALLY_INDETERMINATE") for s in statuses))

if __name__ == "__main__":
    unittest.main()