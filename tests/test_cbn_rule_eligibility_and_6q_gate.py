"""Permanent regression tests for the CBN Rule Eligibility Layer & 6-Question Evidentiary Gate."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.cbn_validator import classify_rule_eligibility, validate_against_cbn_rules
from iffie.ingestion_pipeline import CanonicalRecord
from iffie.litigation_pack import build_litigation_pack_files
from iffie.report_exporter import run_forensic_audit

def _mk_rec(desc: str, debit: str = "0.00", credit: str = "0.00", cat: str = "PAYMENT_OR_TRANSFER") -> CanonicalRecord:
    return CanonicalRecord(
        tx_date_raw="15-Jan-2026",
        value_date_raw="15-Jan-2026",
        description=desc,
        debit_ngn=debit,
        credit_ngn=credit,
        running_balance_ngn="10000.00",
        reference="REF123",
        channel="TRANSFER",
        source_bank="UNSPECIFIED",
        source_file="stmt.pdf",
        source_sha256="a" * 64,
        doc_tier="TIER_1",
        extraction_strategy="NATIVE",
        extraction_rules_applied=("RULE_1",),
        ocr_confidence=None,
        page_no=1,
        line_span="1-1",
        raw_text=desc,
        balance_check="PASS",
        normalized_category=cat,
    )

class TestRuleEligibilityAnd6QGate(unittest.TestCase):
    def test_rule_eligibility_layer_separates_cbn_levy_and_non_fee(self) -> None:
        self.assertEqual(classify_rule_eligibility(_mk_rec("POS Purchase Merchant", debit="5000.00"))[0], "INELIGIBLE_NON_FEE")
        self.assertEqual(classify_rule_eligibility(_mk_rec("Transfer to Friend", debit="3000.00"))[0], "INELIGIBLE_NON_FEE")
        self.assertEqual(classify_rule_eligibility(_mk_rec("Salary Credit", credit="250000.00"))[0], "INELIGIBLE_NON_FEE")
        self.assertEqual(classify_rule_eligibility(_mk_rec("SMS ALERT CHARGE", debit="4.00", cat="FEE_OR_CHARGE"))[0], "ELIGIBLE_CBN_TARIFF")
        self.assertEqual(classify_rule_eligibility(_mk_rec("CARD MAINTENANCE FEE", debit="50.00", cat="FEE_OR_CHARGE"))[0], "ELIGIBLE_CBN_TARIFF")
        self.assertEqual(classify_rule_eligibility(_mk_rec("VAT on CARD MAINTENANCE FEE", debit="3.75", cat="STATUTORY_LEVY"))[0], "ELIGIBLE_STATUTORY_LEVY")
        self.assertEqual(classify_rule_eligibility(_mk_rec("Govt Levy (FIRS) - EMT", debit="50.00", cat="STATUTORY_LEVY"))[0], "ELIGIBLE_STATUTORY_LEVY")

    def test_six_question_evidentiary_gate_attached_to_verified_excess(self) -> None:
        raw_stmt = (
            "01/12/2026\nOPENING\nCR NGN 10,000.00\nBAL NGN 10,000.00\n\n"
            "04/12/2026\nSMS ALERT CHARGE\nREF SMS1\nDR NGN 10.00\nBAL NGN 9,990.00\n"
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
            t = Path(tmp)
            sf = t / "stmt.txt"
            rf = t / "reg.json"
            sf.write_text(raw_stmt, encoding="utf-8")
            rf.write_text(json.dumps(rules), encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, registry_path=rf, output_dir=t / "ev")
            findings = bundle["forensic_findings"]
            self.assertEqual(len(findings), 1)
            self.assertIn("6Q_PROOF=", findings[0]["evidence_detail"])
            for q_key in ("Q1_transaction_and_sha256", "Q2_applicable_regulation", "Q3_effective_date_verified", "Q4_max_lawful_charge_ngn", "Q5_actual_charged_ngn", "Q6_recoverable_excess_calculation"):
                self.assertIn(q_key, findings[0]["evidence_detail"])

if __name__ == "__main__":
    unittest.main()