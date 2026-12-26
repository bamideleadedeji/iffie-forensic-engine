"""Permanent regression tests for Configurable Regulatory Concept Lexicon.

Proves that institution-specific fee narrations ('FIP CHARGES', 'NIP TRANSFER CHARGE',
'TRANSFER FEE') translate via rules/regulatory_concept_lexicon.json to the canonical
CBN concept 'ELECTRONIC FUNDS TRANSFER' while preserving verbatim narrations in evidence.
"""
from pathlib import Path
import tempfile
import unittest

from iffie.cbn_validator import resolve_canonical_fee_concept
from iffie.litigation_pack import build_litigation_pack_files
from iffie.report_exporter import run_forensic_audit

class TestConfigurableConceptLexicon(unittest.TestCase):
    def test_different_bank_narrations_resolve_to_single_canonical_cbn_concept(self) -> None:
        for bank_narration in ("FIP CHARGES", "NIP TRANSFER CHARGE", "TRANSFER FEE"):
            resolved = resolve_canonical_fee_concept(bank_narration)
            self.assertIn("ELECTRONIC FUNDS TRANSFER", resolved)

    def test_verbatim_narration_is_preserved_in_evidence_while_canonical_rule_evaluates(self) -> None:
        stmt = (
            "01-Feb-2025 OPENING 01-Feb-2025 0.00 50,000.00 50,000.00\n"
            "05-Feb-2025 Transfer from SENDER ONE to BENEFICIARY TWO 05-Feb-2025 4,000.00 0.00 46,000.00\n"
            "05-Feb-2025 NIP TRANSFER CHARGE 05-Feb-2025 53.75 0.00 45,946.25\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            sf = Path(tmp) / "gt_style.txt"
            sf.write_text(stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, output_dir=Path(tmp) / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=Path(tmp) / "ev")
            self.assertEqual(risk["verified_cbn_excess_recoverable_ngn"], "43.00")
            # Original narration 'NIP TRANSFER CHARGE' is preserved untouched in evidence!
            finding = bundle["forensic_findings"][0]
            self.assertIn("NIP TRANSFER CHARGE", finding["raw_text"])

if __name__ == "__main__":
    unittest.main()