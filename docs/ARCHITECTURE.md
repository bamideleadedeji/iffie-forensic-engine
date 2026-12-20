# IFFIE Reference Architecture (Version 1.1.0)

## End-to-End Pipeline Sequence

    Document Input (CSV / Excel / Searchable PDF / Scanned Image / Pure Text)
          |
          v
    [1] Runtime Document Classification (iffie/document_classifier.py)
          |
          v
    [2] Adaptive Extraction & Column Orientation Check (iffie/ingestion_pipeline.py, iffie/ocr_adapter.py)
          |
          v
    [3] Canonical Transaction Ledger (CTL) + SHA-256 Verbatim Evidence
          |
          +---> [4a] Statement Integrity & Layout Fingerprinting (integrity_scorer.py, layout_fingerprinter.py)
          +---> [4b] Running-Balance, Duplicate & Pattern Forensics (forensic_reconciliation.py, duplicate_detector.py, pattern_detector.py)
          +---> [4c] Approval-Gated CBN & Statutory Levy Validation (cbn_validator.py, statutory_levy_checker.py, regulatory_graph.py)
          +---> [4d] Multi-Month Timeline & Cross-Bank Reconciliation (timeline_merger.py, cross_reconciler.py)
          |
          v
    [5] Immutable SHA-256 Hash-Chained Ledger & Court-Ready Brief (audit_ledger.py, report_exporter.py, litigation_pack.py)

## Core Subsystems

- **Zero Hardcoded Bank Templates:** Document structure is classified dynamically at runtime; Debit/Credit orientation is verified mathematically against running-balance continuity.
- **Explainable 7-Step Decision Chains:** Every finding records transaction metadata, verbatim raw source text, governing CBN circular, supersession history, analytical basis, verdict, and recommended action.
- **Temporal Regulatory Knowledge Graph:** Connects CBN circulars, fee categories, principal tiers, and superseding effective dates in rules/regulatory_knowledge_graph.json.
