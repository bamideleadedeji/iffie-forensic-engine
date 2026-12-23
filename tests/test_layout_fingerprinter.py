"""Unit tests for Bank Layout Fingerprinting and Self-Learning Extraction Failure Queue."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.ingestion_pipeline import ingest_document_to_ctl
from iffie.layout_fingerprinter import record_extraction_anomalies, register_layout_fingerprint

class TestLayoutFingerprinter(unittest.TestCase):
    def test_assigns_sequential_layout_versions_when_bank_changes_format(self) -> None:
        v1_csv = (
            "Date,Description,Debit,Credit,Balance\n"
            "2026-12-01,OPENING,0.00,10000.00,10000.00\n"
        )
        v2_csv = (
            "Txn Date,Value Date,Particulars,Reference,Debit,Credit,Running Balance\n"
            "2026-12-02,2026-12-02,TRANSFER,REF1,500.00,0.00,9500.00\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            f1 = t / "v1.csv"
            f2 = t / "v2.csv"
            reg = t / "fingerprints.json"
            f1.write_text(v1_csv, encoding="utf-8")
            f2.write_text(v2_csv, encoding="utf-8")

            p1, r1 = ingest_document_to_ctl(f1, source_bank="INSTITUTION_A")
            e1 = register_layout_fingerprint(p1, r1, source_bank="INSTITUTION_A", registry_path=reg)
            self.assertEqual(e1["layout_version"], 1)
            self.assertEqual(e1["layout_label"], "INSTITUTION_A Layout Version 1")

            # Same structure increments documents_seen on Version 1
            e1_again = register_layout_fingerprint(p1, r1, source_bank="INSTITUTION_A", registry_path=reg)
            self.assertEqual(e1_again["layout_version"], 1)
            self.assertEqual(e1_again["documents_seen"], 2)

            # Changed column layout automatically creates Layout Version 2
            p2, r2 = ingest_document_to_ctl(f2, source_bank="INSTITUTION_A")
            e2 = register_layout_fingerprint(p2, r2, source_bank="INSTITUTION_A", registry_path=reg)
            self.assertEqual(e2["layout_version"], 2)
            self.assertEqual(e2["layout_label"], "INSTITUTION_A Layout Version 2")

    def test_queues_zero_record_extraction_for_engineer_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            empty_txt = t / "unreadable.txt"
            q_fp = t / "queue.json"
            empty_txt.write_text("CORRUPTED HEADER WITHOUT DATES OR AMOUNTS\n", encoding="utf-8")
            prof, recs = ingest_document_to_ctl(empty_txt)
            added = record_extraction_anomalies(prof, recs, queue_path=q_fp)
            self.assertEqual(added, 1)
            saved = json.loads(q_fp.read_text(encoding="utf-8"))
            self.assertEqual(saved[0]["review_status"], "PENDING")
            self.assertEqual(saved[0]["issue_type"], "ZERO_TRANSACTIONS_EXTRACTED")

if __name__ == "__main__":
    unittest.main()