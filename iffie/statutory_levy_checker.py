"""Approval-gated VAT & Electronic Money Transfer Levy (EMTL) / Stamp Duty checker.

Zero hardcoded tax rates or thresholds. Evaluates statutory deductions strictly
against APPROVED, date-effective rules in rules/statutory_levy_registry.json:
- FLAT_THRESHOLD_LEVY (e.g., EMTL / Stamp Duty above a statutory threshold)
- PERCENTAGE_ON_FEE (e.g., VAT linked to an underlying fee debit on same date/ref)
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re

from iffie.cbn_rules import VALID_APPROVAL_STATUSES
from iffie.cbn_validator import parse_tx_date_iso
from iffie.forensic_reconciliation import ForensicFinding
from iffie.ingestion_pipeline import CanonicalRecord

LEVY_KEYWORDS = ("STAMP DUTY", "EMTL", "ELECTRONIC MONEY TRANSFER", "VAT", "VALUE ADDED TAX")

@dataclass(frozen=True)
class StatutoryLevyRule:
    rule_id: str
    statute_citation: str
    levy_type: str
    keyword_pattern: str
    effective_from: str
    effective_to: str | None
    rate_or_flat_ngn: str
    min_underlying_ngn: str = "0.00"
    approval_status: str = "PENDING"

def load_approved_levy_rules(registry_path: str | Path, tx_date_iso: str) -> list[StatutoryLevyRule]:
    p = Path(registry_path)
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    active: list[StatutoryLevyRule] = []
    for item in raw:
        rule = StatutoryLevyRule(**item)
        if rule.approval_status not in VALID_APPROVAL_STATUSES or rule.approval_status != "APPROVED":
            continue
        if tx_date_iso < rule.effective_from:
            continue
        if rule.effective_to and tx_date_iso > rule.effective_to:
            continue
        active.append(rule)
    return active

def _is_statutory_deduction(desc: str) -> bool:
    upper = desc.upper()
    return any(re.search(rf"\b{re.escape(kw)}\b", upper) for kw in LEVY_KEYWORDS)

def check_statutory_levies(
    records: list[CanonicalRecord],
    registry_path: str | Path = r"rules\statutory_levy_registry.json",
) -> list[ForensicFinding]:
    """Verifies VAT and EMTL/Stamp Duty debits against approved statutory rules."""
    findings: list[ForensicFinding] = []

    for idx, rec in enumerate(records):
        debit = Decimal(rec.debit_ngn)
        if debit <= Decimal("0.00") or not _is_statutory_deduction(rec.description):
            continue

        tx_iso = parse_tx_date_iso(rec.tx_date_raw)
        if tx_iso is None:
            findings.append(
                ForensicFinding(
                    finding_type="STATUTORY_LEVY_CHECK",
                    verification_status="UNVERIFIED - Unparsed Transaction Date",
                    tx_date_raw=rec.tx_date_raw,
                    amount_ngn=rec.debit_ngn,
                    rule_citation="NONE",
                    evidence_detail=f"Could not parse transaction date '{rec.tx_date_raw}'.",
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
            continue

        rules = load_approved_levy_rules(registry_path, tx_iso)
        matched_rule = next(
            (r for r in rules if r.keyword_pattern.upper() in rec.description.upper()),
            None,
        )
        if matched_rule is None:
            findings.append(
                ForensicFinding(
                    finding_type="STATUTORY_LEVY_CHECK",
                    verification_status="UNVERIFIED - Pending Approved Statutory Levy Rule",
                    tx_date_raw=rec.tx_date_raw,
                    amount_ngn=rec.debit_ngn,
                    rule_citation="NONE_APPROVED_FOR_LEVY",
                    evidence_detail=f"No APPROVED statutory rule matched '{rec.description}' on {tx_iso}.",
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
            continue

        same_day_peers = [
            other
            for j, other in enumerate(records)
            if j != idx
            and other.tx_date_raw.strip() == rec.tx_date_raw.strip()
            and not _is_statutory_deduction(other.description)
        ]
        if rec.reference:
            ref_peers = [
                p for p in same_day_peers
                if p.reference and p.reference.strip().upper() == rec.reference.strip().upper()
            ]
            if ref_peers:
                same_day_peers = ref_peers

        if matched_rule.levy_type == "FLAT_THRESHOLD_LEVY":
            expected_flat = Decimal(matched_rule.rate_or_flat_ngn)
            threshold = Decimal(matched_rule.min_underlying_ngn)
            qualifying = [
                p for p in same_day_peers
                if max(Decimal(p.debit_ngn), Decimal(p.credit_ngn)) >= threshold
            ]
            if not qualifying or debit != expected_flat:
                reason = (
                    f"No same-day transaction met approved threshold NGN {threshold:.2f}."
                    if not qualifying
                    else f"Flat levy NGN {debit:.2f} does not match approved NGN {expected_flat:.2f}."
                )
                findings.append(
                    ForensicFinding(
                        finding_type="INVALID_STATUTORY_LEVY_CANDIDATE",
                        verification_status="VERIFIED_AGAINST_APPROVED_STATUTE",
                        tx_date_raw=rec.tx_date_raw,
                        amount_ngn=rec.debit_ngn,
                        rule_citation=f"{matched_rule.rule_id} ({matched_rule.statute_citation})",
                        evidence_detail=reason,
                        source_file=rec.source_file,
                        source_sha256=rec.source_sha256,
                        page_no=rec.page_no,
                        line_span=rec.line_span,
                        raw_text=rec.raw_text,
                    )
                )

        elif matched_rule.levy_type == "PERCENTAGE_ON_FEE":
            rate = Decimal(matched_rule.rate_or_flat_ngn)
            fee_peers = [p for p in same_day_peers if Decimal(p.debit_ngn) > Decimal("0.00")]
            expected_taxes = {
                (Decimal(p.debit_ngn) * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                for p in fee_peers
            }
            if not fee_peers or debit not in expected_taxes:
                reason = (
                    f"VAT/percentage levy NGN {debit:.2f} has no paired fee debit on {tx_iso}."
                    if not fee_peers
                    else f"Charged tax NGN {debit:.2f} does not match {rate * 100:.2f}% of paired fee debit(s)."
                )
                findings.append(
                    ForensicFinding(
                        finding_type="INVALID_STATUTORY_LEVY_CANDIDATE",
                        verification_status="VERIFIED_AGAINST_APPROVED_STATUTE",
                        tx_date_raw=rec.tx_date_raw,
                        amount_ngn=rec.debit_ngn,
                        rule_citation=f"{matched_rule.rule_id} ({matched_rule.statute_citation})",
                        evidence_detail=reason,
                        source_file=rec.source_file,
                        source_sha256=rec.source_sha256,
                        page_no=rec.page_no,
                        line_span=rec.line_span,
                        raw_text=rec.raw_text,
                    )
                )

    return findings
