"""Unit tests for Temporal Regulatory Knowledge Graph & Explainable Decision Chains."""
import json
from pathlib import Path
import tempfile
import unittest

from iffie.regulatory_graph import build_regulatory_knowledge_graph, explain_finding_decision_chain

class TestRegulatoryGraph(unittest.TestCase):
    def test_graph_links_circulars_categories_and_temporal_supersessions(self) -> None:
        cbn_rules = [
            {
                "rule_id": "CBN-SMS-2017-OLD",
                "circular_number": "BPS/DIR/GEN/CIR/04/001",
                "charge_category": "SMS ALERT CHARGE",
                "effective_from": "2017-01-01",
                "effective_to": "2019-12-31",
                "max_fee_ngn": "4.00",
                "source_citation": "CBN Guide to Bank Charges (2017)",
                "approval_status": "APPROVED",
            },
            {
                "rule_id": "CBN-SMS-2020-NEW",
                "circular_number": "FPR/DIR/GEN/CIR/07/042",
                "charge_category": "SMS ALERT CHARGE",
                "effective_from": "2020-01-01",
                "effective_to": None,
                "max_fee_ngn": "4.00",
                "source_citation": "CBN Guide to Charges (Jan 2020), Sec. 10.6",
                "approval_status": "APPROVED",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            cbn_fp = t / "cbn.json"
            levy_fp = t / "levy.json"
            out_fp = t / "graph.json"
            cbn_fp.write_text(json.dumps(cbn_rules), encoding="utf-8")
            levy_fp.write_text("[]\n", encoding="utf-8")

            graph = build_regulatory_knowledge_graph(cbn_fp, levy_fp, out_fp)
            self.assertEqual(graph["graph_summary"]["approved_cbn_rules"], 2)
            supersede_edges = [e for e in graph["edges"] if e["relation"] == "SUPERSEDES"]
            self.assertEqual(len(supersede_edges), 1)
            self.assertEqual(supersede_edges[0]["from"], "RULE:CBN-SMS-2020-NEW")
            self.assertEqual(supersede_edges[0]["to"], "RULE:CBN-SMS-2017-OLD")

            finding = {
                "finding_type": "EXCESS_CHARGE_CANDIDATE",
                "verification_status": "VERIFIED_AGAINST_APPROVED_RULE",
                "tx_date_raw": "15/12/2026",
                "amount_ngn": "10.00",
                "page_no": 1,
                "line_span": "4-8",
                "rule_citation": "RULE:CBN-SMS-2020-NEW (FPR/DIR/GEN/CIR/07/042)",
                "evidence_detail": "Debit NGN 10.00 exceeds cap NGN 4.00.",
                "raw_text": "15/12/2026 SMS ALERT CHARGE DR NGN 10.00",
            }
            chain = explain_finding_decision_chain(finding, graph)
            self.assertIn("VERIFIED_AGAINST_APPROVED_RULE", chain["step_6_verdict"])
            self.assertIn("supersedes", chain["step_4_supersession_history"][0])

if __name__ == "__main__":
    unittest.main()