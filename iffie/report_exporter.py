"""Evidence-preserving forensic investigation report exporter (JSON + Markdown)."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path

from iffie.cbn_validator import validate_against_cbn_rules
from iffie.duplicate_detector import detect_duplicate_debits
from iffie.forensic_reconciliation import ForensicFinding, check_balance_breaks, infer_reversal_pairs
from iffie.ingestion_pipeline import ingest_document_to_ctl
from iffie.pattern_detector import detect_recurring_deductions

def _enrich_ctl_records_with_findings(
    records: list[object],
    findings: list[object],
) -> list[dict[str, object]]:
    from dataclasses import replace
    by_loc: dict[tuple[int, str, str], list[object]] = {}
    for f in findings:
        key = (int(getattr(f, "page_no")), str(getattr(f, "line_span")), str(getattr(f, "raw_text")))
        by_loc.setdefault(key, []).append(f)

    enriched_dicts: list[dict[str, object]] = []
    for r in records:
        key = (int(getattr(r, "page_no")), str(getattr(r, "line_span")), str(getattr(r, "raw_text")))
        matched = by_loc.get(key, [])
        flags: list[str] = []
        if str(getattr(r, "balance_check", "")).startswith("MISMATCH"):
            flags.append("BALANCE_MISMATCH")
        rule_id = "UNASSIGNED"
        status = "VERIFIED_COMPLIANT" if float(getattr(r, "debit_ngn", "0")) == 0.0 else "UNREVIEWED"

        for f in matched:
            ft = str(getattr(f, "finding_type"))
            vs = str(getattr(f, "verification_status"))
            rc = str(getattr(f, "rule_citation"))
            flags.append(ft)
            if rc and rc not in ("NONE", "NONE_APPROVED_FOR_DATE", "NO_CATEGORY_OR_TIER_MATCH"):
                rule_id = rc.split(" ")[0]
            if ft in ("EXCESS_CHARGE_CANDIDATE", "STATUTORY_LEVY_OVERCHARGE"):
                status = "EXCESS_CHARGE_FLAGGED"
            elif ft in ("BALANCE_BREAK", "DUPLICATE_DEBIT_CANDIDATE", "RECURRING_DEDUCTION_PATTERN") and status != "EXCESS_CHARGE_FLAGGED":
                status = "ANOMALY_FLAGGED"
            elif vs.startswith("UNVERIFIED") and status == "UNREVIEWED":
                status = "UNVERIFIED_RULE"

        updated = replace(
            r,
            applicable_rule_id=rule_id,
            investigation_status=status,
            anomaly_flags=tuple(dict.fromkeys(flags)),
        )
        enriched_dicts.append(updated.to_dict())
    return enriched_dicts

def run_forensic_audit(
    statement_path: str | Path,
    registry_path: str | Path = r"rules\cbn_rules_registry.json",
    output_dir: str | Path = "evidence",
    source_bank: str = "UNSPECIFIED",
) -> tuple[Path, Path, dict[str, object]]:
    """Runs the full dynamic ingestion -> CTL -> forensic checks -> evidence pack pipeline."""
    profile, records = ingest_document_to_ctl(statement_path, source_bank=source_bank)

    from iffie.statutory_levy_checker import check_statutory_levies
    all_bal_findings = check_balance_breaks(records)
    balance_findings = [f for f in all_bal_findings if f.finding_type == "RUNNING_BALANCE_BREAK"]
    timing_offset_findings = [f for f in all_bal_findings if f.finding_type == "POSTING_ORDER_TIMING_OFFSET"]
    reversal_interpretations = infer_reversal_pairs(records)
    duplicate_findings = detect_duplicate_debits(records)
    pattern_findings = detect_recurring_deductions(records)
    cbn_findings = validate_against_cbn_rules(records, registry_path=registry_path)
    levy_findings = check_statutory_levies(records)

    all_findings: list[ForensicFinding] = (
        balance_findings + timing_offset_findings + duplicate_findings + pattern_findings + cbn_findings + levy_findings
    )

    total_debits = sum(Decimal(r.debit_ngn) for r in records)
    total_credits = sum(Decimal(r.credit_ngn) for r in records)
    pass_count = sum(1 for r in records if r.balance_check == "PASS")
    unverified_cbn = sum(
        1 for f in cbn_findings if (f.verification_status.startswith("UNVERIFIED") or f.verification_status.startswith("LEGALLY_INDETERMINATE"))
    )
    excess_cbn = sum(
        1 for f in cbn_findings if f.finding_type == "EXCESS_CHARGE_CANDIDATE"
    )

    out_root = Path(output_dir)
    from iffie.integrity_scorer import compute_statement_integrity
    from iffie.layout_fingerprinter import record_extraction_anomalies, register_layout_fingerprint
    from iffie.regulatory_graph import build_regulatory_knowledge_graph, explain_finding_decision_chain
    integrity = compute_statement_integrity(profile, records)
    layout_fp = register_layout_fingerprint(
        profile, records, source_bank=source_bank, registry_path=out_root / "layout_fingerprints.json"
    )
    queued_anomalies = record_extraction_anomalies(
        profile, records, queue_path=out_root / "extraction_failure_queue.json"
    )
    reg_graph = build_regulatory_knowledge_graph(
        cbn_registry_path=registry_path, graph_out_path=out_root / "regulatory_knowledge_graph.json"
    )
    decision_chains = [explain_finding_decision_chain(f.to_dict(), reg_graph) for f in all_findings]
    generated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    bundle: dict[str, object] = {
        "statement_integrity": integrity,
        "derived_interpretations": {
            "reversal_hypotheses": reversal_interpretations,
            "posting_order_timing_offsets": len(timing_offset_findings),
        },
        "layout_fingerprint": layout_fp,
        "extraction_anomalies_queued": queued_anomalies,
        "regulatory_graph_summary": reg_graph["graph_summary"],
        "explainable_decision_chains": decision_chains,
        "generated_utc": generated_utc,
        "document_profile": {
            "source_file": profile.source_file,
            "source_sha256": profile.source_sha256,
            "doc_class": profile.doc_class,
            "extraction_route": profile.extraction_route,
            "detected_columns": profile.detected_columns,
            "notes": profile.notes,
        },
        "summary_counts": {
            "ctl_transactions": len(records),
            "total_debits_ngn": f"{total_debits:.2f}",
            "total_credits_ngn": f"{total_credits:.2f}",
            "balance_reconciled_pass": pass_count,
            "balance_breaks": len(balance_findings),
            "duplicate_debit_candidates": len(duplicate_findings),
            "recurring_deduction_patterns": len(pattern_findings),
            "cbn_excess_charge_candidates": excess_cbn,
            "cbn_unverified_pending_rule": unverified_cbn,
        },
        "canonical_transaction_ledger": (enriched_ctl := _enrich_ctl_records_with_findings(records, all_findings)),
        "confidence_analytics": __import__("iffie.kpi_analytics", fromlist=["compute_confidence_distribution"]).compute_confidence_distribution(enriched_ctl),
        "forensic_findings": [f.to_dict() for f in all_findings],
    }

    out_root.mkdir(parents=True, exist_ok=True)
    stem = f"{Path(profile.source_file).stem}_{profile.source_sha256[:12]}"
    json_path = out_root / f"{stem}_audit.json"
    md_path = out_root / f"{stem}_report.md"

    json_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")

    md_lines = [
        "# IFFIE Forensic Investigation Report",
        "",
        f"- **Generated (UTC):** `{generated_utc}`",
        f"- **Source File:** `{profile.source_file}`",
        f"- **Source SHA-256:** `{profile.source_sha256}`",
        f"- **Detected Class:** `{profile.doc_class}` (`{profile.extraction_route}`)",
        f"- **CTL Records:** `{len(records)}` | **Total Debits:** `NGN {total_debits:,.2f}` | **Total Credits:** `NGN {total_credits:,.2f}`",
        f"- **Balance Reconciled (`PASS`):** `{pass_count}` | **Balance Breaks:** `{len(balance_findings)}`",
        f"- **Duplicate Candidates:** `{len(duplicate_findings)}` | **Recurring Patterns:** `{len(pattern_findings)}`",
        f"- **CBN Excess Candidates:** `{excess_cbn}` | **CBN Unverified (Pending Rule):** `{unverified_cbn}`",
        "",
        "## Findings & Verbatim Evidence",
        "",
    ]
    if not all_findings:
        md_lines.append("No anomalies or unverified debit items recorded.")
    else:
        for idx, f in enumerate(all_findings, start=1):
            md_lines.extend([
                f"### {idx}. {f.finding_type} — `{f.verification_status}`",
                f"- **Date:** `{f.tx_date_raw}` | **Amount:** `NGN {f.amount_ngn}` | **Location:** `Page {f.page_no}, Lines {f.line_span}`",
                f"- **Rule / Basis:** `{f.rule_citation}`",
                f"- **Detail:** {f.evidence_detail}",
                f"- **Verbatim Text:** `{f.raw_text.replace(chr(10), ' / ')}`",
                "",
            ])

    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    from iffie.audit_ledger import append_audit_event
    append_audit_event(
        event_type="FORENSIC_STATEMENT_AUDIT",
        actor="IFFIE_ENGINE",
        details={
            "source_file": profile.source_file,
            "source_sha256": profile.source_sha256,
            "summary_counts": bundle["summary_counts"],
        },
        ledger_path=out_root / "immutable_audit_ledger.jsonl",
    )
    return json_path, md_path, bundle