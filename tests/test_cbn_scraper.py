"""Unit tests for live CBN circular clause extraction (zero hardcoded rules)."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from iffie.cbn_scraper import extract_candidate_rules_from_text, harvest_cbn_circulars

class TestCbnScraper(unittest.TestCase):
    def test_extracts_verbatim_cbn_fee_clauses_as_pending(self) -> None:
        sample_cbn_text = (
            "CENTRAL BANK OF NIGERIA\n"
            "Circular Ref: FPR/DIR/GEN/CIR/07/042\n"
            "Effective Date: 2020-01-01\n"
            "SMS ALERT CHARGE capped at NGN 4.00 per message.\n"
            "CARD MAINTENANCE FEE not exceeding NGN 50.00 per quarter.\n"
        )
        digest = hashlib.sha256(sample_cbn_text.encode("utf-8")).hexdigest()
        rules = extract_candidate_rules_from_text(
            sample_cbn_text,
            source_url="https://cbn.gov.ng",
            doc_sha256=digest,
        )
        self.assertEqual(len(rules), 2)
        self.assertTrue(all(r.approval_status == "PENDING" for r in rules))
        self.assertEqual(rules[0].circular_number, "FPR/DIR/GEN/CIR/07/042")
        self.assertEqual(rules[0].max_fee_ngn, "4.00")
        self.assertIn(digest[:12], rules[0].source_citation)

    def test_harvest_cbn_circulars_writes_pending_rules_to_registry(self) -> None:
        index_html = b'<html><body><a href="/Out/2020/FPRD/GuideToCharges.pdf">Guide to Charges</a></body></html>'
        doc_html = b"Circular FPR/DIR/GEN/CIR/07/042 Effective 2020-01-01 HARDWARE TOKEN FEE capped at NGN 2500.00"

        def fake_get(url: str, timeout: int = 25) -> tuple[bytes, str]:
            if url.endswith("GuideToCharges.pdf"):
                return doc_html, "text/html"
            return index_html, "text/html"

        with tempfile.TemporaryDirectory() as tmp:
            reg_fp = Path(tmp) / "registry.json"
            reg_fp.write_text("[]\n", encoding="utf-8")
            with patch("iffie.cbn_scraper._http_get_bytes", side_effect=fake_get):
                res = harvest_cbn_circulars(
                    registry_path=reg_fp,
                    seed_urls=("https://cbn.gov.ng",),
                    max_documents=5,
                )
                self.assertEqual(res["new_pending_rules_added"], 1)
                saved = json.loads(reg_fp.read_text(encoding="utf-8"))
                self.assertEqual(saved[0]["approval_status"], "PENDING")
                self.assertEqual(saved[0]["max_fee_ngn"], "2500.00")


    def test_harvest_cbn_pdf_bytes_queues_pending_rules_with_sha256(self) -> None:
        from iffie.cbn_scraper import harvest_cbn_pdf_bytes
        payload = (
            b"CENTRAL BANK OF NIGERIA\n"
            b"Circular FPR/DIR/GEN/CIR/07/042 Effective 2020-01-01\n"
            b"CARD ISSUANCE FEE capped at NGN 1,000.00 per card.\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            reg_fp = Path(tmp) / "registry.json"
            reg_fp.write_text("[]\n", encoding="utf-8")
            res = harvest_cbn_pdf_bytes(payload, source_label="CBN_Guide_2020.pdf", registry_path=reg_fp)
            self.assertEqual(res["clauses_extracted"], 1)
            self.assertEqual(res["new_pending_rules_added"], 1)
            saved = json.loads(reg_fp.read_text(encoding="utf-8"))
            self.assertEqual(saved[0]["approval_status"], "PENDING")
            self.assertEqual(saved[0]["max_fee_ngn"], "1000.00")

if __name__ == "__main__":
    unittest.main()