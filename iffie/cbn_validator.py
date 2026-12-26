"""CBN Regulatory Compliance Engine: Rule Eligibility Layer, Date-Effective Tariff
Verification, and Mandatory 6-Question Evidentiary Gate.

Governing Legal Principle:
  A bank statement is evidence. A CBN rule is the law. A refund exists only
  when all 6 evidentiary answers prove that the law in force on the transaction
  date was violated.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import re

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
    "%d-%b-%y", "%d/%b/%Y", "%d/%b/%y",
)

STATUTORY_KW_RE = re.compile(
    r"\b(?:VAT|VALUE\s+ADDED\s+TAX|EMTL|EMT(?:\s+CHARGE)?|ELECTRONIC\s+MONEY\s+TRANSFER|ELECTRONIC\s+TRANSFER\s+LEVY|STAMP\s+DUTY|GOVT\s+LEVY|FIRS)\b",
    re.IGNORECASE,
)
BANK_FEE_KW_RE = re.compile(
    r"\b(?:SMS\s+ALERT|MAINTENANCE\s+FEE|CARD\s+MAINTENANCE|ACCOUNT\s+MAINTENANCE|COMMISSION|COT|SERVICE\s+CHARGES?|BANK\s+CHARGES?|UPSL\s+CHARGES?|FIP\s+CHARGES?|TRANSFER\s+FEE|NIP\s+FEE|ISSUANCE\s+FEE|STATEMENT\s+FEE)\b",
    re.IGNORECASE,
)

def parse_tx_date_iso(raw_date: str) -> str | None:
    cleaned = raw_date.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None

def classify_rule_eligibility(rec: CanonicalRecord) -> tuple[str, str]:
    """Rule Eligibility Layer: separates ELIGIBLE_STATUTORY_LEVY, ELIGIBLE_CBN_TARIFF, and INELIGIBLE_NON_FEE."""
    debit = Decimal(rec.debit_ngn)
    if debit <= Decimal("0.00"):
        return "INELIGIBLE_NON_FEE", "Credit or zero-debit entry"

    desc = rec.description.upper()
    norm_cat = getattr(rec, "normalized_category", "")

    from iffie.ingestion_pipeline import is_customer_initiated_transfer
    if is_customer_initiated_transfer(desc):
        return "INELIGIBLE_NON_FEE", "Customer-initiated transfer/payment (customer memo excluded from bank fee rules)"

    if norm_cat == "STATUTORY_LEVY" or STATUTORY_KW_RE.search(desc):
        return "ELIGIBLE_STATUTORY_LEVY", "Statutory tax/levy (governed by Finance Act / Stamp Duties Act)"

    if norm_cat == "FEE_OR_CHARGE" or getattr(rec, "channel", "") == "FEE_OR_TAX" or BANK_FEE_KW_RE.search(desc):
        return "ELIGIBLE_CBN_TARIFF", "Bank-imposed fee/charge (governed by CBN Guide to Charges)"

    return "INELIGIBLE_NON_FEE", "Customer principal transfer, merchant purchase, or non-fee entry"

def build_six_question_proof(
    rec: CanonicalRecord,
    rule: CBNRule,
    tx_iso: str,
    actual_debit: Decimal,
    max_lawful: Decimal,
    vat_component_ngn: Decimal = Decimal("0.00"),
    vat_presentation: str = "UNBUNDLED_NO_VAT",
    tier_label: str = "ALL_AMOUNTS",
) -> dict[str, str]:
    """Enforces the 6-Question Evidentiary Gate required before any refund is recognized."""
    excess = (actual_debit - max_lawful).quantize(Decimal("0.01"))
    eff_window = f"{rule.effective_from} to {rule.effective_to or 'PRESENT'}"
    return {
        "Q1_transaction_and_sha256": f"{rec.tx_date_raw} | {rec.description} | SHA256={rec.source_sha256}",
        "Q2_applicable_regulation": f"{rule.circular_number} ({rule.source_citation})",
        "Q3_effective_date_verified": f"PASS (tx_date={tx_iso} within {eff_window})",
        "Q4_max_lawful_charge_ngn": f"{max_lawful:.2f}",
        "Q4b_applicable_tier": tier_label,
        "Q4c_vat_component_ngn": f"{vat_component_ngn:.2f}",
        "Q4d_vat_presentation": vat_presentation,
        "Q5_actual_charged_ngn": f"{actual_debit:.2f}",
        "Q6_recoverable_excess_calculation": f"NGN {actual_debit:.2f} - NGN {max_lawful:.2f} = NGN {excess:.2f}",
    }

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
        if classify_rule_eligibility(p)[0] == "INELIGIBLE_NON_FEE"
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

def resolve_canonical_fee_concept(
    raw_narration: str,
    lexicon_path: str | Path = Path("rules") / "regulatory_concept_lexicon.json",
) -> str:
    """Translates bank-specific fee narrations into canonical CBN concepts via configurable JSON (evidence untouched)."""
    upper = raw_narration.upper()
    lp = Path(lexicon_path)
    if lp.exists():
        mapping = json.loads(lp.read_text(encoding="utf-8"))
        for canonical_concept, aliases in mapping.items():
            for alias in sorted(aliases, key=len, reverse=True):
                pat = r"\b" + re.escape(alias.upper()).replace(r"\ ", r"\s+") + r"\b"
                upper = re.sub(pat, canonical_concept.upper(), upper)
    return upper

def validate_against_cbn_rules(
    records: list[CanonicalRecord],
    registry_path: str | Path = Path("rules") / "cbn_rules_registry.json",
) -> list[ForensicFinding]:
    """Evaluates only ELIGIBLE_CBN_TARIFF transactions against approved, date-effective CBN rules."""
    findings: list[ForensicFinding] = []
    for idx, rec in enumerate(records):
        eligibility, _ = classify_rule_eligibility(rec)
        if eligibility != "ELIGIBLE_CBN_TARIFF":
            continue

        debit = Decimal(rec.debit_ngn)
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
                    verification_status="LEGALLY_INDETERMINATE — Pending Approved CBN Rule",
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

        desc_upper = resolve_canonical_fee_concept(rec.description)
        principal = _find_underlying_principal(rec, idx, records)
        matched_any = False
        for rule in active_rules:
            rule_cat_norm = resolve_canonical_fee_concept(rule.charge_category)
            if rule_cat_norm not in desc_upper:
                continue
            if not _rule_matches_tier(rule, principal):
                continue
            matched_any = True
            unit = (getattr(rule, "charging_unit", "PER_TRANSACTION") or "PER_TRANSACTION").upper()
            ev_req = getattr(rule, "evidence_required", None)
            msg_cnt_m = re.search(r"\b(\d+)\s*(?:SMS|MESSAGES?|ALERTS?)\b", desc_upper)

            if unit == "PER_MESSAGE" and not msg_cnt_m:
                req_note = ev_req or "Number of SMS alerts (denominator)"
                findings.append(
                    ForensicFinding(
                        finding_type="CBN_RULE_CHECK",
                        verification_status="LEGALLY_INDETERMINATE — Missing Denominator (INSUFFICIENT_EVIDENCE)",
                        tx_date_raw=rec.tx_date_raw,
                        amount_ngn=rec.debit_ngn,
                        rule_citation=f"{rule.circular_number} ({rule.source_citation})",
                        evidence_detail=(
                            f"Rule {rule.rule_id} caps charge at NGN {Decimal(rule.max_fee_ngn):.2f} PER_MESSAGE "
                            f"on {tx_iso}, but statement narration lacks message count. Evidence required: {req_note}."
                        ),
                        source_file=rec.source_file,
                        source_sha256=rec.source_sha256,
                        page_no=rec.page_no,
                        line_span=rec.line_span,
                        raw_text=rec.raw_text,
                    )
                )
                continue

            from decimal import ROUND_HALF_UP
            from iffie.statutory_levy_checker import resolve_effective_vat_rate

            multiplier = Decimal(msg_cnt_m.group(1)) if (unit == "PER_MESSAGE" and msg_cnt_m) else Decimal("1")
            base_cap = (Decimal(rule.max_fee_ngn) * multiplier).quantize(Decimal("0.01"))
            vat_rate, vat_cite = resolve_effective_vat_rate(tx_iso)
            expected_vat = (base_cap * vat_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            bundled_lawful_total = (base_cap + expected_vat).quantize(Decimal("0.01"))

            has_separate_vat = any(
                j != idx
                and other.tx_date_raw.strip() == rec.tx_date_raw.strip()
                and "VAT" in other.description.upper()
                and (not rec.reference or not other.reference or rec.reference.strip().upper() == other.reference.strip().upper())
                for j, other in enumerate(records)
            )
            if has_separate_vat:
                vat_presentation = "SEPARATE_LINE"
                max_lawful_line = base_cap
                vat_on_line = Decimal("0.00")
            elif vat_rate > Decimal("0.00") and debit > base_cap:
                vat_presentation = "BUNDLED"
                max_lawful_line = bundled_lawful_total
                vat_on_line = expected_vat
            else:
                vat_presentation = "UNBUNDLED_NO_VAT"
                max_lawful_line = base_cap
                vat_on_line = Decimal("0.00")

            tier_lbl = (
                f"NGN {rule.min_underlying_ngn}..{rule.max_underlying_ngn or 'ABOVE'}"
                if (Decimal(rule.min_underlying_ngn or "0.00") > Decimal("0.00") or rule.max_underlying_ngn is not None)
                else "ALL_AMOUNTS"
            )

            if debit > max_lawful_line + Decimal("0.01"):
                proof6 = build_six_question_proof(
                    rec,
                    rule,
                    tx_iso,
                    debit,
                    max_lawful_line,
                    vat_component_ngn=vat_on_line,
                    vat_presentation=vat_presentation,
                    tier_label=tier_lbl,
                )
                tier_note = f" (underlying principal NGN {principal:.2f}, tier {tier_lbl})" if principal is not None else ""
                vat_note = f" [Base Cap NGN {base_cap:.2f} + VAT NGN {vat_on_line:.2f} ({vat_presentation}) = Max Lawful NGN {max_lawful_line:.2f}; {vat_cite}]"
                findings.append(
                    ForensicFinding(
                        finding_type="EXCESS_CHARGE_CANDIDATE",
                        verification_status="VERIFIED_AGAINST_APPROVED_RULE",
                        tx_date_raw=rec.tx_date_raw,
                        amount_ngn=rec.debit_ngn,
                        rule_citation=f"{rule.circular_number} ({rule.source_citation})",
                        evidence_detail=(
                            f"Debit NGN {debit:.2f} exceeds approved cap NGN {max_lawful_line:.2f} "
                            f"for category '{rule.charge_category}' on {tx_iso}{tier_note}{vat_note}. | "
                            f"6Q_PROOF={json.dumps(proof6, sort_keys=True)}"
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
                    verification_status="LEGALLY_INDETERMINATE — Pending Approved CBN Rule",
                    tx_date_raw=rec.tx_date_raw,
                    amount_ngn=rec.debit_ngn,
                    rule_citation="NO_CATEGORY_OR_TIER_MATCH",
                    evidence_detail=f"No APPROVED rule category/tier matched bank fee narration on {tx_iso}.",
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
    return findings