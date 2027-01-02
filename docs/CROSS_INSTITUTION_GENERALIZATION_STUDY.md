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

---

## Empirical Validation Expansion: Structural Layout Class `TWO_NUMERIC_WITH_BALANCE_INDICATOR` (10-Year Multi-Page Ledger)

Following reviewer-approved architectural generalization (`iffie/layout_classifier.py` + `rules/balance_polarity_markers.json`, zero institution-specific rules), IFFIE was evaluated on a 232-page, 10-year corporate ledger (`6,416` CTL rows) featuring omitted zero-value columns (`Amount | Running Balance Cr/C r`) and pre-ledger summary metadata:

| Structural Benchmark | Dominant Layout Class | CTL Rows | Balance PASS | Parser Completeness | Statement Integrity | Verified CBN Recoverable (False Claims) |
|---|---|---:|---:|---:|---:|---:|
| **Institution 1** | `THREE_NUMERIC_COLUMNS` (`DR \| CR \| BAL`) | `1,069` | `1,069` (`100.00%`) | `100.00%` | `100.00%` | `NGN 0.00` |
| **Institution 2** | `DASH_ZERO_COLUMN_PAIR` (`Amt \| - \| BAL`) | `2,996` | `2,996` (`100.00%`) | `100.00%` | `100.00%` | `NGN 0.00` |
| **Institution 3 (Before Layout Layer)** | Unclassified 2-Column Fallback | `6,341` | `0` (`0.00%`) | `96.34%` | `69.08%` | `NGN 0.00` |
| **Institution 3 (After Layout Layer)** | `TWO_NUMERIC_WITH_BALANCE_INDICATOR` | `6,416` | `6,328` (`98.64%`) | `100.00%` | `99.59%` | `NGN 0.00` |

### Evidentiary Classification of Remaining 87 Continuity Exceptions (`1.36%`)

1. **Category A — Month-Boundary Structured Deltas (~80.5% of breaks)**
   - **Observed Pattern:** Repeating signed deltas of `-NGN 1,837.50` (`1,750.00 x 1.05` under 5% VAT), `-NGN 1,881.25` (`1,750.00 x 1.075` after the 7.5% VAT transition), `-NGN 3,225.00`, and `-NGN 6,826.25` were identified across isolated continuity breaks occurring near month-end / month-start boundaries, with immediate balance recovery on the subsequent transaction row (zero cascading error propagation).
   - **Interpretation:** These values are consistent with recurring fee-and-VAT combinations, page-boundary carry-forward omissions, or other ledger-level adjustments occurring near month-end.
   - **Evidence Status:** Strong hypothesis based on recurring mathematical patterns. Independent confirmation would require corresponding ledger evidence or institution documentation.

2. **Category B — Intra-Day Non-Chronological Posting Order (~11.5% of breaks)**
   - **Observed Pattern:** Isolated same-day transaction clusters display temporary signed deltas that offset across adjacent lines within the same date window.
   - **Interpretation:** Probable intra-day posting-order inversion where print sequence differs from settlement sequence.
   - **Evidence Status:** Probable structural hypothesis; preserved as `UNRESOLVED_CONTINUITY_EXCEPTION` without silent reordering.

3. **Category C — Duplicate Candidates (`5` items, `NGN 5,232.50` exposure)**
   - **Observed Pattern:** `2` back-to-back identical debits (`NGN 525.00` on `2017-10-10`, `NGN 4,100.00` on `2017-02-15`) and `3` same-day repeated charges/top-ups on distinct references.
   - **Governance Action:** Flagged, preserved, and escalated as `DUPLICATE_DEBIT_CANDIDATE -> REQUIRES_HUMAN_REVIEW` with `NGN 0.00` unverified recovery claimed.

### Architectural Governance Decision
- **Parser Architecture Status:** **FROZEN (`v2.2.1`)** — Avoid marginal parser tuning toward `100%` on a single document to prevent hidden heuristics or overfitting.
- **Validation Program Status:** **OPEN** — Continue collecting empirical cross-institution evidence across additional institutions (Institutions #4 and #5) to test whether similar isolated discontinuities recur across independent ledgers.

> *"The structural layout engine has demonstrated a substantial improvement in cross-institution generalization, achieving 98.64% running-balance continuity and 99.59% statement integrity without introducing institution-specific parsing rules. The remaining 87 continuity exceptions exhibit recurring, mathematically structured signed deltas rather than random parser behavior, supporting the hypothesis that they arise from ledger-level adjustments or posting-order characteristics. While these patterns are highly suggestive, they should be documented as evidence-based hypotheses rather than definitive accounting classifications unless corroborated by independent ledger documentation. The current results are sufficiently strong to justify freezing the parser architecture and shifting effort toward continued cross-institution validation rather than pursuing marginal gains through additional parser tuning."*