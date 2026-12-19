"""Unit tests for immutable hash-chained audit ledger and tiered CBN rule evaluation."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.audit_ledger import append_audit_event, verify_audit_ledger
from iffie.cbn_validator import validate_against_cbn_rules
from iffie.ingestion_pipeline import ingest_document_to_ctl

class TestAuditLedgerAndTiers(unittest.TestCase):
    def test_hash_chained_ledger_detects_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lp = Path(tmp) / "ledger.jsonl"
            append_audit_event("EVT_1", "TESTER", {"k": 1}, ledger_path=lp)
            append_audit_event("EVT_2", "TESTER", {"k": 2}, ledger_path=lp)

            ok, count, _ = verify_audit_ledger(lp)
            self.assertTrue(ok)
            self.assertEqual(count, 2)

            lines = lp.read_text(encoding="utf-8").splitlines()
            lines[0] = lines[0].replace('"k": 1', '"k": 999')
            lp.write_text("\n".join(lines) + "\n", encoding="utf-8")
            ok_after, _, msg = verify_audit_ledger(lp)
            self.assertFalse(ok_after)
            self.assertIn("Tamper detected", msg)

    def test_tiered_nip_transfer_fee_evaluates_against_underlying_principal(self) -> None:
        stmt = (
            "10/12/2026\n"
            "NIP TRANSFER TO VENDOR\n"
            "REF TX900\n"
            "DR NGN 4,000.00\n"
            "BAL NGN 96,000.00\n\n"
            "10/12/2026\n"
            "NIP TRANSFER FEE\n"
            "REF TX900\n"
            "DR NGN 25.00\n"
            "BAL NGN 95,975.00\n"
        )
        rules = [
            {
                "rule_id": "CBN-NIP-TIER1",
                "circular_number": "FPR/DIR/GEN/CIR/07/042",
                "charge_category": "NIP TRANSFER FEE",
                "effective_from": "2020-01-01",
                "effective_to": None,
                "max_fee_ngn": "10.00",
                "min_underlying_ngn": "0.01",
                "max_underlying_ngn": "5000.00",
                "source_citation": "CBN Guide to Charges Sec 10.4 Tier 1 (<= NGN 5,000)",
                "approval_status": "APPROVED",
            },
            {
                "rule_id": "CBN-NIP-TIER2",
                "circular_number": "FPR/DIR/GEN/CIR/07/042",
                "charge_category": "NIP TRANSFER FEE",
                "effective_from": "2020-01-01",
                "effective_to": None,
                "max_fee_ngn": "25.00",
                "min_underlying_ngn": "5000.01",
                "max_underlying_ngn": "50000.00",
                "source_citation": "CBN Guide to Charges Sec 10.4 Tier 2 (NGN 5,001-50,000)",
                "approval_status": "APPROVED",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            sf = t / "tier.txt"
            rf = t / "rules.json"
            sf.write_text(stmt, encoding="utf-8")
            rf.write_text(json.dumps(rules), encoding="utf-8")
            _, recs = ingest_document_to_ctl(sf)
            findings = validate_against_cbn_rules(recs, registry_path=rf)
            excess = [f for f in findings if f.finding_type == "EXCESS_CHARGE_CANDIDATE"]
            self.assertEqual(len(excess), 1)
            self.assertIn("Tier 1", excess[0].rule_citation)

if __name__ == "__main__":
    unittest.main()