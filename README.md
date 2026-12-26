# IFFIE Forensic Platform (Version 2.2.0 — Frozen Canonical Architecture)

Institution-agnostic financial forensic platform with normalized Canonical Transaction Ledger (`CTL`) output, cryptographic `SHA-256` evidence preservation, configurable regulatory concept aliases (`rules/regulatory_concept_lexicon.json`), date-driven CBN and statutory tax policy resolution, explicit `LEGALLY_INDETERMINATE` restraint, and multi-bank reconciliation.

## Release & Governance Tags
- `v1.0.0` – `v2.1.0`: Multi-format ingestion (CSV, Excel, native PDF, OCR scans, plain text), statement integrity scoring, cross-month continuity, and case workspace.
- `validation-stage1-freeze`: Sealed Stage 1 longitudinal ledger (`Dec 2025 – Jun 2026`, `360` CTL entries, `0` false refund claims).
- `validation-stage2-checkpoint-nov2026`: Sealed Stage 2 longitudinal ledger (`Jul 2026 – Nov 2026`, `200` CTL entries, `0` cross-month gaps, `0` code changes).
- `cross-institution-validation-v1` & `multi-bank-reconciliation-v1`: Preliminary multi-institution validation and `CTL-to-CTL` cross-bank transfer matching.
- `architecture-freeze-v2.2-canonical`: Externalized narration-to-concept lexicon, date-driven `TaxPolicy` (`Base Fee + Statutory VAT`), semantic transaction origin isolation, and `68 / 68` automated regression tests passing.

## Validated Empirical Corpus & Boundaries
- **Scope:** `4,355` real `CTL` transactions across `13` consented statements from **2 Tier-1 Nigerian commercial banks** (`Sterling Bank` and `First Bank of Nigeria`), spanning `January 2022 – November 2026` (`53` continuous corporate months + `12` personal months).
- **Observed False Refund Claims:** `0` (`NGN 0.00` within the validated corpus).
- **Boundaries:** Two Nigerian commercial institutions validated to date; additional banks and digital wallets (`GTBank`, `Access Bank`, `Zenith Bank`, `UBA`, `Moniepoint`, `OPay`) are scheduled for Phase 2 validation under the frozen core architecture. Foreign currency statements and non-Nigerian jurisdictions have not yet been validated.

## Validation Documentation (`docs/`)
- `docs/STAGE1_VALIDATION_LEDGER.md`
- `docs/STAGE2_VALIDATION_LEDGER.md`
- `docs/CROSS_INSTITUTION_VALIDATION_V1.md`
- `docs/MULTI_BANK_RECONCILIATION_LEDGER.md`
- `docs/CROSS_INSTITUTION_GENERALIZATION_STUDY.md`
- `docs/CLIENT_ENGAGEMENT_CAPABILITIES_BRIEF.md`

## Usage
```bash
python -m unittest discover -s tests -v
python -m streamlit run app.py
```