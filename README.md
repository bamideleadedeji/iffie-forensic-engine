# Institutional Financial Forensic Intelligence Engine (IFFIE)

Bank-agnostic financial forensic platform with runtime document classification, Canonical Transaction Ledger (CTL), SHA-256 evidence preservation, tamper-evident hash-chained audit logging, and approval-gated CBN & statutory levy validation.

## Release Status: v1.0.0 Architecture Freeze

- **Core Architecture:** Principle-driven ingestion across CSV, Excel, searchable PDF, scanned image/PDF (Tesseract OCR), and unstructured pure text with zero hardcoded bank templates or unapproved tariffs.
- **Governance & Audit Trail:** Human-approved CBN circular and statutory levy registries (PENDING -> APPROVED) recorded in an append-only SHA-256 hash-chained ledger (evidence/immutable_audit_ledger.jsonl).
- **Regression Baseline:** Verified via python -m iffie.benchmark and 19 automated unit tests.

## Prioritized Version 1.1 Roadmap (Evidence-Driven)

1. **Statement Integrity & Field Provenance:** Deterministic quality metrics (SHA-256 integrity, balance continuity ratio, date/amount completeness, page order, and measured OCR confidence).
2. **Multi-Statement Continuous Timeline:** Merge sequential monthly statements (Jan-Dec) into a continuous CTL with cross-month balance continuity and dormant-period detection.
3. **Bank Layout Fingerprinting & Failure Queue:** Structural layout version tracking and human-reviewed extraction correction queue.
4. **Explainable Decision Chains & Regulatory Knowledge Graph:** Step-by-step reasoning trees linking CBN circulars, superseding amendments, exemptions, and multi-bank reconciliation.

## Quick Start

    python -m unittest discover -s tests -v
    python -m iffie.benchmark
    python -m streamlit run app.py
