# IFFIE Forensic Platform (Version 2.1.0)

Bank-agnostic forensic statement platform with normalized ledger output, cryptographic evidence tracking, human-approved rule checks, multi-institution reconciliation, and sealed case records.

## Release History

- **v1.0.0:** Multi-format ingestion across CSV, Excel, PDF, OCR scans, and plain text without hardcoded templates or tariffs.
- **v1.1.0:** Statement integrity scoring, multi-month timeline merging, layout fingerprinting, regulatory graph, and decision chains.
- **v2.0.0:** Enriched CTL v2, case workspace with timeline replay, multi-bank matching, and KPI tracking.
- **v2.1.0:** Cross-format CTL invariance testing and a 5-phase empirical corpus scorecard.

## Usage

    python -m unittest discover -s tests -v
    python -m iffie.benchmark --init-corpus
    python -m iffie.benchmark --release-tag v2.1.0
    python -m streamlit run app.py
