"""Permanent regression tests for CBN Guide Sec. 1.2 (Tariff Caps Exclusive of VAT)
and Date-Driven TaxPolicy Lookup (5% pre-Feb 2020 vs 7.5% Feb 2020+ vs future rates).
"""
from pathlib import Path
import tempfile
import unittest

from iffie.litigation_pack import build_litigation_pack_files
from iffie.report_exporter import run_forensic_audit
from iffie.statutory_levy_checker import resolve_effective_vat_rate

class TestCbnVatExclusivityAndTaxPolicy(unittest.TestCase):
    def test_date_driven_vat_policy_lookup_resolves_5pct_historical_and_7_5pct_current(self) -> None:
        r5, _ = resolve_effective_vat_rate("2020-01-15")
        r75, _ = resolve_effective_vat_rate("2025-02-01")
        self.assertEqual(str(r5), "0.05")
        self.assertEqual(str(r75), "0.075")

    def test_case_a_separate_vat_lines_are_compliant(self) -> None:
        stmt = (
            "01-Feb-2025 OPENING 01-Feb-2025 0.00 100,000.00 100,000.00\n"
            "02-Feb-2025 FIP:MB:GTB/BENEFICIARY/FBNMOBILE 02-Feb-2025 60,000.00 0.00 40,000.00\n"
            "02-Feb-2025 FIP CHARGES RefR1 02-Feb-2025 50.00 0.00 39,950.00\n"
            "02-Feb-2025 VAT ON FIP CHARGES RefR1 02-Feb-2025 3.75 0.00 39,946.25\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            sf = Path(tmp) / "case_a.txt"
            sf.write_text(stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, output_dir=Path(tmp) / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=Path(tmp) / "ev")
            self.assertEqual(risk["verified_cbn_excess_recoverable_ngn"], "0.00")

    def test_case_b_and_d_bundled_vat_and_unbundled_no_vat_are_compliant(self) -> None:
        stmt = (
            "01-Feb-2025 OPENING 01-Feb-2025 0.00 200,000.00 200,000.00\n"
            "02-Feb-2025 FIP:MB:GTB/B1/FBNMOBILE 02-Feb-2025 5,000.00 0.00 195,000.00\n"
            "02-Feb-2025 FIP CHARGES 02-Feb-2025 10.75 0.00 194,989.25\n"
            "03-Feb-2025 FIP:MB:GTB/B2/FBNMOBILE 03-Feb-2025 20,000.00 0.00 174,989.25\n"
            "03-Feb-2025 FIP CHARGES 03-Feb-2025 26.88 0.00 174,962.37\n"
            "04-Feb-2025 FIP:MB:GTB/B3/FBNMOBILE 04-Feb-2025 60,000.00 0.00 114,962.37\n"
            "04-Feb-2025 FIP CHARGES 04-Feb-2025 53.75 0.00 114,908.62\n"
            "05-Feb-2025 FIP:MB:GTB/B4/FBNMOBILE 05-Feb-2025 60,000.00 0.00 54,908.62\n"
            "05-Feb-2025 FIP CHARGES 05-Feb-2025 50.00 0.00 54,858.62\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            sf = Path(tmp) / "case_bd.txt"
            sf.write_text(stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, output_dir=Path(tmp) / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=Path(tmp) / "ev")
            self.assertEqual(risk["verified_cbn_excess_recoverable_ngn"], "0.00")

    def test_case_c_wrong_tier_application_recovers_exact_excess_above_lawful_debit(self) -> None:
        # Transfer NGN 4,000 -> Max Fee NGN 10.00 + VAT NGN 0.75 = Max Lawful Debit NGN 10.75.
        # Bank applied >50k tier (NGN 53.75) -> Recoverable Excess = 53.75 - 10.75 = NGN 43.00.
        stmt = (
            "01-Feb-2025 OPENING 01-Feb-2025 0.00 50,000.00 50,000.00\n"
            "05-Feb-2025 FIP:MB:GTB/BENEFICIARY/FBNMOBILE 05-Feb-2025 4,000.00 0.00 46,000.00\n"
            "05-Feb-2025 FIP CHARGES 05-Feb-2025 53.75 0.00 45,946.25\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            sf = Path(tmp) / "case_c.txt"
            sf.write_text(stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, output_dir=Path(tmp) / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=Path(tmp) / "ev")
            self.assertEqual(risk["verified_cbn_excess_recoverable_ngn"], "43.00")

    def test_case_e_improper_rounding_above_vat_ceiling_is_flagged(self) -> None:
        # Transfer 60,000 -> Max Lawful Debit 53.75; Bank charges 53.80 -> Excess 0.05 flagged.
        stmt = (
            "01-Feb-2025 OPENING 01-Feb-2025 0.00 100,000.00 100,000.00\n"
            "06-Feb-2025 FIP:MB:GTB/BENEFICIARY/FBNMOBILE 06-Feb-2025 60,000.00 0.00 40,000.00\n"
            "06-Feb-2025 FIP CHARGES 06-Feb-2025 53.80 0.00 39,946.20\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            sf = Path(tmp) / "case_e.txt"
            sf.write_text(stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, output_dir=Path(tmp) / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=Path(tmp) / "ev")
            self.assertEqual(risk["verified_cbn_excess_recoverable_ngn"], "0.05")

if __name__ == "__main__":
    unittest.main()