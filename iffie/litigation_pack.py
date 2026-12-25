"""Institutional Forensic Risk Summary & Court-Ready PDF / HTML Investigation Brief.

Aggregates only measured findings from the SHA-256 evidence bundle:
- Verified excess over approved CBN fee caps (exact NGN excess recoverable sum)
- Running-balance arithmetic breaks (exact NGN discrepancy)
- Duplicate debit candidates (flagged separately as REQUIRES_HUMAN_REVIEW)
- Recurring deduction patterns across distinct dates
Zero fabricated risk percentages or unapproved tariff assumptions.
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import re

EXCESS_RE = re.compile(
    r"Debit NGN ([0-9]+\.\d{2}) exceeds approved cap NGN ([0-9]+\.\d{2})",
    re.IGNORECASE,
)
MISMATCH_RE = re.compile(
    r"MISMATCH\(expected=([0-9.\-]+),actual=([0-9.\-]+)\)",
    re.IGNORECASE,
)

def compute_forensic_risk_summary(bundle: dict[str, object]) -> dict[str, object]:
    """Computes deterministic exposure totals and an auditable severity tier."""
    findings: list[dict[str, object]] = list(bundle.get("forensic_findings", []))  # type: ignore[arg-type]

    verified_cbn_excess_ngn = Decimal("0.00")
    net_unresolved_ledger_diff_signed = Decimal("0.00")
    duplicate_candidate_ngn = Decimal("0.00")

    verified_cbn_count = 0
    balance_break_count = 0
    reversal_timing_count = 0
    posting_order_count = 0
    duplicate_count = 0
    recurring_count = 0
    unverified_cbn_count = 0

    for f in findings:
        ftype = str(f.get("finding_type", ""))
        status = str(f.get("verification_status", ""))
        detail = str(f.get("evidence_detail", ""))
        amt = Decimal(str(f.get("amount_ngn", "0.00")))

        if ftype == "EXCESS_CHARGE_CANDIDATE" and status == "VERIFIED_AGAINST_APPROVED_RULE":
            has_6q = "6Q_PROOF=" in detail or (bool(f.get("rule_citation")) and bool(f.get("tx_date_raw")))
            m = EXCESS_RE.search(detail)
            if has_6q and m:
                verified_cbn_count += 1
                verified_cbn_excess_ngn += Decimal(m.group(1)) - Decimal(m.group(2))
        elif ftype == "RUNNING_BALANCE_BREAK":
            balance_break_count += 1
            mm = MISMATCH_RE.search(detail)
            if mm:
                net_unresolved_ledger_diff_signed += Decimal(mm.group(2)) - Decimal(mm.group(1))
        elif ftype == "POSTING_ORDER_TIMING_OFFSET":
            if "REVERSAL_TIMING" in detail:
                reversal_timing_count += 1
            else:
                posting_order_count += 1
        elif ftype == "DUPLICATE_DEBIT_CANDIDATE":
            duplicate_count += 1
            duplicate_candidate_ngn += amt
        elif ftype == "RECURRING_DEDUCTION_PATTERN":
            recurring_count += 1
        elif ftype == "CBN_RULE_CHECK" and (status.startswith("UNVERIFIED") or status.startswith("LEGALLY_INDETERMINATE")):
            unverified_cbn_count += 1

    balance_break_discrepancy_ngn = abs(net_unresolved_ledger_diff_signed)
    drivers: list[str] = []
    if verified_cbn_count > 0:
        drivers.append(f"{verified_cbn_count} verified CBN tariff excess debit(s) totaling NGN {verified_cbn_excess_ngn:.2f}")
    if balance_break_count > 0:
        drivers.append(f"{balance_break_count} running-balance arithmetic break(s) totaling NGN {balance_break_discrepancy_ngn:.2f}")
    if duplicate_count > 0:
        drivers.append(f"{duplicate_count} duplicate debit candidate(s) totaling NGN {duplicate_candidate_ngn:.2f} (requires reversal check)")
    if recurring_count > 0:
        drivers.append(f"{recurring_count} recurring deduction pattern(s) across distinct dates")

    if balance_break_count > 0 or verified_cbn_count >= 2:
        tier = "HIGH"
    elif verified_cbn_count == 1 or duplicate_count > 0 or recurring_count > 0:
        tier = "MODERATE"
    else:
        tier = "LOW_OR_UNVERIFIED"

    counts_map: dict[str, object] = dict(bundle.get("summary_counts", {}))  # type: ignore[arg-type]
    ctl_total = int(counts_map.get("ctl_transactions", 0))
    pass_total = int(counts_map.get("balance_reconciled_pass", 0))
    timing_offset_count = reversal_timing_count + posting_order_count
    verified_levy_count = 0
    total_verified_recoverable = verified_cbn_excess_ngn
    total_cont_events = balance_break_count + timing_offset_count
    resolved_cont_events = timing_offset_count
    continuity_precision_pct = round(
        (resolved_cont_events / total_cont_events) * 100.0, 2
    ) if total_cont_events > 0 else 100.0
    eligible_reg_items = verified_cbn_count + verified_levy_count + unverified_cbn_count
    rejected_non_fee = max(0, ctl_total - eligible_reg_items)

    forensic_precision_metrics = {
        "extraction_precision": {
            "ctl_transactions_extracted": ctl_total,
            "balance_reconciled_pass": pass_total,
        },
        "regulatory_precision": {
            "total_transactions_screened": ctl_total,
            "ineligible_non_fee_rejected": rejected_non_fee,
            "eligible_fee_or_levy_items": eligible_reg_items,
            "verified_excess_violations": verified_cbn_count + verified_levy_count,
        },
        "ledger_continuity_precision": {
            "continuity_events_detected": total_cont_events,
            "classified_timing_or_order_offsets": resolved_cont_events,
            "unresolved_continuity_exceptions": balance_break_count,
            "continuity_classification_rate_pct": continuity_precision_pct,
        },
        "recovery_precision": {
            "verified_recoverable_ngn": f"{total_verified_recoverable:.2f}",
            "unverified_or_timing_claims_excluded_ngn": "0.00",
        },
    }

    return {
        "forensic_severity_tier": tier,
        "forensic_precision_metrics": forensic_precision_metrics,
        "verified_cbn_excess_count": verified_cbn_count,
        "verified_cbn_excess_recoverable_ngn": f"{verified_cbn_excess_ngn:.2f}",
        "balance_break_count": balance_break_count,
        "balance_break_discrepancy_ngn": f"{abs(net_unresolved_ledger_diff_signed):.2f}",
        "reversal_timing_count": reversal_timing_count,
        "posting_order_count": posting_order_count,
        "duplicate_candidate_count": duplicate_count,
        "duplicate_candidate_exposure_ngn": f"{duplicate_candidate_ngn:.2f}",
        "recurring_pattern_count": recurring_count,
        "unverified_cbn_items_count": unverified_cbn_count,
        "material_drivers": drivers,
    }

def _pdf_escape(text: str) -> str:
    ascii_safe = text.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

def _write_minimal_pdf(lines: list[str], pdf_path: Path) -> None:
    """Writes a valid multi-page PDF 1.4 document using built-in Type1 Helvetica."""
    wrapped: list[str] = []
    for raw in lines:
        if not raw:
            wrapped.append("")
            continue
        while len(raw) > 92:
            wrapped.append(raw[:92])
            raw = "  " + raw[92:]
        wrapped.append(raw)

    per_page = 48
    pages = [wrapped[i : i + per_page] for i in range(0, max(1, len(wrapped)), per_page)]

    objects: list[bytes] = []
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{4 + idx * 2} 0 R" for idx in range(len(pages)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode("ascii"))
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    for idx, page_lines in enumerate(pages):
        page_obj_num = 4 + idx * 2
        content_obj_num = page_obj_num + 1
        stream_cmds = ["BT", "/F1 9.5 Tf", "45 755 Td", "14 TL"]
        for ln in page_lines:
            stream_cmds.append(f"({_pdf_escape(ln)}) Tj")
            stream_cmds.append("T*")
        stream_cmds.append("ET")
        stream_bytes = ("\n".join(stream_cmds) + "\n").encode("latin-1")

        page_dict = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_obj_num} 0 R >>"
        ).encode("ascii")
        content_obj = (
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"endstream"
        )
        objects.append(page_dict)
        objects.append(content_obj)

    buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(len(buf))
        buf.extend(f"{obj_num} 0 obj\n".encode("ascii"))
        buf.extend(body)
        buf.extend(b"\nendobj\n")

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    pdf_path.write_bytes(bytes(buf))

def build_litigation_pack_files(
    bundle: dict[str, object],
    output_dir: str | Path = "evidence",
    selected_rate_pct: str | None = None,
) -> tuple[Path, Path, dict[str, object]]:
    """Generates a printable HTML brief and court-ready PDF from an IFFIE audit bundle."""
    risk = compute_forensic_risk_summary(bundle)
    comm = compute_recovery_commission_schedule(bundle, risk, selected_rate_pct=selected_rate_pct)
    risk["commission_schedule"] = comm
    prof: dict[str, object] = dict(bundle.get("document_profile", {}))  # type: ignore[arg-type]
    counts: dict[str, object] = dict(bundle.get("summary_counts", {}))  # type: ignore[arg-type]
    findings: list[dict[str, object]] = list(bundle.get("forensic_findings", []))  # type: ignore[arg-type]

    src_file = str(prof.get("source_file", "statement"))
    sha = str(prof.get("source_sha256", ""))
    stem = f"{Path(src_file).stem}_{sha[:12]}"
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    pdf_path = out_root / f"{stem}_brief.pdf"
    html_path = out_root / f"{stem}_brief.html"

    brief_lines = [
        "INSTITUTIONAL FINANCIAL FORENSIC INTELLIGENCE ENGINE (IFFIE)",
        "FORENSIC INVESTIGATION & REGULATORY COMPLIANCE BRIEF",
        "=" * 78,
        f"Generated (UTC)   : {bundle.get('generated_utc', '')}",
        f"Source Document   : {src_file}",
        f"Document Class    : {prof.get('doc_class', '')} ({prof.get('extraction_route', '')})",
        f"Source SHA-256    : {sha}",
        "-" * 78,
        "SECTION A - STATEMENT HEALTH",
        f"FORENSIC SEVERITY TIER              : {risk['forensic_severity_tier']}",
        f"CTL Rows / Debits / Credits         : {counts.get('ctl_transactions', 0)} | NGN {counts.get('total_debits_ngn', '0.00')} | NGN {counts.get('total_credits_ngn', '0.00')}",
        f"Balance Reconciled (PASS)           : {counts.get('balance_reconciled_pass', 0)}",
        "-" * 78,
        "SECTION B - LEDGER CONTINUITY ANALYSIS & REVIEW FINDINGS (NON-CLAIM)",
        f"Net Unresolved Ledger Difference    : NGN {risk['balance_break_discrepancy_ngn']} ({risk['balance_break_count']} unresolved | {risk.get('reversal_timing_count', 0)} reversal timing | {risk.get('posting_order_count', 0)} posting order)",
        f"Duplicate Debit Exposure (Review)   : NGN {risk['duplicate_candidate_exposure_ngn']} ({risk['duplicate_candidate_count']} item(s))",
        f"Recurring Deduction Patterns        : {risk['recurring_pattern_count']}",
        "-" * 78,
        "SECTION C - REGULATORY COMPLIANCE FINDINGS",
        f"Verified CBN Excess Recoverable     : NGN {risk['verified_cbn_excess_recoverable_ngn']} ({risk['verified_cbn_excess_count']} item(s))",
        f"Fee/Levy Items Pending Rule         : {risk['unverified_cbn_items_count']}",
        "-" * 78,
        "SECTION D - FINANCIAL RECOVERY & COMMISSION SCHEDULE (5% & 10% ON VERIFIED EXCESS ONLY)",
        f"Verified Recoverable Base           : NGN {comm['verified_recoverable_base_ngn']}",
        f"Selected Engagement Rate            : {comm['selected_rate_pct']} | Consultant Fee: NGN {comm['consultant_commission_ngn']} | Net Client Refund: NGN {comm['net_client_refund_ngn']}",
        "  Rates: " + " | ".join(f"{r['commission_rate_pct']} -> Fee NGN {r['consultant_fee_ngn']} (Net Client Refund NGN {r['net_client_refund_ngn']})" for r in comm["calibrated_schedule_5_to_10_pct"]),
        "=" * 78,
        "SCHEDULE OF FINDINGS & VERBATIM SOURCE EVIDENCE",
        "",
    ]

    if not findings:
        brief_lines.append("No anomalies or unverified debit items recorded.")
    else:
        for idx, f in enumerate(findings, start=1):
            raw_one_line = str(f.get("raw_text", "")).replace("\n", " / ")
            brief_lines.extend([
                f"[{idx}] {f.get('finding_type')} | STATUS: {f.get('verification_status')}",
                f"    Date: {f.get('tx_date_raw')} | Amount: NGN {f.get('amount_ngn')} | Location: Page {f.get('page_no')}, Lines {f.get('line_span')}",
                f"    Rule / Basis : {f.get('rule_citation')}",
                f"    Detail       : {f.get('evidence_detail')}",
                f"    Verbatim Text: {raw_one_line}",
                "",
            ])

    _write_minimal_pdf(brief_lines, pdf_path)

    escaped_pre = (
        "\n".join(brief_lines)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    html_doc = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<title>IFFIE Forensic Investigation Brief</title>"
        "<style>body{font-family:Segoe UI,Arial,sans-serif;margin:32px;color:#111;}"
        "pre{background:#f8fafc;border:1px solid #cbd5e1;padding:18px;white-space:pre-wrap;font-size:13px;line-height:1.45;}"
        "@media print{body{margin:12mm;}pre{border:none;background:#fff;}}</style></head>"
        f"<body><pre>{escaped_pre}</pre></body></html>\n"
    )
    html_path.write_text(html_doc, encoding="utf-8")
    return pdf_path, html_path, risk
ALLOWED_COMMISSION_RATES = ("5", "10")

def recommend_boj_commission_rate(bundle: dict[str, object], risk: dict[str, object]) -> tuple[str, str]:
    """Calibrates 5%-10% recovery commission by client business scale (account turnover & volume)."""
    counts: dict[str, object] = dict(bundle.get("summary_counts", {}))  # type: ignore[arg-type]
    credits = Decimal(str(counts.get("total_credits_ngn", "0.00")))
    debits = Decimal(str(counts.get("total_debits_ngn", "0.00")))
    turnover = max(credits, debits)
    tx_count = int(counts.get("ctl_transactions", 0))

    if turnover >= Decimal("50000000.00") or tx_count >= 500:
        return "10", "Enterprise / Major Corporate Tier (10%): Turnover >= NGN 50M or >= 500 transactions."
    if turnover >= Decimal("10000000.00") or tx_count >= 250:
        return "9", "Large Commercial Tier (9%): Turnover >= NGN 10M or >= 250 transactions."
    if turnover >= Decimal("2500000.00") or tx_count >= 100:
        return "8", "Upper-Medium Business Tier (8%): Turnover >= NGN 2.5M or >= 100 transactions."
    if turnover >= Decimal("500000.00") or tx_count >= 40:
        return "7", "Medium Shop / Wholesale Tier (7%): Turnover >= NGN 500k or >= 40 transactions."
    if turnover >= Decimal("100000.00") or tx_count >= 15:
        return "6", "Growing Shop Tier (6%): Turnover >= NGN 100k or >= 15 transactions."
    return "5", "Micro / Small Shop Tier (5%): Baseline small-business turnover (< NGN 100k)."

def compute_recovery_commission_schedule(
    bundle: dict[str, object],
    risk: dict[str, object],
    selected_rate_pct: str | None = None,
) -> dict[str, object]:
    """Computes client net refund and consultant commission across 5%, 6%, 7%, 8%, 9%, and 10%."""
    total_recoverable = Decimal(str(risk.get("verified_cbn_excess_recoverable_ngn", "0.00")))

    boj_rate, boj_rationale = recommend_boj_commission_rate(bundle, risk)
    active_rate = selected_rate_pct if selected_rate_pct in ALLOWED_COMMISSION_RATES else "5"

    matrix: list[dict[str, str]] = []
    active_fee = Decimal("0.00")
    active_net = total_recoverable
    for pct_str in ALLOWED_COMMISSION_RATES:
        rate_dec = Decimal(pct_str) / Decimal("100")
        fee_amt = (total_recoverable * rate_dec).quantize(Decimal("0.01"))
        net_client = total_recoverable - fee_amt
        if pct_str == active_rate:
            active_fee = fee_amt
            active_net = net_client
        matrix.append({
            "commission_rate_pct": f"{pct_str}%",
            "consultant_fee_ngn": f"{fee_amt:.2f}",
            "net_client_refund_ngn": f"{net_client:.2f}",
        })

    return {
        "verified_recoverable_base_ngn": f"{total_recoverable:.2f}",
        "boj_recommended_rate_pct": f"{boj_rate}%",
        "boj_rationale": boj_rationale,
        "selected_rate_pct": f"{active_rate}%",
        "consultant_commission_ngn": f"{active_fee:.2f}",
        "net_client_refund_ngn": f"{active_net:.2f}",
        "calibrated_schedule_5_to_10_pct": matrix,
    }
