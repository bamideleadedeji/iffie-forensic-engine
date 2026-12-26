# IFFIE Cross-Institution Generalization Study (Phase 2)

- **Frozen Architecture Tag:** `architecture-freeze-v2.2-canonical`
- **Automated Regression Suite:** `68 / 68` unit tests passing (`OK`)
- **Governing Rule:** `Raw Narration (Preserved Verbatim) -> Configurable Alias Lexicon (rules/regulatory_concept_lexicon.json) -> Canonical Regulatory Concept -> Date-Driven CBN/Statutory Rule -> Decision`
- **Core Python Modifications Allowed During Study:** `0` (Only configurable alias/rule registry updates if a genuine new narration alias or CBN circular is observed)

---

## 1. Cross-Institution Generalization Matrix

| Order | Institution | Account / Format | Period | Stmts | CTL Rows | Parser / Continuity | False Refund Claims | Core Code Changed? | New Aliases Added | Generalization Score |
|---:|---|---|---|---:|---:|---|---:|---|---:|---|
| **1** | **Sterling Bank** | Personal (OCR + Native PDF) | Dec 2025 – Nov 2026 | 11 | 560 | PASS (`100%` Stage 2) | **0 (`NGN 0.00`)** | No | Baseline | `1` — Pilot |
| **2** | **First Bank of Nigeria** | Corporate (21-pp Native PDF) | Jan 2025 – May 2026 | 1 | 680 | PASS (`99.85%` bal) | **0 (`NGN 0.00`)** | No | Baseline | `2` — Cross-Institution Initial |
| **3** | **GTBank** | *Pending Upload* | — | — | — | — | — | *Expected: No* | — | *Target: `3` — Strong Evidence* |
| **4** | **Access Bank** | *Pending Upload* | — | — | — | — | — | *Expected: No* | — | — |
| **5** | **Zenith Bank** | *Pending Upload* | — | — | — | — | — | *Expected: No* | — | *Target: `5` — Broad Generalization* |
| **6** | **UBA / Moniepoint / OPay** | *Pending Upload* | — | — | — | — | — | *Expected: No* | — | — |

---

## 2. High-Volume Multi-Year Stress Test (`01-Jan-2022 To 31-Dec-2024`, Same Frozen Build `architecture-freeze-v2.2-canonical`)
- **Document SHA-256:** `60111ee233418b0ce74d994fc51ef7f5fee918bd8fd71c7f2a40a2e8863b9bb9`
- **Statement Period:** `01-Jan-2022 To 31-Dec-2024` (`36` consecutive months)
- **CTL Transactions Reconstructed:** `3,115` (`100.0%` parser completeness)
- **Balance Continuity:** `3,021 / 3,022` anchored transactions verified (`99.97%`); bridges directly into the `2025–2026` statement (`NGN 85,861.07` closing 31-Dec-2024 == `NGN 85,861.07` opening 2025, forming a **53-month continuous `3,795`-row corporate timeline**)
- **Eligible Fee / Levy Events Screened:** `953`
- **False Refund Claims / Duplicate False Positives:** `0` (`NGN 0.00`)
- **Core Code Changed:** `No` (`0` modifications)
- **Cumulative Validated Corpus:** `4,355` real CTL transactions (`560` Sterling + `680` First Bank 2025–2026 + `3,115` First Bank 2022–2024)
