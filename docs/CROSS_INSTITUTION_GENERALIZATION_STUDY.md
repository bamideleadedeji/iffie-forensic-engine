# IFFIE Cross-Institution Generalization Study (Phase 2)

- **Frozen Architecture Tag:** `architecture-freeze-v2.2-canonical`
- **Automated Regression Suite:** `68 / 68` unit tests passing (`OK`)
- **Governing Rule:** `Raw Narration (Preserved Verbatim) -> Configurable Alias Lexicon (rules/regulatory_concept_lexicon.json) -> Canonical Regulatory Concept -> Date-Driven CBN/Statutory Rule -> Decision`
- **Core Python Modifications Allowed During Study:** `0`

---

## 1. Validated Institutions Matrix (Accurate Empirical Record)

| Order | Institution | Account / Format | Period | Stmts | CTL Rows | Parser / Continuity | False Refund Claims | Core Code Changed? | Generalization Score |
|---:|---|---|---|---:|---:|---|---:|---|---|
| **1** | **Sterling Bank** | Personal (OCR + Native PDF) | Dec 2025 – Nov 2026 | 11 | 560 | PASS (`100%` Stage 2) | **0 (`NGN 0.00`)** | No | `1` — Pilot |
| **2a** | **First Bank of Nigeria** | Corporate (`2034310360`, 21-pp PDF) | Jan 2025 – May 2026 | 1 | 680 | PASS (`99.85%` bal) | **0 (`NGN 0.00`)** | No | `2` — Cross-Institution Initial |
| **2b** | **First Bank of Nigeria** | Corporate (`2034310360`, Multi-Year) | Jan 2022 – Dec 2024 | 1 | 3,115 | PASS (`99.97%` bal) | **0 (`NGN 0.00`)** | No | — |
| **2c** | **First Bank of Nigeria** | Corporate (`2034310360`, 56-pp PDF) | Jan 2020 – Dec 2021 | 1 | 1,637 | `100%` Parser / `80.23%` Bal | **0 (`NGN 0.00`)** | No | — |
| **3** | **GTBank / Access / Zenith / UBA** | *Pending Consented Statement* | — | — | — | — | — | *Expected: No* | *Target: `3` — Strong Evidence* |

---

## 2. Empirical Proof of Historical `2020` Finance Act VAT Transition (`01-Jan-2020 To 31-Dec-2021`)
- **Document SHA-256:** `ed750e49009831d16e4113f6d960bedd191ca0e5a628b827beab5d58df10b7fa`
- **Statement Period:** `01-Jan-2020 To 31-Dec-2021` (`56` pages, `1,637` CTL rows, Opening Balance `NGN 765,135.45`, Closing Balance `NGN 1,010.74`)
- **Live Regulatory Transition Verified:** In January 2020 (`01-Jan-2020 .. 30-Jan-2020`), First Bank billed `NGN 52.50` (`NGN 50 + 5% VAT`) and `NGN 26.25` (`NGN 25 + 5% VAT`). Starting `02-Feb-2020`, First Bank billed `NGN 53.75` (`NGN 50 + 7.5% VAT`) and `NGN 26.88` (`NGN 25 + 7.5% VAT`). Under the date-driven `TaxPolicy` lookup (`STAT-VAT-2018-001` vs. `STAT-VAT-2020-001`), all `305` screened fee/levy events evaluated lawfully with **`NGN 0.00` false refund claims**.
- **Cumulative Validated Corpus Across 2 Tier-1 Banks (`77` Corporate Months + `12` Personal Months):** **`5,992` real CTL transactions**, **`0` false refund claims**.