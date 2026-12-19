"""Unit tests for approval-gated VAT and EMTL/Stamp Duty checks."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.ingestion_pipeline import ingest_document_to_ctl
from iffie.statutory_levy_checker import check_statutory_levies

class TestStatutoryLevies(unittest.TestCase):
    def test_unapproved_levy_marked_unverified_and_approved_threshold_checked(self) -> None:
        raw_stmt = (
            "05/12/2026\n"
            "SMALL TRANSFER\n"
            "REF TX1\n"
            "DR NGN 2,000.00\n"
            "BAL NGN 8,000.00\n\n"
            "05/12/2026\n"
            "ELECTRONIC MONEY TRANSFER LEVY\n"
            "REF TX1\n"
            "DR NGN 50.00\n"
            "BAL NGN 7,950.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            stmt_fp = t / "levy.txt"
            empty_reg = t / "empty.json"
            approved_reg = t / "approved.json"
            stmt_fp.write_text(raw_stmt, encoding="utf-8")
            empty_reg.write_text("[]\n", encoding="utf-8")

            _, recs = ingest_document_to_ctl(stmt_fp)
            unverified = check_statutory_levies(recs, registry_path=empty_reg)
            self.assertEqual(len(unverified), 1)
            self.assertIn("UNVERIFIED", unverified[0].verification_status)

            rules = [
                {
                    "rule_id": "STAT-EMTL-TEST",
                    "statute_citation": "Finance Act / EMTL Regulations (Test Fixture)",
                    "levy_type": "FLAT_THRESHOLD_LEVY",
                    "keyword_pattern": "ELECTRONIC MONEY TRANSFER LEVY",
                    "effective_from": "2021-01-01",
                    "effective_to": None,
                    "rate_or_flat_ngn": "50.00",
                    "min_underlying_ngn": "10000.00",
                    "approval_status": "APPROVED",
                }
            ]
            approved_reg.write_text(json.dumps(rules), encoding="utf-8")
            flagged = check_statutory_levies(recs, registry_path=approved_reg)
            self.assertEqual(len(flagged), 1)
            self.assertEqual(flagged[0].finding_type, "INVALID_STATUTORY_LEVY_CANDIDATE")

if __name__ == "__main__":
    unittest.main()