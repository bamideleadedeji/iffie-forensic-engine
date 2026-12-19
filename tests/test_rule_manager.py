"""Tests for human-approval CBN rule queue (propose -> PENDING -> APPROVED/REJECTED)."""
from pathlib import Path
import tempfile
import unittest

from iffie.cbn_rules import load_approved_rules
from iffie.rule_manager import propose_rule, set_rule_status

class TestRuleManager(unittest.TestCase):
    def test_proposed_rule_inactive_until_approved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            reg = Path(tmp) / "registry.json"
            rule = propose_rule(
                registry_path=reg,
                rule_id="CBN-TEST-001",
                circular_number="TEST/CIR/001",
                charge_category="NIP TRANSFER",
                effective_from="2026-01-01",
                max_fee_ngn="50.00",
                source_citation="Official circular citation placeholder",
            )
            self.assertEqual(rule.approval_status, "PENDING")
            self.assertEqual(load_approved_rules(reg, "2026-12-18"), [])

            set_rule_status(reg, "CBN-TEST-001", "APPROVED")
            active = load_approved_rules(reg, "2026-12-18")
            self.assertEqual(len(active), 1)
            self.assertEqual(active[0].rule_id, "CBN-TEST-001")

            set_rule_status(reg, "CBN-TEST-001", "REJECTED")
            self.assertEqual(load_approved_rules(reg, "2026-12-18"), [])

if __name__ == "__main__":
    unittest.main()