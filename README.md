# IFFIE Forensic Platform

Bank-agnostic statement analysis with runtime classification, normalized ledger storage, cryptographic evidence tracking, and approval-gated regulatory checks.

## Release Status: Version 1.1 (v1.1.0) Complete

- **Core Architecture (v1.0.0):** Dynamic ingestion across tabular files, searchable documents, OCR scans, and plain text without hardcoded templates or unapproved tariffs.
- **Integrity & Timeline (v1.1.0):** Automated statement quality scoring, multi-month statement merging, cross-month continuity checks, and dormancy detection.
- **Layout Learning & Regulatory Graph (v1.1.0):** Structural layout version tracking, engineer review queues, temporal circular supersession graphs, and step-by-step decision trees.
- **Verification:** Validated with 25 unit tests and the baseline accuracy suite.

## Quick Start

    python -m unittest discover -s tests -v
    python -m iffie.benchmark
    python -m streamlit run app.py
