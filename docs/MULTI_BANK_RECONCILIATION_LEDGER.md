# IFFIE Multi-Bank Reconciliation Validation Ledger (`v1`)

- **Baseline Tag:** `multi-bank-reconciliation-v1`
- **Automated Regression Suite:** `66 / 66` unit tests passing (`OK`)
- **Methodology:** 100% Bank-Agnostic & Person-Agnostic CTL-to-CTL Reconciliation (`merge_statements_timeline` + `reconcile_two_ledgers`)

---

## 1. Cross-Institution Reconciliation Summary (`Sender: 11 Monthly PDFs` -> `Receiver: 1 Consolidated 21-Page PDF`)

| Reconciliation Metric | Count / Amount | Forensic Meaning |
|---|---:|---|
| **Sender Outgoing Debits Evaluated (`Statement A`)** | 428 | Merged across 11 sequential monthly statements (`Dec 2025 – Nov 2026`) |
| **Receiver Incoming Credits Evaluated (`Statement B`)** | 69 | Consolidated 21-page corporate statement (`Jan 2025 – May 2026`) |
| **Exact Inter-Bank Transfer Matches (`MATCHED_EXACT`)** | **12** | Verified by amount, counterparty token overlap & settlement window (`0–2d`) |
| **Split Credit Candidates (`SPLIT_CREDIT_CANDIDATE`)** | **0** | No split-settlement anomalies detected |
| **Outside Statement B Coverage Period (`OUTSIDE_STATEMENT_B_PERIOD`)** | **176** | Transactions after `2026-05-20` cleanly isolated from missing-credit claims |
| **Third-Party / Fee / Levy Debits (`THIRD_PARTY_OR_FEE_DEBIT`)** | **136** | Non-counterparty payments, POS purchases, VAT & statutory levies isolated |
| **Remaining Unmatched Outflows (`UNCREDITED_OUTFLOW`)** | **104** | OCR-degraded third-party transfers (`Dec 2025 – Apr 2026`) flagged for review |

---

## 2. Verified Cross-Bank Settlement Trail Examples (SHA-256 Provenance Preserved)
1. `19-Dec-2025` | `NGN 50,000.00` | Sender `p2:14-17` <-> Receiver `p17:57-59` (`0d` same-day settlement)
2. `19-Dec-2025` | `NGN 30,000.00` | Sender `p2:42-45` <-> Receiver `p17:64-66` (`0d` same-day settlement)
3. `28-Jan-2026` | `NGN 60,000.00` | Sender `p3:44-48` <-> Receiver `p18:21-23` (`1d` settlement window)
4. `16-Apr-2026` | `NGN 12,000.00` | Sender `p2:col-tx-1` <-> Receiver `p20:25-27` (`0d` same-day settlement)
5. `24-Apr-2026` | `NGN 5,000.00` | Sender `p2:col-tx-11` <-> Receiver `p20:31-33` (`0d` same-day settlement)
6. `02-May-2026` | `NGN 5,000.00` | Sender `p1:13-17` <-> Receiver `p20:72-74` (`2d` weekend settlement)
7. `11-May-2026` | `NGN 20,000.00` | Sender `p2:53-58` <-> Receiver `p20:82-84` (`0d` same-day settlement)