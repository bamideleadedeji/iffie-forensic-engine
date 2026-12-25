"""Permanent 5-test 'Time-Travel' Regulatory Timeline Suite.

Proves that every transaction is evaluated automatically against the exact legal
and tax environment in force on its transaction date—across historical Finance Acts,
future VAT increases, CBN Guide to Charges revisions, and exact boundary dates—
without hardcoded rule IDs or manual auditor switching.
"""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.litigation_pack import build_litigation_pack_files
from iffie.regulatory_graph import classify_temporal_lifecycle, resolve_active_regulatory_context
from iffie.report_exporter import run_forensic_audit
from iffie.statutory_levy_checker import resolve_effective_vat_rate

class TestRegulatoryTimeTravel(unittest.TestCase):
    def test_1_crisscross_2019_to_2020_vat_transition_in_single_statement(self) -> None:
        stmt = (
            "15-Dec-2019 OPENING 15-Dec-2019 0.00 200,000.00 200,000.00\n"
            "20-Jan-2020 FIP:MB:GTB/B1/FBNMOBILE 20-Jan-2020 60,000.00 0.00 140,000.00\n"
            "20-Jan-2020 FIP CHARGES 20-Jan-2020 52.50 0.00 139,947.50\n"
            "15-Feb-2020 FIP:MB:GTB/B2/FBNMOBILE 15-Feb-2020 60,000.00 0.00 79,947.50\n"
            "15-Feb-2020 FIP CHARGES 15-Feb-2020 53.75 0.00 79,893.75\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            sf = Path(tmp) / "t1.txt"
            sf.write_text(stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, output_dir=Path(tmp) / "ev")
            _, _, risk = build_litigation_pack_files(bundle, output_dir=Path(tmp) / "ev")
            self.assertEqual(risk["verified_cbn_excess_recoverable_ngn"], "0.00")

    def test_2_future_vat_rate_change_7_5_to_10_pct_without_code_change(self) -> None:
        future_levies = [
            {
                "rule_id": "STAT-VAT-2020",
                "statute_citation": "Finance Act 2019 (7.5% VAT)",
                "levy_type": "PERCENTAGE_ON_FEE",
                "keyword_pattern": "VAT",
                "effective_from": "2020-02-01",
                "effective_to": "2027-12-31",
                "rate_or_flat_ngn": "0.075",
                "min_underlying_ngn": "0.00",
                "approval_status": "APPROVED",
            },
            {
                "rule_id": "STAT-VAT-2028",
                "statute_citation": "Future Finance Act (10.0% VAT)",
                "levy_type": "PERCENTAGE_ON_FEE",
                "keyword_pattern": "VAT",
                "effective_from": "2028-01-01",
                "effective_to": None,
                "rate_or_flat_ngn": "0.10",
                "min_underlying_ngn": "0.00",
                "approval_status": "APPROVED",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            rf = Path(tmp) / "levies.json"
            rf.write_text(json.dumps(future_levies), encoding="utf-8")
            r_2027, _ = resolve_effective_vat_rate("2027-12-31", registry_path=rf)
            r_2028, _ = resolve_effective_vat_rate("2028-01-01", registry_path=rf)
            self.assertEqual(str(r_2027), "0.075")
            self.assertEqual(str(r_2028), "0.10")

    def test_3_old_cbn_fee_guide_to_new_cbn_fee_guide_transition(self) -> None:
        cbn_guides = [
            {
                "rule_id": "CBN-OLD-2017",
                "circular_number": "FPR/DIR/GEN/CIR/06/002",
                "charge_category": "CARD MAINTENANCE FEE",
                "effective_from": "2017-05-01",
                "effective_to": "2019-12-31",
                "max_fee_ngn": "100.00",
                "charging_unit": "PER_QUARTER",
                "source_citation": "CBN Guide to Bank Charges (May 2017)",
                "approval_status": "APPROVED",
            },
            {
                "rule_id": "CBN-NEW-2020",
                "circular_number": "FPR/DIR/GEN/CIR/07/042",
                "charge_category": "CARD MAINTENANCE FEE",
                "effective_from": "2020-01-01",
                "effective_to": None,
                "max_fee_ngn": "50.00",
                "charging_unit": "PER_QUARTER",
                "source_citation": "CBN Guide to Charges (Jan 2020)",
                "approval_status": "APPROVED",
            },
        ]
        stmt = (
            "01-Dec-2019 OPENING 01-Dec-2019 0.00 50,000.00 50,000.00\n"
            "15-Dec-2019 CARD MAINTENANCE FEE 15-Dec-2019 100.00 0.00 49,900.00\n"
            "15-Mar-2020 CARD MAINTENANCE FEE 15-Mar-2020 100.00 0.00 49,800.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            rf = t / "cbn.json"
            sf = t / "stmt.txt"
            rf.write_text(json.dumps(cbn_guides), encoding="utf-8")
            sf.write_text(stmt, encoding="utf-8")
            _, _, bundle = run_forensic_audit(sf, registry_path=rf, output_dir=t / "ev")
            # 2019 charge of NGN 100 was lawful under 2017 Guide; 2020 charge of NGN 100 violates 2020 Guide!
            excess_items = [f for f in bundle["forensic_findings"] if f["finding_type"] == "EXCESS_CHARGE_CANDIDATE"]
            self.assertEqual(len(excess_items), 1)
            self.assertEqual(excess_items[0]["tx_date_raw"], "15-Mar-2020")

    def test_4_and_5_exact_boundary_date_and_lifecycle_classification(self) -> None:
        self.assertEqual(classify_temporal_lifecycle("2018-01-01", "2020-01-31", as_of_iso="2025-01-01"), "HISTORICAL")
        self.assertEqual(classify_temporal_lifecycle("2020-02-01", None, as_of_iso="2025-01-01"), "ACTIVE")
        r_before, _ = resolve_effective_vat_rate("2020-01-31")
        r_exact, _ = resolve_effective_vat_rate("2020-02-01")
        self.assertEqual(str(r_before), "0.05")
        self.assertEqual(str(r_exact), "0.075")
        ctx = resolve_active_regulatory_context("2025-05-15")
        self.assertEqual(ctx["vat_rate"], "0.075")
        self.assertGreaterEqual(int(ctx["active_cbn_rule_count"]), 5)

if __name__ == "__main__":
    unittest.main()