"""Stage 2 of downstream forensics: deterministic duplicate-debit detection."""
from __future__ import annotations

from decimal import Decimal
import re

from iffie.forensic_reconciliation import ForensicFinding
from iffie.ingestion_pipeline import CanonicalRecord


def _normalize_narration(text: str) -> str:
    cleaned = re.sub(
        r"(?:RUNNING\s+BALANCE|AVAILABLE\s+BALANCE|BALANCE|BAL)\s*[:\-]?\s*(?:NGN|₦)?\s*[0-9][0-9,]*\.\d{2}",
        "",
        text,
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cleaned).strip().upper()


def detect_duplicate_debits(records: list[CanonicalRecord]) -> list[ForensicFinding]:
    """Flags repeated non-zero debits sharing date, exact amount, and normalized narration or reference."""
    seen: dict[tuple[str, str, str], CanonicalRecord] = {}
    findings: list[ForensicFinding] = []

    for rec in records:
        if Decimal(rec.debit_ngn) <= Decimal("0.00"):
            continue
        identity_key = rec.reference.strip().upper() if rec.reference else _normalize_narration(rec.description)
        key = (rec.tx_date_raw.strip(), rec.debit_ngn, identity_key)

        if key in seen:
            first = seen[key]
            match_basis = f"reference={rec.reference}" if rec.reference else "normalized_narration"
            findings.append(
                ForensicFinding(
                    finding_type="DUPLICATE_DEBIT_CANDIDATE",
                    verification_status="REQUIRES_HUMAN_REVIEW",
                    tx_date_raw=rec.tx_date_raw,
                    amount_ngn=rec.debit_ngn,
                    rule_citation="DETERMINISTIC_DUPLICATE_KEY: (date, debit_amount, reference_or_narration)",
                    evidence_detail=(
                        f"Matched prior debit on page {first.page_no} line {first.line_span} "
                        f"via {match_basis}; confirm whether reversal exists before asserting overcharge."
                    ),
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
        else:
            seen[key] = rec
    return findings