# IFFIE Forensic Platform (Version 2.0.0)

Institutional Financial Forensic Intelligence Engine: bank-agnostic statement intelligence, enriched Canonical Transaction Ledger (CTL v2), SHA-256 evidence preservation, approval-gated regulatory validation, multi-bank reconciliation, and sealed case investigations.

## Release Progression

- **v1.0.0 (Core Engine):** Dynamic classification across CSV, Excel, searchable PDF, OCR scans, and unstructured text with zero hardcoded bank templates or unapproved tariffs.
- **v1.1.0 (Forensic Intelligence):** Statement Integrity Score, Multi-Month Continuous Timeline, Structural Layout Fingerprinting, Temporal Regulatory Knowledge Graph, and 7-step Explainable Decision Chains.
- **v2.0.0 (Institutional Operating System):** Enriched CTL v2 (normalized category, evidence link ID, rule linkage, investigation status, anomaly flags), Case Investigation Workspace with Chronological Replay & Write-Once Sealed Snapshots, 3+ Bank Simultaneous Reconciliation, Confidence Analytics & Institutional KPI Dashboard, and Release-over-Release Empirical Corpus Benchmark (zero synthetic fixtures).
- **Verification:** Validated by 34 automated unit tests and empirical real-statement corpus evaluation.

## Quick Start

    python -m unittest discover -s tests -v
    python -m iffie.benchmark --init-corpus
    python -m iffie.benchmark --release-tag v2.0.0
    python -m streamlit run app.py
