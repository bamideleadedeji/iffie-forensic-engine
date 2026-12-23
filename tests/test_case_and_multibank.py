"""Unit tests for 3+ institution simultaneous reconciliation and immutable case snapshots."""
from pathlib import Path
import tempfile
import unittest

from iffie.case_manager import seal_investigation_case
from iffie.cross_reconciler import reconcile_multi_bank_statements
from iffie.ingestion_pipeline import ingest_document_to_ctl

class TestCaseAndMultiBank(unittest.TestCase):
    def test_three_bank_simultaneous_reconciliation(self) -> None:
        b1 = "01/12/2026\nOPEN\nCR NGN 50,000.00\nBAL NGN 50,000.00\n\n02/12/2026\nTRF TO B2\nREF MB1\nDR NGN 10,000.00\nBAL NGN 40,000.00\n"
        b2 = "02/12/2026\nINWARD B1\nREF MB1\nCR NGN 10,000.00\nBAL NGN 10,000.00\n\n03/12/2026\nTRF TO B3\nREF MB2\nDR NGN 5,000.00\nBAL NGN 5,000.00\n"
        b3 = "03/12/2026\nINWARD B2\nREF MB2\nCR NGN 5,000.00\nBAL NGN 5,000.00\n"
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            p1, p2, p3 = t / "b1.txt", t / "b2.txt", t / "b3.txt"
            p1.write_text(b1, encoding="utf-8")
            p2.write_text(b2, encoding="utf-8")
            p3.write_text(b3, encoding="utf-8")
            _, r1 = ingest_document_to_ctl(p1, source_bank="BANK_1")
            _, r2 = ingest_document_to_ctl(p2, source_bank="BANK_2")
            _, r3 = ingest_document_to_ctl(p3, source_bank="BANK_3")
            out = reconcile_multi_bank_statements({"BANK_1": r1, "BANK_2": r2, "BANK_3": r3})
            self.assertEqual(out["total_interbank_exact_matches"], 2)

    def test_sealed_case_snapshot_is_write_once_and_chained(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            rep = t / "final_brief.pdf"
            rep.write_bytes(b"%PDF-1.4\n%%EOF\n")
            snap = seal_investigation_case(
                case_id="CASE-2026-001",
                customer_name="CLIENT_A",
                investigator="LEAD_AUDITOR",
                accounts_covered=["INSTITUTION_A-001", "INSTITUTION_B-002"],
                evidence_sha256_list=["a" * 64],
                final_report_path=rep,
                vault_dir=t,
            )
            self.assertEqual(len(str(snap["snapshot_seal_sha256"])), 64)
            with self.assertRaises(FileExistsError):
                seal_investigation_case(
                    case_id="CASE-2026-001",
                    customer_name="CLIENT_A",
                    investigator="LEAD_AUDITOR",
                    accounts_covered=["INSTITUTION_A-001"],
                    evidence_sha256_list=["a" * 64],
                    final_report_path=rep,
                    vault_dir=t,
                )


    def test_case_workspace_chronological_replay_flows_into_sealed_snapshot(self) -> None:
        from iffie.case_manager import open_or_update_case_workspace
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            rep = t / "report.json"
            rep.write_text("{}", encoding="utf-8")
            open_or_update_case_workspace(
                case_id="CASE-2026-002",
                customer_name="CLIENT_B",
                investigator="AUDITOR_1",
                account_label="INSTITUTION_C-001",
                evidence_sha256="b" * 64,
                milestone_event="CTL_CREATED",
                investigator_note="Initial review completed.",
                vault_dir=t,
            )
            snap = seal_investigation_case(
                case_id="CASE-2026-002",
                customer_name="CLIENT_B",
                investigator="AUDITOR_1",
                accounts_covered=[],
                evidence_sha256_list=[],
                final_report_path=rep,
                vault_dir=t,
            )
            self.assertIn("INSTITUTION_C-001", snap["accounts_covered"])
            self.assertEqual(len(snap["chronological_timeline"]), 3)

if __name__ == "__main__":
    unittest.main()