"""Version 1.1 Improvement 6: Multi-Statement Continuous Timeline Engine.

Merges multiple sequential statements (e.g. Jan, Feb, Mar, Apr) into a single
chronological Canonical Transaction Ledger (CTL), verifying:
1. Cross-statement closing-to-opening balance continuity
2. Dormant activity gaps (>= dormant_days_threshold between transactions)
3. Cross-month recurring deductions, duplicate debits, and CBN rule violations
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from iffie.cbn_validator import parse_tx_date_iso, validate_against_cbn_rules
from iffie.duplicate_detector import detect_duplicate_debits
from iffie.forensic_reconciliation import ForensicFinding, check_balance_breaks
from iffie.ingestion_pipeline import CanonicalRecord, ingest_document_to_ctl
from iffie.pattern_detector import detect_recurring_deductions
from iffie.statutory_levy_checker import check_statutory_levies

def merge_statements_timeline(
    statement_paths: list[str | Path],
    source_bank: str = "UNSPECIFIED",
    cbn_registry_path: str | Path = r"rules\cbn_rules_registry.json",
    levy_registry_path: str | Path = r"rules\statutory_levy_registry.json",
    dormant_days_threshold: int = 30,
) -> dict[str, object]:
    """Ingests multiple statement files, orders them chronologically, and runs unified forensics."""
    per_doc: list[tuple[str, str, list[CanonicalRecord]]] = []
    for sp in statement_paths:
        prof, recs = ingest_document_to_ctl(sp, source_bank=source_bank)
        dated = [parse_tx_date_iso(r.tx_date_raw) for r in recs]
        valid_dates = [d for d in dated if d is not None]
        first_iso = min(valid_dates) if valid_dates else "9999-12-31"
        per_doc.append((first_iso, prof.source_file, recs))

    per_doc.sort(key=lambda item: item[0])

    # Check cross-statement closing -> opening balance continuity
    cross_month_breaks: list[ForensicFinding] = []
    prev_closing: Decimal | None = None
    prev_file = ""

    merged_records: list[CanonicalRecord] = []
    for _, fname, recs in per_doc:
        if not recs:
            continue
        first_rec = recs[0]
        first_bal = Decimal(first_rec.running_balance_ngn) if first_rec.running_balance_ngn is not None else None
        if prev_closing is not None and first_bal is not None:
            expected_first = prev_closing + Decimal(first_rec.credit_ngn) - Decimal(first_rec.debit_ngn)
            if abs(expected_first - first_bal) > Decimal("0.01"):
                cross_month_breaks.append(
                    ForensicFinding(
                        finding_type="CROSS_STATEMENT_BALANCE_GAP",
                        verification_status="VERIFIED_ARITHMETIC_BREAK",
                        tx_date_raw=first_rec.tx_date_raw,
                        amount_ngn=f"{abs(expected_first - first_bal):.2f}",
                        rule_citation="TIMELINE_CONTINUITY: prev_statement_closing + cr - dr == next_opening",
                        evidence_detail=(
                            f"Gap between '{prev_file}' closing NGN {prev_closing:.2f} and '{fname}' "
                            f"first balance NGN {first_bal:.2f} (expected NGN {expected_first:.2f})."
                        ),
                        source_file=first_rec.source_file,
                        source_sha256=first_rec.source_sha256,
                        page_no=first_rec.page_no,
                        line_span=first_rec.line_span,
                        raw_text=first_rec.raw_text,
                    )
                )

        bal_recs = [r for r in recs if r.running_balance_ngn is not None]
        if bal_recs:
            prev_closing = Decimal(bal_recs[-1].running_balance_ngn)  # type: ignore[arg-type]
            prev_file = fname
        merged_records.extend(recs)

    # Detect dormant periods across the merged chronological timeline
    dormant_periods: list[dict[str, object]] = []
    dated_records: list[tuple[str, CanonicalRecord]] = []
    for r in merged_records:
        iso = parse_tx_date_iso(r.tx_date_raw)
        if iso:
            dated_records.append((iso, r))
    dated_records.sort(key=lambda pair: pair[0])

    for i in range(1, len(dated_records)):
        d0_str, r0 = dated_records[i - 1]
        d1_str, r1 = dated_records[i]
        gap_days = (
            datetime.strptime(d1_str, "%Y-%m-%d").date()
            - datetime.strptime(d0_str, "%Y-%m-%d").date()
        ).days
        if gap_days >= dormant_days_threshold:
            dormant_periods.append({
                "from_date": d0_str,
                "to_date": d1_str,
                "dormant_days": gap_days,
                "from_file": r0.source_file,
                "to_file": r1.source_file,
            })

    # Run unified downstream forensics across the continuous multi-month CTL
    intra_breaks = check_balance_breaks(merged_records)
    dup_findings = detect_duplicate_debits(merged_records)
    pattern_findings = detect_recurring_deductions(merged_records)
    cbn_findings = validate_against_cbn_rules(merged_records, registry_path=cbn_registry_path)
    levy_findings = check_statutory_levies(merged_records, registry_path=levy_registry_path)

    all_findings = (
        cross_month_breaks
        + intra_breaks
        + dup_findings
        + pattern_findings
        + cbn_findings
        + levy_findings
    )

    total_debits = sum(Decimal(r.debit_ngn) for r in merged_records)
    total_credits = sum(Decimal(r.credit_ngn) for r in merged_records)
    span_start = dated_records[0][0] if dated_records else "UNKNOWN"
    span_end = dated_records[-1][0] if dated_records else "UNKNOWN"

    return {
        "timeline_summary": {
            "statements_merged": len(per_doc),
            "timeline_period": f"{span_start} .. {span_end}",
            "total_ctl_transactions": len(merged_records),
            "total_debits_ngn": f"{total_debits:.2f}",
            "total_credits_ngn": f"{total_credits:.2f}",
            "cross_statement_balance_gaps": len(cross_month_breaks),
            "dormant_periods_detected": len(dormant_periods),
            "recurring_patterns_across_months": len(pattern_findings),
            "duplicate_debit_candidates": len(dup_findings),
            "cbn_excess_charge_candidates": sum(1 for f in cbn_findings if f.finding_type == "EXCESS_CHARGE_CANDIDATE"),
        },
        "dormant_periods": dormant_periods,
        "unified_findings": [f.to_dict() for f in all_findings],
        "continuous_ctl": [r.to_dict() for r in merged_records],
    }