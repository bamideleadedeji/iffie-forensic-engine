# BAMIDELE ADEDEJI & ASSOCIATES
## Institutional Financial Forensic Intelligence Engine (`IFFIE v2.2.0`) — Capabilities & Preliminary Multi-Institution Validation Brief

- **Platform Architecture:** `architecture-freeze-v2.2-canonical` (`68 / 68` automated regression tests passing)
- **Validated Empirical Corpus:** `4,355` real Canonical Transaction Ledger (`CTL`) entries across `13` consented statements (`2` Tier-1 Nigerian commercial banks, spanning `2022-01-01` through `2026-11-30`)
- **Observed False Refund Claim Rate:** `0.00%` (`NGN 0.00` false recovery claims observed within the validated corpus)

---

## 1. Core Forensic Audit Capabilities (Empirically Demonstrated on Validated Corpus)
1. **Multi-Format & Multi-Year Ledger Reconstruction:**
   - Successfully reconstructed scanned OCR PDFs, multi-page native corporate PDFs, and multi-year statement archives contained within the validation corpus (`3,795` consecutive transactions merged across `53` continuous months with `0` observed cross-statement balance gaps) into a normalized, SHA-256-hashed Canonical Transaction Ledger (`CTL`).
2. **Time-Aware CBN & Statutory Tax Reasoning:**
   - Resolves Central Bank of Nigeria (`CBN`) tariff guides and Nigerian Finance Act / Stamp Duties Act rates strictly by transaction date (`5.0%` historical VAT vs. `7.5%` current VAT, tiered NIP electronic transfer caps, quarterly card maintenance, and EMTL thresholds).
   - Separates `Base Fee + Statutory VAT = Presented Charge` across both separate-line and bundled-VAT bank formats in the validated corpus in accordance with **CBN Guide to Charges (Jan 2020), Sec. 1.2**.
3. **Semantic Origin Isolation & `LEGALLY_INDETERMINATE` Restraint:**
   - Isolates customer-initiated transfer memos from bank-imposed fees prior to regulatory screening and explicitly classifies bulk charges lacking external denominators as `LEGALLY_INDETERMINATE` rather than generating speculative refund claims.
4. **Cross-Bank Transfer Reconciliation (`CTL-to-CTL`):**
   - Reconciles outgoing debits across sending accounts against incoming credits across receiving accounts by reference, counterparty identity, and settlement window while isolating out-of-period and third-party debits.
5. **Structured Evidence Packages for Forensic Review:**
   - Generates structured evidence packages designed to support forensic review and potential litigation. Every engine-identified overcharge candidate is accompanied by a **6-Question Evidentiary Gate**, verbatim source text, page/line coordinates, cryptographic `SHA-256` document hash, and a transparent `5%` / `10%` recovery schedule applied exclusively to rule-verified overcharge candidates.

---

## 2. Preliminary Multi-Institution Validation Summary (`4,355` Real CTL Transactions)

| Validated Ledger | Institution | Period Covered | CTL Rows | Cross-Statement Gaps | Observed False Refund Claims |
|---|---|---|---:|---:|---:|
| **Corporate Consolidated Ledger (53 Months)** | First Bank of Nigeria | `2022-01-01 .. 2026-05-20` | 3,795 | 0 | **0 (`NGN 0.00`)** |
| **Personal Longitudinal Ledger (12 Months)** | Sterling Bank | `2025-12-01 .. 2026-11-30` | 560 | 0 (Stage 2) | **0 (`NGN 0.00`)** |
| **TOTAL VALIDATED CORPUS** | **2 Tier-1 Banks** | **Jan 2022 – Nov 2026** | **4,355** | **0** | **0 (`NGN 0.00`)** |

---

## 3. Validation Boundaries & Known Limitations
- **Validation Basis:** Performed using real consented Nigerian commercial bank statements (`Sterling Bank` and `First Bank of Nigeria`) covering `January 2022 – November 2026` (`4,355` total transactions).
- **Explicit Scope Boundaries:**
  - Two Nigerian commercial institutions validated to date; additional banks and digital wallets (`GTBank`, `Access Bank`, `Zenith Bank`, `UBA`, `Moniepoint`, `OPay`, etc.) are scheduled for Phase 2 validation under the frozen architecture.
  - Regulations outside the validated `2022–2026` period have not yet been tested on live statements.
  - Foreign currency (`USD`/`GBP`/`EUR`) statements and non-Nigerian banking jurisdictions have not been validated.