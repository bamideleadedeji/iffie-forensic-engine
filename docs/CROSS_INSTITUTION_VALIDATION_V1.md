# IFFIE Cross-Institution Regulatory Validation v1 (Sealed Baseline)

- **Baseline Tag:** `cross-institution-validation-v1`
- **Automated Regression Suite:** `64 / 64` unit tests passing (`OK`)
- **Governance Principle:** Frozen Core Architecture + Regulator-Driven Rule Base (`CBN Regulation -> System Rule -> Bank Statement Validation`) + Explicit `LEGALLY_INDETERMINATE` Withholding When External Denominators Are Absent

---

## 1. Separated Transaction, Fee, Levy & Regulatory Evaluation Ledger

| Institutional Metric | Sterling Bank (11 Statements) | First Bank of Nigeria (1 Consolidated PDF) | Combined V1 Baseline |
|---|---:|---:|---:|
| **Calendar Coverage** | Dec 2025 – Nov 2026 (`12 mos`) | Jan 2025 – May 2026 (`17 mos`) | **29 Statement-Months** |
| **Document Formats** | Scanned OCR PDF (`4`) + Searchable PDF (`7`) | Multi-page Searchable PDF (`21 pp`) | **Mixed OCR & Native** |
| **Total Transactions Processed (`CTL`)** | 560 | 680 | **1,240** |
| **Customer Transfers / Non-Fee Entries (`INELIGIBLE_NON_FEE`)** | 510 | 513 | **1,023** |
| **Bank Fee Events Screened (`ELIGIBLE_CBN_TARIFF`)** | 31 | 105 | **136** |
| **Statutory Levy Events Isolated (`ELIGIBLE_STATUTORY_LEVY`)** | 19 | 62 | **81** |
| **Bundled-VAT Fees Lawfully Resolved (`Base Cap + 7.5% VAT`)** | 0 (Separate lines) | 88 (`NGN 10.75 / 26.88 / 53.75`) | **88** |
| **Legally Indeterminate Withholdings (`LEGALLY_INDETERMINATE`)** | 31 (Periodic SMS / unmapped) | 17 (Monthly AMC / UPSL) | **48** |
| **Verified Recoverable Overcharges** | **NGN 0.00** | **NGN 0.00** | **NGN 0.00** |
| **False Refund Claims** | **0** | **0** | **0** |

---

## 2. Frozen Baseline Guarantee & Next Validation Phase
1. **Regulatory Engine Frozen (`cross-institution-validation-v1`):** No functional expansion until **Multi-Bank Reconciliation (`Sterling Bank <-> First Bank`)** is validated in Tab 3.
2. **Next Scientific Objective:** Cross-bank transfer matching, settlement timing verification, and cross-institution evidence chain linking between **Sterling Bank** and **First Bank of Nigeria** before onboarding a third Nigerian institution.