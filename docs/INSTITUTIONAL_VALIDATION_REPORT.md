# IFFIE Institutional Cross-Bank Empirical Validation Report

- **Platform Version:** `v2.2.0` (`54 / 54` automated unit tests passing)
- **Validation Scope:** `1,240` Canonical Transaction Ledger (`CTL`) entries across **2 Tier-1 Nigerian Commercial Banks** (`12` real PDF statements spanning `29` statement-months)
- **Governing Methodology:** Frozen Core Architecture + Regulator-Driven Rule Base (`CBN Regulation -> System Rule -> Bank Statement Validation`)

---

## 1. Cross-Institution Audit Committee Scorecard

| Institutional Metric | Institution 1 (Sterling Bank) | Institution 2 (First Bank of Nigeria) | Combined Corpus |
|---|---:|---:|---:|
| **Statements Validated** | 11 | 1 (21-page consolidated) | **12 Statements** |
| **Calendar Coverage** | Dec 2025 – Nov 2026 (12 mos) | Jan 2025 – May 2026 (17 mos) | **29 Statement-Months** |
| **Document Formats** | Scanned OCR PDF (4) + Searchable PDF (7) | Multi-page Searchable PDF (21 pp) | **Mixed OCR & Native** |
| **CTL Rows Reconstructed** | 560 | 680 | **1,240 CTL Rows** |
| **Evidence Preservation (`SHA-256`)** | PASS (100%) | PASS (100%) | **PASS** |
| **Chronological & Balance Continuity** | PASS (0 cross-month gaps in Stage 2) | PASS (658 / 659 anchored = 99.85%) | **PASS** |
| **Reversal Matching** | PASS (POS + Q2 Card Fee reversals) | PASS (`REV:FIP` + `REV:FIP CHARGES`) | **PASS** |
| **Duplicate Debit False Positives** | 0 | 0 | **0** |
| **Regulatory Eligibility & Origin Routing** | PASS | PASS (Customer memos isolated) | **PASS** |
| **False CBN Refund Claims** | **NGN 0.00 (0 claims)** | **NGN 0.00 (0 claims)** | **NGN 0.00** |
| **Architecture Redesigns Required** | 0 after Stage 1 Freeze | 0 (Zero code changes to ingest) | **Frozen Core** |

---

## 2. Key Institutional Safeguards Verified in Production
1. **Semantic Transaction Origin Isolation:** Customer-initiated transfers (`FIP:MB:`, `FBNMOBILE:`, `OneBank Transfer`, etc.) are classified as `INELIGIBLE_NON_FEE` prior to tariff keyword matching, preventing personal customer payment memos (e.g., *"church maintenance"*, *"generator maintenance"*) from triggering false bank fee audits.
2. **Charging-Unit & Denominator Verification (`INSUFFICIENT_EVIDENCE`):** Per-message rules (`CBN-SMS-2020-001`, `NGN 4.00/message`) require an explicit message-count denominator on the statement before computing excess; periodic/weekly SMS summaries without message counts emit `INSUFFICIENT_EVIDENCE` rather than speculative refund claims.
3. **4-Bucket Forensic Separation & 6-Question Evidentiary Gate:** Ledger continuity exceptions (`REVERSAL_TIMING`, `OUT_OF_ORDER_POSTING`, `UNRESOLVED`) remain strictly isolated from `Verified CBN Recoverable`, and consultant commissions (`5%` or `10%`) apply exclusively to verified regulatory overcharges backed by all 6 legal answers.