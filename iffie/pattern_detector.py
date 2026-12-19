"""Stage 4 of downstream forensics: recurring fixed-amount deduction detection (Solution 8)."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import re

from iffie.forensic_reconciliation import ForensicFinding
from iffie.ingestion_pipeline import CanonicalRecord

def _clean_narration(text: str) -> str:
    no_bal = re.sub(
        r"(?:RUNNING\s+BALANCE|AVAILABLE\s+BALANCE|BALANCE|BAL)\s*[:\-]?\s*(?:NGN|₦)?\s*[0-9][0-9,]*\.\d{2}",
        "",
        text,
        flags=re.IGNORECASE,
    )
    no_dates = re.sub(
        r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\d{1,2}-[A-Za-z]{3}-\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b",
        "",
        no_bal,
    )
    no_refs = re.sub(r"\b(?:REF|RRN|STAN|SESSION\s*ID)[:\s#-]*[A-Za-z0-9-]+", "", no_dates, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", no_refs).strip().upper()

def detect_recurring_deductions(
    records: list[CanonicalRecord],
    min_occurrences: int = 3,
) -> list[ForensicFinding]:
    """Flags repeated identical debit amounts sharing normalized narration across distinct dates."""
    buckets: dict[tuple[str, str], list[CanonicalRecord]] = defaultdict(list)
    for rec in records:
        if Decimal(rec.debit_ngn) <= Decimal("0.00"):
            continue
        norm = _clean_narration(rec.description)
        buckets[(rec.debit_ngn, norm)].append(rec)

    findings: list[ForensicFinding] = []
    for (amt_str, norm), group in buckets.items():
        distinct_dates = sorted({r.tx_date_raw.strip() for r in group})
        if len(group) < min_occurrences or len(distinct_dates) < 2:
            continue
        total_amt = sum(Decimal(r.debit_ngn) for r in group)
        spans = ", ".join(f"p{r.page_no}:{r.line_span}" for r in group)
        latest = group[-1]
        findings.append(
            ForensicFinding(
                finding_type="RECURRING_DEDUCTION_PATTERN",
                verification_status="VERIFIED_PATTERN_ACROSS_DATES",
                tx_date_raw=f"{distinct_dates[0]} .. {distinct_dates[-1]}",
                amount_ngn=f"{total_amt:.2f}",
                rule_citation=f"PATTERN_RULE: count>={min_occurrences} across >=2 distinct dates",
                evidence_detail=(
                    f"{len(group)} debits of NGN {amt_str} (cumulative NGN {total_amt:.2f}) "
                    f"across {len(distinct_dates)} dates [{', '.join(distinct_dates)}] at [{spans}]."
                ),
                source_file=latest.source_file,
                source_sha256=latest.source_sha256,
                page_no=latest.page_no,
                line_span=latest.line_span,
                raw_text=latest.raw_text,
            )
        )
    return findings