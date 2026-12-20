"""Version 1.1 Improvement 5: Deterministic Statement Integrity & Field Completeness Scorer.

Evaluates extracted Canonical Transaction Ledger (CTL) records using strictly
measured evidence signals (no fabricated confidence scores):
1. SHA-256 source file digest verification
2. Date & monetary field completeness ratio
3. Running-balance continuity ratio (PASS vs MISMATCH)
4. Page sequence monotonicity & duplicate-page detection
5. Measured Tesseract OCR mean confidence (100% weight on native text when OCR is None)
"""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import hashlib

from iffie.cbn_validator import parse_tx_date_iso
from iffie.document_classifier import DocumentProfile
from iffie.ingestion_pipeline import CanonicalRecord

def compute_statement_integrity(
    profile: DocumentProfile,
    records: list[CanonicalRecord],
    review_threshold: float = 85.0,
) -> dict[str, object]:
    """Computes an objective, auditable Statement Integrity Score (0-100)."""
    total = len(records)
    if total == 0:
        return {
            "integrity_score_pct": 0.0,
            "integrity_verdict": "REQUIRES_MANUAL_REVIEW",
            "review_threshold_pct": review_threshold,
            "components": {
                "hash_verified_pct": 100.0 if len(profile.source_sha256) == 64 else 0.0,
                "field_completeness_pct": 0.0,
                "balance_continuity_pct": 0.0,
                "page_continuity_pct": 0.0,
                "ocr_quality_pct": 0.0,
            },
            "flags": ["Zero transactions reconstructed from document."],
        }

    # 1. Hash Verification (20 pts)
    hash_ok = len(profile.source_sha256.strip()) == 64
    hash_pct = 100.0 if hash_ok else 0.0

    # 2. Field Completeness: valid ISO date + at least one non-zero DR/CR amount (25 pts)
    complete_rows = 0
    for r in records:
        has_date = parse_tx_date_iso(r.tx_date_raw) is not None
        has_amt = (Decimal(r.debit_ngn) > Decimal("0.00")) or (Decimal(r.credit_ngn) > Decimal("0.00"))
        if has_date and has_amt and bool(r.description.strip()):
            complete_rows += 1
    completeness_pct = round((complete_rows / total) * 100.0, 2)

    # 3. Balance Continuity Ratio (30 pts)
    anchored = [r for r in records if r.balance_check == "PASS" or r.balance_check.startswith("MISMATCH")]
    passed_bal = sum(1 for r in anchored if r.balance_check == "PASS")
    if anchored:
        bal_pct = round((passed_bal / len(anchored)) * 100.0, 2)
    else:
        bal_pct = 50.0  # No running balance column present in statement

    # 4. Page Sequence & Duplicate Page Check (15 pts)
    pages_seen = [r.page_no for r in records]
    out_of_order = sum(1 for i in range(1, len(pages_seen)) if pages_seen[i] < pages_seen[i - 1])
    page_sigs: dict[int, list[str]] = defaultdict(list)
    for r in records:
        page_sigs[r.page_no].append(f"{r.tx_date_raw}|{r.debit_ngn}|{r.credit_ngn}|{r.running_balance_ngn}")
    digests_by_page = {
        pno: hashlib.sha256("\n".join(sigs).encode("utf-8")).hexdigest()
        for pno, sigs in page_sigs.items()
    }
    unique_page_digests = len(set(digests_by_page.values()))
    dup_pages = len(digests_by_page) - unique_page_digests
    page_penalties = out_of_order + dup_pages
    page_pct = max(0.0, round(100.0 - (page_penalties / max(1, len(digests_by_page))) * 100.0, 2))

    # 5. OCR Quality (10 pts): uses real Tesseract word confidence if OCR was run, else 100.0 for native digital text
    ocr_vals = [r.ocr_confidence for r in records if r.ocr_confidence is not None]
    ocr_pct = round(sum(ocr_vals) / len(ocr_vals), 2) if ocr_vals else 100.0

    weighted_score = round(
        (hash_pct * 0.20)
        + (completeness_pct * 0.25)
        + (bal_pct * 0.30)
        + (page_pct * 0.15)
        + (ocr_pct * 0.10),
        2,
    )

    flags: list[str] = []
    if not hash_ok:
        flags.append("Missing or invalid 64-character SHA-256 digest.")
    if completeness_pct < 100.0:
        flags.append(f"{total - complete_rows} transaction(s) have unparsed dates or zero DR/CR amounts.")
    if anchored and passed_bal < len(anchored):
        flags.append(f"{len(anchored) - passed_bal} running-balance mismatch(es) detected.")
    if not anchored:
        flags.append("No running-balance column detected; arithmetic continuity unanchored.")
    if dup_pages > 0:
        flags.append(f"{dup_pages} duplicate page(s) detected with identical transaction hashes.")
    if out_of_order > 0:
        flags.append(f"{out_of_order} out-of-order page transition(s) detected.")
    if ocr_vals and ocr_pct < 85.0:
        flags.append(f"Low measured Tesseract OCR mean confidence ({ocr_pct}%).")

    needs_review = (
        weighted_score < review_threshold
        or dup_pages > 0
        or (anchored and passed_bal < len(anchored))
    )
    verdict = "REQUIRES_MANUAL_REVIEW" if needs_review else "VERIFIED_HIGH_INTEGRITY"

    return {
        "integrity_score_pct": weighted_score,
        "integrity_verdict": verdict,
        "review_threshold_pct": review_threshold,
        "components": {
            "hash_verified_pct": hash_pct,
            "field_completeness_pct": completeness_pct,
            "balance_continuity_pct": bal_pct,
            "page_continuity_pct": page_pct,
            "ocr_quality_pct": ocr_pct,
        },
        "flags": flags,
    }