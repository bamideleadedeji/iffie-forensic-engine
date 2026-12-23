"""Permanent regression tests for DD/Mon/YYYY date formats and dash (-) zero-column placeholders."""
from pathlib import Path
import tempfile
import unittest

from iffie.ingestion_pipeline import ingest_document_to_ctl

class TestDashZeroColumnPairs(unittest.TestCase):
    def test_dd_slash_mon_yyyy_and_dash_zero_column_pairs_reconstruct_cleanly(self) -> None:
        stmt = (
            "12/May/2026 12/May/2026 REF1001 BANKNIP Inflow 500,000.00 - 541,878.42\n"
            "12/May/2026 12/May/2026 REF1002 Transfer Out - 440,000.00 101,878.42\n"
            "12/May/2026 12/May/2026 REF1003 STAMP DUTY - 50.00 101,828.42\n"
            "15/Jun/2026 15/Jun/2026 REF1004 SMS NOTIFICATION CHARGE - 25.80 101,802.62\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            fp = Path(tmp) / "may_jun_dash.txt"
            fp.write_text(stmt, encoding="utf-8")
            _, recs = ingest_document_to_ctl(fp, source_bank="GENERIC_BANK")
            self.assertEqual(len(recs), 4)
            self.assertEqual((recs[0].debit_ngn, recs[0].credit_ngn, recs[0].running_balance_ngn), ("0.00", "500000.00", "541878.42"))
            self.assertEqual((recs[1].debit_ngn, recs[1].credit_ngn, recs[1].balance_check), ("440000.00", "0.00", "PASS"))
            self.assertEqual((recs[2].debit_ngn, recs[2].credit_ngn, recs[2].balance_check), ("50.00", "0.00", "PASS"))
            self.assertEqual((recs[3].debit_ngn, recs[3].credit_ngn, recs[3].balance_check), ("25.80", "0.00", "PASS"))

if __name__ == "__main__":
    unittest.main()