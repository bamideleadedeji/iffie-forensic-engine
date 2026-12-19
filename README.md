# Institutional Financial Forensic Intelligence Engine (IFFIE)

Bank-agnostic statement ingestion, Canonical Transaction Ledger (CTL) normalization, verbatim evidence preservation, running-balance verification, duplicate/recurring deduction detection, and approval-gated Central Bank of Nigeria (CBN) regulatory rule validation.

## Core Design Principles

1. Zero Hardcoded Bank Templates: Classifies incoming documents dynamically at runtime (STRUCTURED_TABULAR, STRUCTURED_SPREADSHEET, SEARCHABLE_PDF, IMAGE_SCAN, SCANNED_IMAGE_PDF, UNSTRUCTURED_PURE_TEXT) and auto-verifies Debit/Credit column orientation against running-balance arithmetic.
2. Zero Hardcoded Regulatory Tariffs: All CBN rules live in rules/cbn_rules_registry.json, enter strictly in PENDING status via iffie.rule_manager, and only evaluate transactions when approval_status == APPROVED and effective_from <= tx_date <= effective_to.
3. Verbatim Evidence Preservation: Every CTL row and forensic finding retains source_file, source_sha256, page_no, line_span, raw_text, extraction_rules_applied, and measured Tesseract word confidence (ocr_confidence when OCR is used; null for native text).

## Quick Start

    python -m unittest discover -s tests -v
    python -m iffie.rule_manager list
    python -m iffie.cli statement.txt --bank BANK_NAME
