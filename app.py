"""Streamlit Interactive Forensic Desk for IFFIE.

Supports file upload (CSV, Excel, PDF, image, pure text) or pasted plain text,
human-approval CBN rule governance, and SHA-256 evidence pack downloads.
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile

import pandas as pd
import streamlit as st

from iffie.report_exporter import run_forensic_audit
from iffie.rule_manager import propose_rule, set_rule_status

REGISTRY_PATH = Path("rules/cbn_rules_registry.json")

st.set_page_config(
    page_title="IFFIE — Institutional Financial Forensic Intelligence Engine",
    layout="wide",
)

st.title("Institutional Financial Forensic Intelligence Engine (IFFIE)")
st.caption(
    "Bank-agnostic ingestion | Canonical Transaction Ledger (CTL) | "
    "SHA-256 Evidence Preservation | Approval-Gated CBN Rule Validation"
)

tab_audit, tab_rules = st.tabs([
    "1. Statement Forensic Audit",
    "2. CBN Rule Approval Queue",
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

    uploaded_file = None
    pasted_text = ""
    if input_mode.startswith("Upload"):
        uploaded_file = st.file_uploader(
            "Upload statement",
            type=["csv", "tsv", "xlsx", "xls", "pdf", "png", "jpg", "jpeg", "tif", "tiff", "txt"],
        )
    else:
        pasted_text = st.text_area(
            "Paste pure-text bank statement entries",
            height=200,
            placeholder="04/12/2026\nSMS ALERT CHARGE\nREF SMS001\nDR NGN 10.00\nBAL NGN 129,990.00",
        )

    if st.button("Run Forensic Audit", type="primary"):
        has_upload = uploaded_file is not None
        has_paste = bool(pasted_text.strip())
        if not has_upload and not has_paste:
            st.warning("Upload a statement file or paste pure-text statement lines first.")
        else:
            try:
                with tempfile.TemporaryDirectory() as tmp_dir:
                    tmp_root = Path(tmp_dir)
                    if has_upload and uploaded_file is not None:
                        in_path = tmp_root / uploaded_file.name
                        in_path.write_bytes(uploaded_file.getvalue())
                    else:
                        in_path = tmp_root / "pasted_statement.txt"
                        in_path.write_text(pasted_text, encoding="utf-8")

                    from iffie.litigation_pack import build_litigation_pack_files
                    json_fp, md_fp, bundle = run_forensic_audit(
                        statement_path=in_path,
                        registry_path=REGISTRY_PATH,
                        output_dir=tmp_root / "evidence",
                        source_bank=source_bank.strip() or "UNSPECIFIED",
                    )
                    pdf_fp, html_fp, risk = build_litigation_pack_files(bundle, output_dir=tmp_root / "evidence")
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

        st.success(
            f"Detected `{prof['doc_class']}` via `{prof['extraction_route']}` | "
            f"SHA-256: `{prof['source_sha256']}`"
        )

        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("CTL Transactions", counts["ctl_transactions"])
        m2.metric("Balance PASS", counts["balance_reconciled_pass"])
        m3.metric("Balance Breaks", counts["balance_breaks"])
        m4.metric("Duplicates / Patterns", f"{counts['duplicate_debit_candidates']} / {counts['recurring_deduction_patterns']}")
        m5.metric("CBN Excess / Unverified", f"{counts['cbn_excess_charge_candidates']} / {counts['cbn_unverified_pending_rule']}")

        risk = st.session_state.get("iffie_risk", {})
        if risk:
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Forensic Severity Tier", risk["forensic_severity_tier"])
            r2.metric("Verified CBN Recoverable (NGN)", f"NGN {risk['verified_cbn_excess_recoverable_ngn']}")
            r3.metric("Balance Discrepancy (NGN)", f"NGN {risk['balance_break_discrepancy_ngn']}")
            r4.metric("Duplicate Exposure (Review)", f"NGN {risk['duplicate_candidate_exposure_ngn']}")

        dl1, dl2, dl3, dl4 = st.columns(4)
        with dl1:
            st.download_button(
                "Download Court-Ready PDF Brief",
                data=st.session_state["iffie_pdf_bytes"],
                file_name=st.session_state["iffie_pdf_name"],
                mime="application/pdf",
            )
        with dl2:
            st.download_button(
                "Download Printable HTML Brief",
                data=st.session_state["iffie_html_bytes"],
                file_name=st.session_state["iffie_html_name"],
                mime="text/html",
            )
        with dl3:
            st.download_button(
                "Download SHA-256 JSON Evidence Pack",
                data=st.session_state["iffie_json_bytes"],
                file_name=st.session_state["iffie_json_name"],
                mime="application/json",
            )
        with dl4:
            st.download_button(
                "Download Markdown Report",
                data=st.session_state["iffie_md_bytes"],
                file_name=st.session_state["iffie_md_name"],
                mime="text/markdown",
            )

        st.subheader("Forensic Findings & Verbatim Evidence")
        findings_list = bundle["forensic_findings"]
        if not findings_list:
            st.info("No balance breaks, duplicates, recurring patterns, or debit rule checks triggered.")
        else:
            st.dataframe(pd.DataFrame(findings_list), width="stretch")

        st.subheader("Canonical Transaction Ledger (CTL)")
        ctl_list = bundle["canonical_transaction_ledger"]
        if ctl_list:
            st.dataframe(pd.DataFrame(ctl_list), width="stretch")

with tab_rules:
    st.subheader("Live CBN Circular & Guide Harvester (Zero Hardcoded Tariffs)")
    st.caption(
        "Fetch circulars directly from www.cbn.gov.ng or drop an official CBN Guide/Circular PDF; "
        "IFFIE extracts verbatim fee clauses with SHA-256 verification into PENDING status."
    )
    h_col1, h_col2 = st.columns([1, 2])
    with h_col1:
        if st.button("Sync Live Circulars from www.cbn.gov.ng"):
            try:
                from iffie.cbn_scraper import harvest_cbn_circulars
                h_res = harvest_cbn_circulars(registry_path=REGISTRY_PATH, max_documents=15)
                st.success(
                    f"Scanned {h_res['documents_scanned']} document(s) from {h_res['discovered_links']} link(s); "
                    f"added {h_res['new_pending_rules_added']} new PENDING rule(s)."
                )
                if h_res.get("fetch_errors"):
                    with st.expander("View CBN fetch notes"):
                        st.write(h_res["fetch_errors"])
                st.rerun()
            except Exception as exc:
                st.error(f"CBN live sync halted: {exc}")
    with h_col2:
        cbn_pdf = st.file_uploader(
            "Or Upload Official CBN Circular / Guide to Charges PDF",
            type=["pdf", "txt"],
            key="cbn_official_pdf",
        )
        if cbn_pdf is not None and st.button("Extract Clauses from Uploaded CBN Document"):
            try:
                from iffie.cbn_scraper import harvest_cbn_pdf_bytes
                p_res = harvest_cbn_pdf_bytes(
                    pdf_bytes=cbn_pdf.getvalue(),
                    source_label=cbn_pdf.name,
                    registry_path=REGISTRY_PATH,
                )
                st.success(
                    f"SHA-256 `{p_res['source_sha256'][:16]}...`: extracted {p_res['clauses_extracted']} clause(s), "
                    f"added {p_res['new_pending_rules_added']} new PENDING rule(s)."
                )
                st.rerun()
            except Exception as exc:
                st.error(f"CBN document extraction halted: {exc}")

    st.divider()
    st.subheader("Approval-Gated CBN Circular Registry")
    st.caption(
        "New rules enter strictly as PENDING and cannot evaluate transactions until explicitly approved."
    )

    rules_data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8")) if REGISTRY_PATH.exists() else []
    if not rules_data:
        st.info("No CBN rules registered yet. Propose one below.")
    else:
        st.dataframe(pd.DataFrame(rules_data), width="stretch")

        rule_ids = [r["rule_id"] for r in rules_data]
        r_col1, r_col2, r_col3 = st.columns([2, 1, 1])
        with r_col1:
            selected_rule = st.selectbox("Select Rule ID to Review", rule_ids)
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
    st.subheader("Propose New Date-Effective CBN Rule (Starts PENDING)")
    with st.form("propose_cbn_rule_form"):
        c1, c2, c3 = st.columns(3)
        with c1:
            rule_id = st.text_input("Rule ID", placeholder="CBN-NIP-2020-001")
            circular_no = st.text_input("CBN Circular Number", placeholder="FPR/DIR/GEN/CIR/07/042")
        with c2:
            category = st.text_input("Charge Category Keyword", placeholder="NIP TRANSFER FEE")
            max_fee = st.text_input("Max Allowed Fee (NGN)", placeholder="10.00")
        with c3:
            eff_from = st.text_input("Effective From (YYYY-MM-DD)", placeholder="2020-01-01")
            eff_to = st.text_input("Effective To (optional YYYY-MM-DD)", placeholder="")
        citation = st.text_input(
            "Official CBN Guide / Circular Citation",
            placeholder="CBN Guide to Charges (Jan 2020), Sec. 10.4",
        )
        submitted = st.form_submit_button("Submit Rule as PENDING")
        if submitted:
            if not all([rule_id.strip(), circular_no.strip(), category.strip(), max_fee.strip(), eff_from.strip(), citation.strip()]):
                st.error("All fields except Effective To are required.")
            else:
                try:
                    propose_rule(
                        registry_path=REGISTRY_PATH,
                        rule_id=rule_id.strip(),
                        circular_number=circular_no.strip(),
                        charge_category=category.strip(),
                        effective_from=eff_from.strip(),
                        max_fee_ngn=max_fee.strip(),
                        source_citation=citation.strip(),
                        effective_to=eff_to.strip() or None,
                    )
                    st.success(f"Proposed `{rule_id.strip()}` in PENDING status.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
