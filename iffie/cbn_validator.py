"""Stage 3 of downstream forensics: date-effective CBN rule validation.

Evaluates debits strictly against entries in rules/cbn_rules_registry.json where
approval_status == 'APPROVED' and effective_from <= tx_date_iso <= effective_to.
Zero hardcoded tariffs or assumed fee caps.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from iffie.cbn_rules import load_approved_rules
from iffie.forensic_reconciliation import ForensicFinding
from iffie.ingestion_pipeline import CanonicalRecord

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%d-%b-%Y",
    "%d-%b-%y",
)


def parse_tx_date_iso(raw_date: str) -> str | None:
    cleaned = raw_date.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def validate_against_cbn_rules(
    records: list[CanonicalRecord],
    registry_path: str | Path = r"rules\cbn_rules_registry.json",
) -> list[ForensicFinding]:
    """Compares debits against approved date-effective CBN rules without guessing."""
    findings: list[ForensicFinding] = []
    for rec in records:
        debit = Decimal(rec.debit_ngn)
        if debit <= Decimal("0.00"):
            continue
        tx_iso = parse_tx_date_iso(rec.tx_date_raw)
        if tx_iso is None:
            findings.append(
                ForensicFinding(
                    finding_type="CBN_RULE_CHECK",
                    verification_status="UNVERIFIED — Unparsed Transaction Date",
                    tx_date_raw=rec.tx_date_raw,
                    amount_ngn=rec.debit_ngn,
                    rule_citation="NONE",
                    evidence_detail=f"Could not normalize date '{rec.tx_date_raw}' to ISO YYYY-MM-DD.",
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
            continue

        active_rules = load_approved_rules(registry_path, tx_iso)
        if not active_rules:
            findings.append(
                ForensicFinding(
                    finding_type="CBN_RULE_CHECK",
                    verification_status="UNVERIFIED — Pending Approved CBN Rule",
                    tx_date_raw=rec.tx_date_raw,
                    amount_ngn=rec.debit_ngn,
                    rule_citation="NONE_APPROVED_FOR_DATE",
                    evidence_detail=f"No APPROVED CBN rule in registry covering {tx_iso}.",
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
            continue

        desc_upper = rec.description.upper()
        matched_any = False
        for rule in active_rules:
            if rule.charge_category.upper() not in desc_upper:
                continue
            matched_any = True
            cap = Decimal(rule.max_fee_ngn)
            if debit > cap:
                findings.append(
                    ForensicFinding(
                        finding_type="EXCESS_CHARGE_CANDIDATE",
                        verification_status="VERIFIED_AGAINST_APPROVED_RULE",
                        tx_date_raw=rec.tx_date_raw,
                        amount_ngn=rec.debit_ngn,
                        rule_citation=f"{rule.circular_number} ({rule.source_citation})",
                        evidence_detail=(
                            f"Debit NGN {debit:.2f} exceeds approved cap NGN {cap:.2f} "
                            f"for category '{rule.charge_category}' on {tx_iso}."
                        ),
                        source_file=rec.source_file,
                        source_sha256=rec.source_sha256,
                        page_no=rec.page_no,
                        line_span=rec.line_span,
                        raw_text=rec.raw_text,
                    )
                )
        if not matched_any:
            findings.append(
                ForensicFinding(
                    finding_type="CBN_RULE_CHECK",
                    verification_status="UNVERIFIED — Pending Approved CBN Rule",
                    tx_date_raw=rec.tx_date_raw,
                    amount_ngn=rec.debit_ngn,
                    rule_citation="NO_CATEGORY_MATCH",
                    evidence_detail=f"No APPROVED rule category matched narration on {tx_iso}.",
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
    return findings