"""Permanent regression tests for Semantic Transaction Origin Classification.

Proves that customer-initiated transfers containing words like 'church maintenance',
'generator maintenance', or 'office maintenance' in the customer's personal memo
classify as INELIGIBLE_NON_FEE (NGN 0.00 recoverable), while genuine bank-imposed
'Account Maintenance Charge' entries classify as ELIGIBLE_CBN_TARIFF.
"""
import unittest

from iffie.cbn_validator import classify_rule_eligibility
from iffie.ingestion_pipeline import CanonicalRecord, classify_normalized_category

def _mk(desc: str, debit: str = "14537.00") -> CanonicalRecord:
    cat = classify_normalized_category(desc, debit, "0.00")
    return CanonicalRecord(
        tx_date_raw="26-Nov-2025",
        value_date_raw="26-Nov-2025",
        description=desc,
        debit_ngn=debit,
        credit_ngn="0.00",
        running_balance_ngn="41310.82",
        reference="000061490026",
        channel="UNCLASSIFIED",
        source_bank="UNSPECIFIED",
        source_file="stmt.pdf",
        source_sha256="e" * 64,
        doc_tier="SEMI_STRUCTURED",
        extraction_strategy="TEXT_STREAM",
        extraction_rules_applied=("RULE_1",),
        ocr_confidence=None,
        page_no=17,
        line_span="30-32",
        raw_text=desc,
        balance_check="PASS",
        normalized_category=cat,
    )

class TestTransactionOriginClassification(unittest.TestCase):
    def test_customer_transfer_with_maintenance_memo_is_ineligible_non_fee(self) -> None:
        for memo in (
            "26-Nov-2025 S95944609 FBNMOBILE:JEGEDE GBENG/church s maintenance money Ref000061490026 26-Nov-2025 14,537.00 0.00 41,310.82",
            "15-Dec-2025 S11223344 FIP:MB:GTB/ADEBAYO/generator maintenance expense Ref000011223344 15-Dec-2025 25,000.00 0.00 50,000.00",
            "20-Jan-2026 S55667788 OneBank Transfer to Vendor office maintenance Ref011223344556 20-Jan-2026 12,000.00 0.00 38,000.00",
        ):
            elig, _ = classify_rule_eligibility(_mk(memo))
            self.assertEqual(elig, "INELIGIBLE_NON_FEE", f"Failed origin isolation on: {memo}")

    def test_bank_imposed_maintenance_and_transfer_charges_remain_eligible(self) -> None:
        for bank_fee in (
            "27-Nov-2025 S24386398 Account Maintenance Charge Ref27112025S24386398 27-Nov-2025 454.59 0.00 5,806.23",
            "27-Nov-2025 S24386399 FIP CHARGES Ref000934491363 27-Nov-2025 26.88 0.00 5,779.35",
        ):
            elig, _ = classify_rule_eligibility(_mk(bank_fee, debit="26.88"))
            self.assertEqual(elig, "ELIGIBLE_CBN_TARIFF", f"Missed bank fee on: {bank_fee}")

if __name__ == "__main__":
    unittest.main()