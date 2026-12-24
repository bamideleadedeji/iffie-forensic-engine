# IFFIE Longitudinal Empirical Validation Ledger & Evidence Catalogue

## Governing Institutional Policy (Effective Stage 2 Onward)
> **No functional expansion during Stage 2 (`July–December 2026`). Only evidence-driven robustness improvements that preserve the frozen core architecture and frozen Canonical Transaction Ledger (`CTL`) schema are permitted.**

- **Baseline Tag:** `validation-stage1-freeze`
- **Unit Test Suite:** `52 / 52` passing (`OK`)
- **Immutability Rule:** Once sealed, Stage 1 rows below shall never be rewritten. Any subsequent correction must be appended as `Stage 1 Addendum — Version 1.0`.

---

## 1. Immutable Stage 1 Validation Ledger (`Dec 2025 – Jun 2026`)

| Month | Document Format | CTL Rows | Parser Completeness | OCR Measured | CBN False Positives | Verified Refund | System-Health / Audit Outcome |
|---|---|---:|---:|---:|---:|---:|---|
| **Dec 2025** | Scanned PDF (OCR) | 60 | 100.0% | 85.09% | 0 | NGN 0.00 | Complete reconstruction; 4-bucket recovery governance verified |
| **Jan 2026** | Searchable PDF | 51 | 100.0% | 100.0% | 0 | NGN 0.00 | Cross-month balance bridge (`NGN 23,718.98 -> NGN 23,668.98`) verified (`PASS`) |
| **Feb 2026** | *Not Issued / Missing* | — | — | — | — | — | Automatically inferred 31-day timeline/dormant gap (`2026-01-30 .. 2026-03-02`) |
| **Mar 2026** | Scanned PDF (OCR) | 60 | 100.0% | 82.97% | 0 | NGN 0.00 | Periodic SMS summaries gated by `INSUFFICIENT_EVIDENCE` (missing denominator) |
| **Apr 2026** | Scanned PDF (OCR) | 34 | 100.0% | 83.22% | 0 | NGN 0.00 | Multi-page OCR reconstruction + quarterly card fee isolated (`UNVERIFIED`) |
| **May 2026** | Searchable PDF (`-` zero cols) | 105 | 100.0% | 100.0% | 0 | NGN 0.00 | Dash-zero columns + `DD/Mon/YYYY` dates reconstructed via 2-row arithmetic |
| **Jun 2026** | Searchable PDF (`-` zero cols) | 50 | 100.0% | 100.0% | 0 | NGN 0.00 | Full 7-month timeline (`2025-12-01 .. 2026-06-30`) closed at `NGN 3,370.37` |
| **STAGE 1 TOTAL** | **6 Statements Merged** | **360** | **100.0%** | **82.97%–100%** | **0** | **NGN 0.00** | **Sealed under tag `validation-stage1-freeze` (`Regression Count = 0`)** |

---

## 2. Stage 1 System-Health Stability Metrics

| Stability Metric | Stage 1 Measurement | Audit Interpretation |
|---|---|---|
| **Parser Completeness Trend** | `100.0%` across all 6 statements (`360` CTL rows) | Zero dropped pages or unparsed statement blocks |
| **OCR Confidence Trend** | `82.97% – 85.62%` (scanned) / `100.0%` (searchable) | Below-90% scans automatically flagged for manual review |
| **Rule Coverage Trend** | `100%` deterministic routing (`ELIGIBLE_CBN_TARIFF` vs `ELIGIBLE_STATUTORY_LEVY` vs `INELIGIBLE_NON_FEE`) | Non-fee transfers & statutory levies never pollute CBN fee checks |
| **Continuity Success Rate** | Cross-month chronology preserved across 7 months (`2025-12-01 .. 2026-06-30`) | Missing February gap inferred rather than fabricated |
| **Manual Review Rate** | Triggered strictly on `<90%` OCR scans or `INSUFFICIENT_EVIDENCE` denominators | Zero automated over-claiming |
| **Regression Count** | `0` (`52 / 52` unit tests passing) | All prior fixes preserved across every release |

---

## 3. Evidence Catalogue (`Stage 1`)

| Evidence ID | Observed Month | Root Cause | Architectural / Generic Resolution | Bank-Agnostic? |
|---|---|---|---|---|
| **E-001** | Dec 2025 | Vertical column-major OCR page layout & triplet order | Structural column-major reconstruction + balance arithmetic resolver | Yes |
| **E-002** | Dec 2025 | Accounting balance breaks leaking into client refund calculation | 4-Bucket Forensic Separation + strict `5%`/`10%` commission on verified excess only | Yes |
| **E-003** | Jan 2026 | Same-day reversal / levy posting-order swaps inflating severity | Ledger Continuity Analysis with `2..5` same-day permutation window + `PASS` anchor | Yes |
| **E-004** | Jan 2026 | Statutory levy wording shift (`EMT` -> `EMT CHARGE` -> `STAMP DUTY`) | Regulatory Concept Lexicon mapping statutory aliases to canonical concept | Yes |
| **E-005** | Mar / Apr 2026 | Periodic/weekly SMS totals lacking message count denominator | Charging-unit model (`PER_MESSAGE`) + `INSUFFICIENT_EVIDENCE` verification status | Yes |
| **E-006** | May / Jun 2026 | Slash-month dates (`DD/Mon/YYYY`), `-` zero-amount columns & page footers | Universal `DD[/-]Mon[/-]YYYY` date parser, 2-row arithmetic lookahead & footer tolerance | Yes |