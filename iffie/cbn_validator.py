"""Stage 3 of downstream forensics: date-effective & tier-aware CBN rule validation.

Evaluates debits strictly against entries in rules/cbn_rules_registry.json where
approval_status == 'APPROVED' and effective_from <= tx_date_iso <= effective_to.
Supports both flat fee caps and underlying-principal tiered fee caps.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from iffie.cbn_rules import CBNRule, load_approved_rules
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

def _find_underlying_principal(rec: CanonicalRecord, idx: int, records: list[CanonicalRecord]) -> Decimal | None:
    peers = [
        other
        for j, other in enumerate(records)
        if j != idx and other.tx_date_raw.strip() == rec.tx_date_raw.strip()
    ]
    if rec.reference:
        ref_peers = [
            p for p in peers
            if p.reference and p.reference.strip().upper() == rec.reference.strip().upper()
        ]
        if ref_peers:
            peers = ref_peers
    non_fee = [
        max(Decimal(p.debit_ngn), Decimal(p.credit_ngn))
        for p in peers
        if "FEE" not in p.description.upper() and "CHARGE" not in p.description.upper() and "VAT" not in p.description.upper()
    ]
    return max(non_fee) if non_fee else None

def _rule_matches_tier(rule: CBNRule, principal: Decimal | None) -> bool:
    min_u = Decimal(rule.min_underlying_ngn or "0.00")
    max_u = Decimal(rule.max_underlying_ngn) if rule.max_underlying_ngn is not None else None
    if min_u == Decimal("0.00") and max_u is None:
        return True
    if principal is None:
        return False
    if principal < min_u:
        return False
    if max_u is not None and principal > max_u:
        return False
    return True

def validate_against_cbn_rules(
    records: list[CanonicalRecord],
    registry_path: str | Path = r"rules\cbn_rules_registry.json",
) -> list[ForensicFinding]:
    """Compares debits against approved date-effective & tier-aware CBN rules."""
    findings: list[ForensicFinding] = []
    for idx, rec in enumerate(records):
        debit = Decimal(rec.debit_ngn)
        if debit <= Decimal("0.00"):
            continue
        is_bank_fee_or_levy = (
            getattr(rec, "normalized_category", "") in ("FEE_OR_CHARGE", "STATUTORY_LEVY")
            or getattr(rec, "channel", "") == "FEE_OR_TAX"
        )
        if not is_bank_fee_or_levy:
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
        principal = _find_underlying_principal(rec, idx, records)
        matched_any = False
        for rule in active_rules:
            if rule.charge_category.upper() not in desc_upper:
                continue
            if not _rule_matches_tier(rule, principal):
                continue
            matched_any = True
            cap = Decimal(rule.max_fee_ngn)
            if debit > cap:
                tier_note = f" (underlying principal NGN {principal:.2f})" if principal is not None else ""
                findings.append(
                    ForensicFinding(
                        finding_type="EXCESS_CHARGE_CANDIDATE",
                        verification_status="VERIFIED_AGAINST_APPROVED_RULE",
                        tx_date_raw=rec.tx_date_raw,
                        amount_ngn=rec.debit_ngn,
                        rule_citation=f"{rule.circular_number} ({rule.source_citation})",
                        evidence_detail=(
                            f"Debit NGN {debit:.2f} exceeds approved cap NGN {cap:.2f} "
                            f"for category '{rule.charge_category}' on {tx_iso}{tier_note}."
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
                    rule_citation="NO_CATEGORY_OR_TIER_MATCH",
                    evidence_detail=f"No APPROVED rule category/tier matched narration on {tx_iso}.",
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
    return findings