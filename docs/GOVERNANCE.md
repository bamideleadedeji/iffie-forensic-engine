# IFFIE Model Governance, Evidence Integrity & Commercial Policy

## 1. Human-In-The-Loop Regulatory Governance
- Live circulars harvested from www.cbn.gov.ng or uploaded PDFs (iffie/cbn_scraper.py) enter strictly in PENDING status.
- Only rules explicitly set to APPROVED by an authorized human reviewer evaluate client statements.
- Any transaction lacking an approved rule for its exact date is reported as UNVERIFIED rather than guessed.

## 2. Evidential Chain of Custody
- Every input file is hashed with SHA-256 at ingestion; every CTL row preserves page_no, line_span, and verbatim raw_text.
- Every forensic audit and rule status change appends a chained SHA-256 entry (prev_hash -> entry_hash) to evidence/immutable_audit_ledger.jsonl.

## 3. Commercial Recovery & BOJ Fee Calibration (5% - 10%)
- Recoverable commission bases include only verified CBN tariff overcharges and verified running-balance discrepancies.
- Engagement rates calibrate across 5%, 6%, 7%, 8%, 9%, and 10% based on client account turnover and transaction volume.
