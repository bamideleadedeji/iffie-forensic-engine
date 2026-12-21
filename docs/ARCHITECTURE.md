# IFFIE Reference Architecture (Version 2.0.0)

## End-to-End Platform Architecture

    Document Input (CSV / Excel / Searchable PDF / Scanned Image / Pure Text)
          |
          v
    [1] Runtime Document Classification (iffie/document_classifier.py)
          |
          v
    [2] Adaptive Extraction & Orientation Check (iffie/ingestion_pipeline.py, iffie/ocr_adapter.py)
          |
          v
    [3] Enriched Canonical Transaction Ledger (CTL v2) + SHA-256 Evidence Link IDs
          |
          +---> [4a] Statement Integrity, Confidence Analytics & Layout Fingerprinting
          +---> [4b] Running-Balance, Duplicate, Pattern & Multi-Month Timeline Forensics
          +---> [4c] Approval-Gated CBN & Statutory Levy Validation + Regulatory Knowledge Graph
          +---> [4d] Simultaneous Multi-Bank Intelligence (3+ Institutions)
          |
          v
    [5] Case Investigation Workspace, Chronological Replay & Sealed Write-Once Snapshots (iffie/case_manager.py)
          |
          v
    [6] Immutable SHA-256 Audit Chain, Institutional KPI Dashboard & Court-Ready PDF Brief

## Core Governance & Empirical Validation Principles

- **Zero Hardcoded Templates, Tariffs, or Synthetic Fixtures:** Empirical accuracy is measured strictly against investigator-supplied real statements in corpus/ and tracked across releases in evidence/benchmark_history.jsonl.
- **Human-Gated Regulatory Intelligence:** Live circulars from www.cbn.gov.ng or uploaded official CBN PDFs enter strictly in PENDING status and require explicit human approval before evaluating transactions.
- **Evidential Reproducibility:** Completed investigations seal software version, rule registry SHA-256 digests, evidence SHA-256 hashes, chronological replay events, and final report hashes into write-once case snapshots.
