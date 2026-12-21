"""Permanent regression tests for Line-Role Classifier & Balance Arithmetic Resolver.

Built from empirical structural patterns exposed during real-statement validation:
1. Statement period header ranges (DD-MMM-YYYY to DD-MMM-YYYY) & footers filtered out.
2. Row-major OCR lines carrying bare 3-number triplets (Debit, Credit, Balance) without DR/CR words.
3. Mathematical Balance Arithmetic Resolver auto-detecting swapped (Credit, Debit, Balance) columns.
4. Column-major vertical OCR pages (all dates, then narrations, then debits, credits, balances).
"""
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest

from iffie.ingestion_pipeline import (
    ingest_document_to_ctl,
    resolve_triplet_with_balance_arithmetic,
)

class TestBalanceArithmeticResolver(unittest.TestCase):
    def test_balance_arithmetic_resolver_handles_standard_and_swapped_triplets(self) -> None:
        dr, cr, bal, order, rule = resolve_triplet_with_balance_arithmetic(
            Decimal("12000.00"), Decimal("0.00"), Decimal("32566.91"), Decimal("44566.91")
        )
        self.assertEqual((dr, cr, bal, order, rule), (Decimal("12000.00"), Decimal("0.00"), Decimal("32566.91"), "DR_CR_BAL", "BALANCE_ARITHMETIC_DR_CR_BAL"))

        # Swapped (Credit=50000, Debit=0, Balance=52466.91) from prev_bal=2466.91
        dr2, cr2, bal2, order2, rule2 = resolve_triplet_with_balance_arithmetic(
            Decimal("50000.00"), Decimal("0.00"), Decimal("52466.91"), Decimal("2466.91")
        )
        self.assertEqual((dr2, cr2, bal2, order2, rule2), (Decimal("0.00"), Decimal("50000.00"), Decimal("52466.91"), "CR_DR_BAL", "BALANCE_ARITHMETIC_CR_DR_BAL"))

    def test_row_major_ocr_triplets_and_metadata_filtering(self) -> None:
        ocr_text = (
            "01-Dec-2025 to 31-Dec-2025 0000000000\n"
            "Savings - Regular\n"
            "44,566.91\n668,557.16\n647,709.23\n23,718.98\n"
            "|_ Trans Date | Narration | Value Date | Debit] Credit] Balance!\n"
            "01-Dec-2025 REF1001 | Transfer Out 01-Dec-2025 12000.00 0.00 32566.91\n"
            "Ref: REF1001\n"
            "09-Dec-2025 BANKNIP Inflow 09-Dec-2025 0.00 50000.00 82566.91\n"
            "Ref: REF1002\n"
            "10-Dec-2025 Govt Levy EMT 10-Dec-2025 50.00 0.00 82516.91\n"
            "Ref: REF1003\n"
            "For Further enquiries, please send an email to customercare@bank.com\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "ocr_row_major.txt"
            fp.write_text(ocr_text, encoding="utf-8")
            _, recs = ingest_document_to_ctl(fp, source_bank="TEST_BANK")
            self.assertEqual(len(recs), 3)
            self.assertEqual(recs[0].debit_ngn, "12000.00")
            self.assertEqual(recs[0].running_balance_ngn, "32566.91")
            self.assertEqual(recs[1].credit_ngn, "50000.00")
            self.assertEqual(recs[1].balance_check, "PASS")
            self.assertEqual(recs[2].debit_ngn, "50.00")
            self.assertEqual(recs[2].balance_check, "PASS")

    def test_column_major_vertical_ocr_page_reconstruction(self) -> None:
        col_ocr = (
            "29-Dec-2025\n31-Dec-2025\n"
            "29-Dec-2025\n31-Dec-2025\n"
            "01-Dec-2025 to 31-Dec-2025\n"
            "CARD MAINTENANCE FEE Q4 Ref: FEE01\n"
            "VAT ON CARD MAINTENANCE FEE Ref: VAT01\n"
            "50.00\n3.75\n"
            "0.00\n0.00\n"
            "23772.73\n23768.98\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "ocr_col_major.txt"
            fp.write_text(col_ocr, encoding="utf-8")
            _, recs = ingest_document_to_ctl(fp, source_bank="TEST_BANK")
            self.assertEqual(len(recs), 2)
            self.assertEqual(recs[0].debit_ngn, "50.00")
            self.assertEqual(recs[1].debit_ngn, "3.75")
            self.assertEqual(recs[1].balance_check, "PASS")

if __name__ == "__main__":
    unittest.main()