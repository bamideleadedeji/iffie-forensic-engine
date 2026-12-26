"""Streamlit Interactive Forensic Desk for IFFIE."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile

import pandas as pd
import streamlit as st

from iffie.audit_ledger import append_audit_event, verify_audit_ledger
from iffie.cbn_scraper import harvest_cbn_circulars, harvest_cbn_pdf_bytes
from iffie.cross_reconciler import reconcile_two_ledgers
from iffie.ingestion_pipeline import ingest_document_to_ctl
from iffie.litigation_pack import build_litigation_pack_files
from iffie.report_exporter import run_forensic_audit
from iffie.rule_manager import propose_rule, set_rule_status
from iffie.statutory_levy_checker import propose_levy_rule, set_levy_rule_status

REGISTRY_PATH = Path("rules/cbn_rules_registry.json")
LEVY_REG_PATH = Path("rules/statutory_levy_registry.json")
LEDGER_PATH = Path("evidence/immutable_audit_ledger.jsonl")

st.set_page_config(
    page_title="IFFIE — Institutional Financial Forensic Intelligence Engine",
    layout="wide",
)

st.title("Institutional Financial Forensic Intelligence Engine (IFFIE)")
st.caption(
    "Bank-agnostic ingestion | Canonical Transaction Ledger (CTL) | "
    "SHA-256 Evidence Preservation | Approval-Gated CBN Rule Validation"
)

tab_audit, tab_rules, tab_cross, tab_ledger, tab_case = st.tabs([
    "1. Statement Forensic Audit",
    "2. CBN & Statutory Rule Queue",
    "3. Multi-Bank Reconciliation",
    "4. Immutable Audit Chain",
    "5. Case Investigation Workspace",
])

with tab_audit:
    col_src, col_bank = st.columns([2, 1])
    with col_src:
        input_mode = st.radio(
            "Statement Input Mode",
            ["Upload Statement File (CSV / Excel / PDF / Image / TXT)", "Paste Pure-Text Statement"],
            horizontal=True,
        )
    with col_bank:
        source_bank = st.text_input("Source Bank Label (optional metadata)", value="UNSPECIFIED")
        rate_choice = st.selectbox(
            "Recovery Commission Rate (5% or 10% on Verified CBN Excess Only)",
            ["5%", "10%"],
        )

    uploaded_file = None
    pasted_text = ""
    uploaded_files = []
    if input_mode.startswith("Upload"):
        uploaded_files = st.file_uploader(
            "Upload statement(s) — select 1 file for single audit or multiple sequential months (Jan, Feb, Mar...) for Continuous Timeline",
            type=["csv", "tsv", "xlsx", "xls", "pdf", "png", "jpg", "jpeg", "tif", "tiff", "txt"],
            accept_multiple_files=True,
        )
        uploaded_file = uploaded_files[0] if len(uploaded_files) == 1 else None
    else:
        pasted_text = st.text_area(
            "Paste pure-text bank statement entries",
            height=200,
            placeholder="04/12/2026\nSMS ALERT CHARGE\nREF SMS001\nDR NGN 10.00\nBAL NGN 129,990.00",
        )

    if st.button("Run Forensic Audit", type="primary"):
        has_multi = len(uploaded_files) > 1
        has_upload = uploaded_file is not None
        has_paste = bool(pasted_text.strip())
        if not has_multi and not has_upload and not has_paste:
            st.warning("Upload one or more statement files or paste pure-text statement lines first.")
        elif has_multi:
            try:
                from iffie.timeline_merger import merge_statements_timeline
                with tempfile.TemporaryDirectory() as tmp_d:
                    tr = Path(tmp_d)
                    saved_paths = []
                    for uf in uploaded_files:
                        fp = tr / uf.name
                        fp.write_bytes(uf.getvalue())
                        saved_paths.append(fp)
                    tl_out = merge_statements_timeline(
                        saved_paths,
                        source_bank=source_bank.strip() or "UNSPECIFIED",
                        cbn_registry_path=REGISTRY_PATH,
                        levy_registry_path=LEVY_REG_PATH,
                    )
                    append_audit_event(
                        event_type="UI_MULTI_STATEMENT_TIMELINE",
                        actor="IFFIE_STREAMLIT_DESK",
                        details=tl_out["timeline_summary"],
                        ledger_path=LEDGER_PATH,
                    )
                    st.session_state["iffie_timeline"] = tl_out
                    st.session_state.pop("iffie_bundle", None)
            except Exception as exc:
                st.error(f"Multi-statement timeline halted cleanly: {exc}")
        else:
            st.session_state.pop("iffie_timeline", None)
            try:
                with tempfile.TemporaryDirectory() as tmp_dir:
                    tmp_root = Path(tmp_dir)
                    if has_upload and uploaded_file is not None:
                        in_path = tmp_root / uploaded_file.name
                        in_path.write_bytes(uploaded_file.getvalue())
                    else:
                        in_path = tmp_root / "pasted_statement.txt"
                        in_path.write_text(pasted_text, encoding="utf-8")

                    json_fp, md_fp, bundle = run_forensic_audit(
                        statement_path=in_path,
                        registry_path=REGISTRY_PATH,
                        output_dir=tmp_root / "evidence",
                        source_bank=source_bank.strip() or "UNSPECIFIED",
                    )
                    sel_pct = rate_choice.rstrip("%")
                    pdf_fp, html_fp, risk = build_litigation_pack_files(
                        bundle,
                        output_dir=tmp_root / "evidence",
                        selected_rate_pct=sel_pct,
                    )
                    append_audit_event(
                        event_type="UI_FORENSIC_STATEMENT_AUDIT",
                        actor="IFFIE_STREAMLIT_DESK",
                        details={
                            "source_file": bundle["document_profile"]["source_file"],
                            "source_sha256": bundle["document_profile"]["source_sha256"],
                            "summary_counts": bundle["summary_counts"],
                        },
                        ledger_path=LEDGER_PATH,
                    )
                    st.session_state["iffie_bundle"] = bundle
                    st.session_state["iffie_risk"] = risk
                    st.session_state["iffie_json_bytes"] = json_fp.read_bytes()
                    st.session_state["iffie_json_name"] = json_fp.name
                    st.session_state["iffie_md_bytes"] = md_fp.read_bytes()
                    st.session_state["iffie_md_name"] = md_fp.name
                    st.session_state["iffie_pdf_bytes"] = pdf_fp.read_bytes()
                    st.session_state["iffie_pdf_name"] = pdf_fp.name
                    st.session_state["iffie_html_bytes"] = html_fp.read_bytes()
                    st.session_state["iffie_html_name"] = html_fp.name
            except Exception as exc:
                st.error(f"Audit halted cleanly without guessing values: {exc}")

    if "iffie_bundle" in st.session_state:
        bundle = st.session_state["iffie_bundle"]
        prof = bundle["document_profile"]
        counts = bundle["summary_counts"]
        risk = st.session_state.get("iffie_risk", {})

        integ = bundle.get("statement_integrity", {})
        lfp = bundle.get("layout_fingerprint", {})
        st.success(
            f"Detected `{prof['doc_class']}` (`{lfp.get('layout_label', 'Layout v1')}`, sig `{lfp.get('layout_signature', '')}`) | "
            f"SHA-256: `{prof['source_sha256']}` | "
            f"Statement Integrity: **{integ.get('integrity_score_pct', 0)}%** (`{integ.get('integrity_verdict', '')}`)"
        )
        if integ.get("flags"):
            st.warning("Integrity Review Flags: " + " | ".join(integ["flags"]))
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("CTL Transactions", counts["ctl_transactions"])
        m2.metric("Balance PASS", counts["balance_reconciled_pass"])
        m3.metric("Unresolved Continuity", counts["balance_breaks"])
        m4.metric("Duplicates / Patterns", f"{counts['duplicate_debit_candidates']} / {counts['recurring_deduction_patterns']}")
        m5.metric("CBN Excess / Unverified", f"{counts['cbn_excess_charge_candidates']} / {counts['cbn_unverified_pending_rule']}")

        if risk:
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Forensic Severity Tier", risk["forensic_severity_tier"])
            r2.metric("Verified CBN Recoverable", f"NGN {risk['verified_cbn_excess_recoverable_ngn']}")
            r3.metric("Net Ledger Difference", f"NGN {risk['balance_break_discrepancy_ngn']}")
            r4.metric("Duplicate Exposure", f"NGN {risk['duplicate_candidate_exposure_ngn']}")
            comm = risk.get("commission_schedule", {})
            if comm:
                st.info(
                    f"Verified CBN Excess Base: **NGN {comm['verified_recoverable_base_ngn']}** | "
                    f"Selected Rate (**{comm['selected_rate_pct']}**): Consultant Fee **NGN {comm['consultant_commission_ngn']}** | "
                    f"Net Client Refund: **NGN {comm['net_client_refund_ngn']}**"
                )
                with st.expander("View 5% & 10% Client Recovery Commission Schedule (Verified CBN Excess Only)"):
                    st.dataframe(pd.DataFrame(comm["calibrated_schedule_5_to_10_pct"]), width="stretch")
            prec = risk.get("forensic_precision_metrics", {})
            if prec:
                with st.expander("View Quantitative Forensic Precision Metrics (Extraction / Regulatory / Continuity / Recovery)"):
                    p1, p2, p3, p4 = st.columns(4)
                    ep = prec.get("extraction_precision", {})
                    rp = prec.get("regulatory_precision", {})
                    cp = prec.get("ledger_continuity_precision", {})
                    rv = prec.get("recovery_precision", {})
                    p1.metric("Extraction (CTL / PASS)", f"{ep.get('ctl_transactions_extracted', 0)} / {ep.get('balance_reconciled_pass', 0)}")
                    p2.metric("Regulatory Filter (Eligible / Screened)", f"{rp.get('eligible_fee_or_levy_items', 0)} / {rp.get('total_transactions_screened', 0)}")
                    p3.metric("Continuity Classification", f"{cp.get('continuity_classification_rate_pct', 100.0)}%")
                    p4.metric("Recovery Claimed (Verified)", f"NGN {rv.get('verified_recoverable_ngn', '0.00')}")

        dl1, dl2, dl3, dl4 = st.columns(4)
        with dl1:
            st.download_button("Download Court-Ready PDF Brief", data=st.session_state["iffie_pdf_bytes"], file_name=st.session_state["iffie_pdf_name"], mime="application/pdf")
        with dl2:
            st.download_button("Download Printable HTML Brief", data=st.session_state["iffie_html_bytes"], file_name=st.session_state["iffie_html_name"], mime="text/html")
        with dl3:
            st.download_button("Download SHA-256 JSON Pack", data=st.session_state["iffie_json_bytes"], file_name=st.session_state["iffie_json_name"], mime="application/json")
        with dl4:
            st.download_button("Download Markdown Report", data=st.session_state["iffie_md_bytes"], file_name=st.session_state["iffie_md_name"], mime="text/markdown")

        conf = bundle.get("confidence_analytics", {})
        if conf:
            with st.expander("View Empirical Quality & Confidence Distribution (OCR / Parser / Balance / Rule Coverage)"):
                q1, q2, q3, q4, q5 = st.columns(5)
                q1.metric("OCR Measured", f"{conf.get('ocr_measured_pct', 0)}%")
                q2.metric("Parser Completeness", f"{conf.get('parser_completeness_pct', 0)}%")
                q3.metric("Balance Verification", f"{conf.get('balance_verification_pct', 0)}%")
                q4.metric("Rule Coverage", f"{conf.get('rule_coverage_pct', 0)}%")
                q5.metric("Overall Quality", f"{conf.get('overall_empirical_quality_pct', 0)}%")

        st.subheader("Forensic Findings & Verbatim Evidence")
        if bundle["forensic_findings"]:
            st.dataframe(pd.DataFrame(bundle["forensic_findings"]), width="stretch")
            chains = bundle.get("explainable_decision_chains", [])
            if chains:
                with st.expander("View Explainable Step-by-Step Decision Trees (Transaction -> Policy -> Evidence -> Verdict)"):
                    st.dataframe(pd.DataFrame(chains), width="stretch")
        else:
            st.info("No balance breaks, duplicates, recurring patterns, or debit rule checks triggered.")

        st.subheader("Canonical Transaction Ledger (CTL)")
        if bundle["canonical_transaction_ledger"]:
            st.dataframe(pd.DataFrame(bundle["canonical_transaction_ledger"]), width="stretch")

    if "iffie_timeline" in st.session_state:
        tl = st.session_state["iffie_timeline"]
        ts = tl["timeline_summary"]
        st.success(
            f"Continuous Multi-Statement Timeline: **{ts['statements_merged']} statements** "
            f"(`{ts['timeline_period']}`) | Total CTL Rows: **{ts['total_ctl_transactions']}**"
        )
        t1, t2, t3, t4, t5 = st.columns(5)
        t1.metric("Statements Merged", ts["statements_merged"])
        t2.metric("Cross-Month Gaps", ts["cross_statement_balance_gaps"])
        t3.metric("Dormant Periods", ts["dormant_periods_detected"])
        t4.metric("Recurring Patterns", ts["recurring_patterns_across_months"])
        t5.metric("CBN Excess Charges", ts["cbn_excess_charge_candidates"])

        st.download_button(
            "Download Continuous Timeline JSON Pack",
            data=json.dumps(tl, indent=2).encode("utf-8"),
            file_name="iffie_continuous_timeline.json",
            mime="application/json",
        )
        if tl["dormant_periods"]:
            st.subheader("Dormant Activity Periods Detected")
            st.dataframe(pd.DataFrame(tl["dormant_periods"]), width="stretch")
        st.subheader("Unified Multi-Month Forensic Findings")
        if tl["unified_findings"]:
            st.dataframe(pd.DataFrame(tl["unified_findings"]), width="stretch")
        else:
            st.info("No anomalies detected across the merged timeline.")
        st.subheader("Continuous Canonical Transaction Ledger (CTL)")
        if tl["continuous_ctl"]:
            st.dataframe(pd.DataFrame(tl["continuous_ctl"]), width="stretch")

with tab_rules:
    st.subheader("Live CBN Circular & Guide Harvester (Zero Hardcoded Tariffs)")
    st.caption(
        "Fetch circulars directly from www.cbn.gov.ng or upload an official CBN Guide/Circular PDF; "
        "IFFIE extracts verbatim fee clauses with SHA-256 verification into PENDING status."
    )
    h_col1, h_col2 = st.columns([1, 2])
    with h_col1:
        if st.button("Sync Live Circulars from www.cbn.gov.ng"):
            try:
                h_res = harvest_cbn_circulars(registry_path=REGISTRY_PATH, max_documents=15)
                st.success(
                    f"Scanned {h_res['documents_scanned']} document(s); "
                    f"added {h_res['new_pending_rules_added']} new PENDING rule(s)."
                )
                st.rerun()
            except Exception as exc:
                st.error(f"CBN live sync halted: {exc}")
    with h_col2:
        cbn_pdf = st.file_uploader("Upload Official CBN Circular / Guide PDF", type=["pdf", "txt"], key="cbn_official_pdf")
        if cbn_pdf is not None and st.button("Extract Clauses from Uploaded CBN Document"):
            try:
                p_res = harvest_cbn_pdf_bytes(cbn_pdf.getvalue(), source_label=cbn_pdf.name, registry_path=REGISTRY_PATH)
                st.success(
                    f"SHA-256 `{p_res['source_sha256'][:16]}...`: extracted {p_res['clauses_extracted']} clause(s), "
                    f"added {p_res['new_pending_rules_added']} new PENDING rule(s)."
                )
                st.rerun()
            except Exception as exc:
                st.error(f"CBN extraction halted: {exc}")

    st.divider()
    st.subheader("Approval-Gated CBN Circular Registry")
    rules_data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8")) if REGISTRY_PATH.exists() else []
    if rules_data:
        from iffie.regulatory_graph import classify_temporal_lifecycle
        for r_item in rules_data:
            ef, et = str(r_item.get("effective_from", "")), r_item.get("effective_to")
            r_item["temporal_lifecycle"] = classify_temporal_lifecycle(ef, str(et) if et else None)
            r_item["effective_period"] = f"{ef} -> {et or 'PRESENT'}"
        rules_data.sort(key=lambda r: (0 if r["temporal_lifecycle"] == "ACTIVE" else 1, r.get("effective_from", "")))
        st.dataframe(pd.DataFrame(rules_data), width="stretch")
        r_col1, r_col2, r_col3 = st.columns([2, 1, 1])
        with r_col1:
            selected_rule = st.selectbox("Select Rule ID to Review", [r["rule_id"] for r in rules_data])
        with r_col2:
            new_status = st.selectbox("Set Governance Status", ["APPROVED", "REJECTED", "PENDING"])
        with r_col3:
            st.write("")
            st.write("")
            if st.button("Update Rule Status"):
                set_rule_status(REGISTRY_PATH, selected_rule, new_status)
                st.success(f"Updated `{selected_rule}` to `{new_status}`.")
                st.rerun()

    st.divider()
    st.subheader("Approval-Gated Statutory Levy Registry (EMTL / Stamp Duty & VAT)")
    levy_rules = json.loads(LEVY_REG_PATH.read_text(encoding="utf-8")) if LEVY_REG_PATH.exists() else []
    if levy_rules:
        from iffie.regulatory_graph import classify_temporal_lifecycle
        for l_item in levy_rules:
            ef, et = str(l_item.get("effective_from", "")), l_item.get("effective_to")
            l_item["temporal_lifecycle"] = classify_temporal_lifecycle(ef, str(et) if et else None)
            l_item["effective_period"] = f"{ef} -> {et or 'PRESENT'}"
        levy_rules.sort(key=lambda r: (0 if r["temporal_lifecycle"] == "ACTIVE" else 1, r.get("effective_from", "")))
        st.dataframe(pd.DataFrame(levy_rules), width="stretch")
        lc1, lc2, lc3 = st.columns([2, 1, 1])
        with lc1:
            sel_levy = st.selectbox("Select Statutory Rule ID", [r["rule_id"] for r in levy_rules])
        with lc2:
            levy_status = st.selectbox("Set Levy Status", ["APPROVED", "REJECTED", "PENDING"], key="levy_status_sel")
        with lc3:
            st.write("")
            st.write("")
            if st.button("Update Levy Status"):
                set_levy_rule_status(LEVY_REG_PATH, sel_levy, levy_status)
                st.success(f"Updated `{sel_levy}` to `{levy_status}`.")
                st.rerun()

    st.divider()
    st.subheader("Temporal Regulatory Knowledge Graph (Circulars -> Categories -> Supersessions)")
    from iffie.regulatory_graph import build_regulatory_knowledge_graph
    kg = build_regulatory_knowledge_graph(cbn_registry_path=REGISTRY_PATH, levy_registry_path=LEVY_REG_PATH)
    gs = kg["graph_summary"]
    g1, g2, g3, g4 = st.columns(4)
    g1.metric("Graph Nodes", gs["total_nodes"])
    g2.metric("Graph Edges", gs["total_edges"])
    g3.metric("Approved CBN Rules", gs["approved_cbn_rules"])
    g4.metric("Approved Statutory Rules", gs["approved_statutory_rules"])
    with st.expander("Inspect Regulatory Knowledge Graph Nodes & Supersession Edges"):
        st.dataframe(pd.DataFrame(kg["nodes"]), width="stretch")
        if kg["edges"]:
            st.dataframe(pd.DataFrame(kg["edges"]), width="stretch")

with tab_cross:
    st.subheader("Cross-Statement & Multi-Bank Transfer Reconciliation")
    st.caption(
        "Reconcile Statement A (sending bank or cashbook) debits against Statement B (receiving bank or ERP) credits "
        "by exact reference, exact amount within a date window, or split credits."
    )
    c_a, c_b, c_gap = st.columns([2, 2, 1])
    with c_a:
        files_a = st.file_uploader(
            "Statement A (Sender / Cashbook — select 1 or multiple monthly files)",
            type=["csv", "tsv", "xlsx", "xls", "pdf", "png", "jpg", "jpeg", "tif", "tiff", "txt"],
            accept_multiple_files=True,
            key="cross_file_a",
        )
    with c_b:
        files_b = st.file_uploader(
            "Statement B (Receiver / ERP Ledger — select 1 or multiple monthly files)",
            type=["csv", "tsv", "xlsx", "xls", "pdf", "png", "jpg", "jpeg", "tif", "tiff", "txt"],
            accept_multiple_files=True,
            key="cross_file_b",
        )
    with c_gap:
        day_gap = st.number_input("Max Day Window (+/-)", min_value=0, max_value=14, value=2, step=1)

    if st.button("Run Cross-Statement Reconciliation", type="primary"):
        if not files_a or not files_b:
            st.warning("Upload at least one file for both Statement A and Statement B first.")
        else:
            try:
                with tempfile.TemporaryDirectory() as tmp_d:
                    tr = Path(tmp_d)
                    paths_a: list[Path] = []
                    for idx_a, fa in enumerate(files_a):
                        pa = tr / f"A_{idx_a}_{fa.name}"
                        pa.write_bytes(fa.getvalue())
                        paths_a.append(pa)
                    paths_b: list[Path] = []
                    for idx_b, fb in enumerate(files_b):
                        pb = tr / f"B_{idx_b}_{fb.name}"
                        pb.write_bytes(fb.getvalue())
                        paths_b.append(pb)
                    from iffie.ingestion_pipeline import CanonicalRecord
                    from iffie.timeline_merger import merge_statements_timeline
                    merged_a = [CanonicalRecord(**{**d, "extraction_rules_applied": tuple(d["extraction_rules_applied"])}) for d in merge_statements_timeline(paths_a)["continuous_ctl"]]
                    merged_b = [CanonicalRecord(**{**d, "extraction_rules_applied": tuple(d["extraction_rules_applied"])}) for d in merge_statements_timeline(paths_b)["continuous_ctl"]]
                    batches_a, batches_b = paths_a, paths_b
                    cout = reconcile_two_ledgers(merged_a, merged_b, max_day_gap=int(day_gap))
                    cout["statements_merged_a"] = len(batches_a)
                    cout["statements_merged_b"] = len(batches_b)
                    st.session_state["iffie_cross"] = cout
            except Exception as exc:
                st.error(f"Cross-reconciliation halted cleanly: {exc}")

    if "iffie_cross" in st.session_state:
        cout = st.session_state["iffie_cross"]
        cs = cout["summary"]
        k1, k2, k3, k4, k5, k6 = st.columns(6)
        k1.metric("Matched Exact", cs["matched_exact"])
        k2.metric("Split Credits", cs["split_credit_candidates"])
        k3.metric("Uncredited Outflows", cs["uncredited_outflows"])
        k4.metric("Outside Stmt B Period", cs.get("outside_statement_b_period", 0))
        k5.metric("Third-Party / Fee Debits", cs.get("third_party_or_fee_debits", 0))
        k6.metric("Uncredited Total (NGN)", f"NGN {cs['uncredited_total_ngn']}")
        st.download_button("Download Cross-Reconciliation JSON", data=json.dumps(cout, indent=2).encode("utf-8"), file_name="iffie_cross_reconciliation.json", mime="application/json")
        if cout["reconciliation_items"]:
            st.dataframe(pd.DataFrame(cout["reconciliation_items"]), width="stretch")

    st.divider()
    st.subheader("Simultaneous Multi-Bank Intelligence (3+ Institutions)")
    st.caption("Upload 3 or more bank/wallet statements simultaneously to correlate inter-bank movements and split transfers.")
    mb_files = st.file_uploader(
        "Upload 3+ Bank / Wallet Statements",
        type=["csv", "tsv", "xlsx", "xls", "pdf", "png", "jpg", "jpeg", "tif", "tiff", "txt"],
        accept_multiple_files=True,
        key="multi_bank_files",
    )
    if st.button("Run Simultaneous Multi-Bank Reconciliation"):
        if len(mb_files) < 2:
            st.warning("Upload at least 2 (ideally 3+) statements across institutions.")
        else:
            try:
                from iffie.cross_reconciler import reconcile_multi_bank_statements
                with tempfile.TemporaryDirectory() as tmp_mb:
                    mb_root = Path(tmp_mb)
                    ledgers = {}
                    for mf in mb_files:
                        mfp = mb_root / mf.name
                        mfp.write_bytes(mf.getvalue())
                        _, mrecs = ingest_document_to_ctl(mfp, source_bank=mf.name)
                        ledgers[mf.name] = mrecs
                    st.session_state["iffie_multibank"] = reconcile_multi_bank_statements(ledgers)
            except Exception as exc:
                st.error(f"Multi-bank reconciliation halted: {exc}")

    if "iffie_multibank" in st.session_state:
        mb_out = st.session_state["iffie_multibank"]
        m1, m2, m3 = st.columns(3)
        m1.metric("Accounts Evaluated", len(mb_out["accounts_evaluated"]))
        m2.metric("Inter-Bank Exact Matches", mb_out["total_interbank_exact_matches"])
        m3.metric("Inter-Bank Split Matches", mb_out["total_interbank_split_matches"])
        if mb_out["pair_matches"]:
            st.dataframe(pd.DataFrame(mb_out["pair_matches"]), width="stretch")

with tab_ledger:
    st.subheader("Institutional Operational KPI Dashboard")
    from iffie.kpi_analytics import compute_institutional_kpis
    kpis = compute_institutional_kpis("evidence")
    kp1, kp2, kp3, kp4 = st.columns(4)
    kp1.metric("Statements Audited", kpis["statements_processed"])
    kp2.metric("CTL Rows Processed", kpis["total_ctl_transactions_audited"])
    kp3.metric("Confirmed CBN Overcharges", kpis["confirmed_cbn_excess_charges"])
    kp4.metric("Sealed Case Snapshots", kpis["sealed_investigation_cases"])

    st.divider()
    st.subheader("Immutable SHA-256 Hash-Chained Audit Ledger")
    st.caption(
        "Every forensic audit and CBN rule governance decision is linked via cryptographic SHA-256 digests "
        "(prev_hash -> entry_hash) for tamper-evident chain of custody."
    )
    v_col1, v_col2 = st.columns([1, 2])
    with v_col1:
        if st.button("Verify SHA-256 Chain Integrity", type="primary"):
            ok, count, msg = verify_audit_ledger(LEDGER_PATH)
            st.session_state["iffie_ledger_check"] = (ok, count, msg)
    with v_col2:
        if "iffie_ledger_check" in st.session_state:
            ok, count, msg = st.session_state["iffie_ledger_check"]
            if ok:
                st.success(f"Chain Status: {msg}")
            else:
                st.error(f"Chain Alert: {msg}")

    if not LEDGER_PATH.exists():
        st.info("No chained entries recorded yet. Run an audit in Tab 1 or review a rule in Tab 2 to initialize the ledger.")
    else:
        raw_lines = [ln.strip() for ln in LEDGER_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
        entries = [json.loads(ln) for ln in raw_lines]
        st.download_button("Download Immutable Audit Ledger (.jsonl)", data=LEDGER_PATH.read_bytes(), file_name="immutable_audit_ledger.jsonl", mime="application/x-ndjson")
        display_rows = [
            {
                "seq": e.get("seq"),
                "timestamp_utc": e.get("timestamp_utc"),
                "event_type": e.get("event_type"),
                "actor": e.get("actor"),
                "prev_hash": str(e.get("prev_hash", ""))[:16] + "...",
                "entry_hash": str(e.get("entry_hash", ""))[:16] + "...",
                "details": json.dumps(e.get("details", {})),
            }
            for e in reversed(entries)
        ]
        st.dataframe(pd.DataFrame(display_rows), width="stretch")

    st.divider()
    st.subheader("Learned Institution Layout Fingerprints & Extraction Failure Queue")
    fp_path = Path("rules/layout_fingerprints.json")
    fq_path = Path("rules/extraction_failure_queue.json")
    fp_items = json.loads(fp_path.read_text(encoding="utf-8")) if fp_path.exists() else []
    fq_items = json.loads(fq_path.read_text(encoding="utf-8")) if fq_path.exists() else []
    c_fp, c_fq = st.columns(2)
    with c_fp:
        st.caption("Discovered Statement Layout Versions")
        if fp_items:
            st.dataframe(pd.DataFrame(fp_items), width="stretch")
        else:
            st.info("No layout fingerprints recorded yet.")
    with c_fq:
        st.caption("Self-Learning Extraction Failure Queue (PENDING Review)")
        if fq_items:
            st.dataframe(pd.DataFrame(fq_items), width="stretch")
        else:
            st.info("No extraction anomalies queued.")

    st.divider()
    st.subheader("Document Invariance & 5-Phase Empirical Corpus Scorecard (v2.1.0)")
    st.caption(
        "Verify that financial meaning (CTL semantic hash) stays invariant across presentation formats, "
        "and evaluate real statements in corpus/ across all 5 validation phases."
    )
    inv_col1, inv_col2 = st.columns(2)
    with inv_col1:
        inv_file = st.file_uploader(
            "Test Statement for 4-Format CTL Invariance",
            type=["csv", "tsv", "xlsx", "xls", "pdf", "png", "jpg", "jpeg", "tif", "tiff", "txt"],
            key="inv_test_file",
        )
        if inv_file is not None and st.button("Run Document Invariance Test"):
            try:
                from iffie.invariance_tester import run_document_invariance_suite
                with tempfile.TemporaryDirectory() as tmp_i:
                    ifp = Path(tmp_i) / inv_file.name
                    ifp.write_bytes(inv_file.getvalue())
                    st.session_state["iffie_inv_res"] = run_document_invariance_suite(ifp)
            except Exception as exc:
                st.error(f"Invariance test halted: {exc}")
        if "iffie_inv_res" in st.session_state:
            ires = st.session_state["iffie_inv_res"]
            st.success(
                f"Invariance Rate: **{ires['invariance_match_rate_pct']}%** "
                f"({ires['variants_matched']}/{ires['variants_tested']} variants matched semantic CTL hash)"
            )
            st.dataframe(pd.DataFrame(ires["variants"]), width="stretch")

    with inv_col2:
        if st.button("Run 5-Phase Corpus Benchmark (corpus/)"):
            try:
                from iffie.benchmark import evaluate_real_statement_corpus
                st.session_state["iffie_bench_res"] = evaluate_real_statement_corpus(release_tag="v2.1.0")
            except Exception as exc:
                st.error(f"Corpus benchmark halted: {exc}")
        if "iffie_bench_res" in st.session_state:
            bres = st.session_state["iffie_bench_res"]
            if bres.get("statements_evaluated", 0) == 0:
                st.info(bres.get("message", "No real statements found in corpus/."))
            else:
                st.success(
                    f"Evaluated **{bres['statements_evaluated']}** real statement(s) | "
                    f"Status: `{bres['regression_status']}`"
                )
                st.json(bres["five_phase_validation_scorecard"])

with tab_case:
    st.subheader("Institutional Case Investigation Workspace & Chronological Replay")
    st.caption(
        "Bind client accounts, evidence SHA-256 digests, investigator notes, and chronological replay milestones "
        "into a write-once sealed investigation snapshot."
    )
    from iffie.case_manager import open_or_update_case_workspace, seal_investigation_case

    c1, c2, c3 = st.columns(3)
    with c1:
        case_id = st.text_input("Case ID", placeholder="CASE-2026-001")
        cust_name = st.text_input("Client / Entity Name", placeholder="CLIENT_ENTITY_A")
    with c2:
        inv_name = st.text_input("Lead Investigator", value="LEAD_FORENSIC_AUDITOR")
        acct_lbl = st.text_input("Account / Bank Label", placeholder="INSTITUTION_A-001")
    with c3:
        default_sha = st.session_state.get("iffie_bundle", {}).get("document_profile", {}).get("source_sha256", "")
        ev_sha = st.text_input("Evidence SHA-256 Digest", value=default_sha)
        milestone = st.text_input("Chronological Event Milestone", placeholder="CTL verified and CBN rules evaluated")
    inv_note = st.text_area("Investigator Observation / Hypothesis Note", height=90)

    b_open, b_seal = st.columns(2)
    with b_open:
        if st.button("Record Milestone in Case Workspace", type="primary"):
            if not case_id.strip() or not cust_name.strip():
                st.error("Case ID and Client / Entity Name are required.")
            else:
                try:
                    ws = open_or_update_case_workspace(
                        case_id=case_id.strip(),
                        customer_name=cust_name.strip(),
                        investigator=inv_name.strip() or "LEAD_AUDITOR",
                        account_label=acct_lbl,
                        evidence_sha256=ev_sha,
                        milestone_event=milestone,
                        investigator_note=inv_note,
                    )
                    st.session_state["iffie_case_ws"] = ws
                    st.success(f"Updated Case Workspace `{case_id.strip()}` ({len(ws['chronological_timeline'])} events).")
                except Exception as exc:
                    st.error(str(exc))

    with b_seal:
        if st.button("Seal Write-Once Investigation Snapshot"):
            if not case_id.strip() or not cust_name.strip():
                st.error("Case ID and Client / Entity Name are required to seal.")
            else:
                try:
                    with tempfile.TemporaryDirectory() as tmp_s:
                        rep_stub = Path(tmp_s) / f"{case_id.strip()}_report.json"
                        if "iffie_json_bytes" in st.session_state:
                            rep_stub.write_bytes(st.session_state["iffie_json_bytes"])
                        else:
                            rep_stub.write_text(json.dumps(st.session_state.get("iffie_case_ws", {}), indent=2), encoding="utf-8")
                        snap = seal_investigation_case(
                            case_id=case_id.strip(),
                            customer_name=cust_name.strip(),
                            investigator=inv_name.strip() or "LEAD_AUDITOR",
                            accounts_covered=[acct_lbl.strip()] if acct_lbl.strip() else [],
                            evidence_sha256_list=[ev_sha.strip()] if ev_sha.strip() else [],
                            final_report_path=rep_stub,
                            investigator_notes=inv_note.strip(),
                        )
                        st.session_state["iffie_case_snap"] = snap
                        st.success(f"Case `{case_id.strip()}` sealed permanently | Seal SHA-256: `{snap['snapshot_seal_sha256']}`")
                except Exception as exc:
                    st.error(str(exc))

    if "iffie_case_ws" in st.session_state:
        ws = st.session_state["iffie_case_ws"]
        st.subheader("Chronological Investigation Replay Timeline")
        st.dataframe(pd.DataFrame(ws["chronological_timeline"]), width="stretch")
        if ws.get("investigator_notes"):
            st.subheader("Investigator Notes")
            st.dataframe(pd.DataFrame(ws["investigator_notes"]), width="stretch")

    if "iffie_case_snap" in st.session_state:
        snap = st.session_state["iffie_case_snap"]
        st.download_button(
            "Download Sealed Case Snapshot (.json)",
            data=json.dumps(snap, indent=2).encode("utf-8"),
            file_name=f"case_{snap['case_id']}_snapshot.json",
            mime="application/json",
        )
