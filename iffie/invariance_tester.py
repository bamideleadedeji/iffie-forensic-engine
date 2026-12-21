"""Version 2.1 Document Invariance & Semantic Resilience Engine.

Principle: "Never learn a bank statement; learn banking. Financial meaning
must remain unchanged even when document presentation changes."
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import tempfile

from iffie.cbn_validator import parse_tx_date_iso
from iffie.ingestion_pipeline import CanonicalRecord, ingest_document_to_ctl

def compute_semantic_ctl_hash(records: list[CanonicalRecord]) -> str:
    """Computes a presentation-invariant SHA-256 digest over financial semantics only."""
    semantic_rows = [
        {
            "tx_date_iso": parse_tx_date_iso(r.tx_date_raw) or r.tx_date_raw.strip(),
            "debit_ngn": r.debit_ngn,
            "credit_ngn": r.credit_ngn,
            "running_balance_ngn": r.running_balance_ngn,
            "normalized_category": r.normalized_category,
        }
        for r in records
    ]
    payload = json.dumps(semantic_rows, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

def run_document_invariance_suite(
    statement_path: str | Path,
    source_bank: str = "UNSPECIFIED",
) -> dict[str, object]:
    """Re-renders a real statement across 4 presentation variants and verifies CTL hash invariance."""
    _, baseline_records = ingest_document_to_ctl(statement_path, source_bank=source_bank)
    baseline_hash = compute_semantic_ctl_hash(baseline_records)

    if not baseline_records:
        return {
            "source_file": Path(statement_path).name,
            "baseline_ctl_rows": 0,
            "baseline_semantic_hash": baseline_hash,
            "variants_tested": 0,
            "variants_matched": 0,
            "invariance_match_rate_pct": 0.0,
            "variants": [],
        }

    variant_results: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        # Variant 1: Standard CSV presentation
        v1_csv = t / "variant_standard.csv"
        with open(v1_csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Date", "Description", "Reference", "Debit", "Credit", "Balance"])
            for r in baseline_records:
                w.writerow([r.tx_date_raw, r.description, r.reference or "", r.debit_ngn, r.credit_ngn, r.running_balance_ngn or ""])

        # Variant 2: Swapped Credit/Debit columns + noisy preamble rows
        v2_swap = t / "variant_swapped_cols.csv"
        with open(v2_swap, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["INSTITUTIONAL STATEMENT EXPORT - PAGE 1"])
            w.writerow(["Account Currency: NGN"])
            w.writerow(["Txn Date", "Particulars", "Ref", "Credit", "Debit", "Running Balance"])
            for r in baseline_records:
                w.writerow([r.tx_date_raw, r.description, r.reference or "", r.debit_ngn, r.credit_ngn, r.running_balance_ngn or ""])

        # Variant 3: Tab-delimited TSV with semantic synonyms (Withdrawal / Deposit / Ledger Balance)
        v3_tsv = t / "variant_tab_synonyms.tsv"
        with open(v3_tsv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t")
            w.writerow(["Posting Date", "Narration", "Reference", "Withdrawal", "Deposit", "Ledger Balance"])
            for r in baseline_records:
                w.writerow([r.tx_date_raw, r.description, r.reference or "", r.debit_ngn, r.credit_ngn, r.running_balance_ngn or ""])

        # Variant 4: Unstructured Pure-Text presentation with semantic DR/CR synonyms
        import re as _re
        v4_txt = t / "variant_pure_text.txt"
        txt_blocks: list[str] = ["STATEMENT CONTINUATION\n"]
        for r in baseline_records:
            clean_narr = _re.sub(r"(?:DR|CR|DEBIT|CREDIT|BAL|BALANCE|NGN|[0-9,]+\.\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})", " ", r.description, flags=_re.I)
            clean_narr = " ".join(clean_narr.split()) or "STATEMENT ENTRY"
            lines = [r.tx_date_raw, clean_narr]
            if r.reference:
                lines.append(f"REF {r.reference}")
            if float(r.debit_ngn) > 0.0:
                lines.append(f"OUTFLOW NGN {float(r.debit_ngn):,.2f}")
            if float(r.credit_ngn) > 0.0:
                lines.append(f"INFLOW NGN {float(r.credit_ngn):,.2f}")
            if r.running_balance_ngn is not None:
                lines.append(f"RUNNING BALANCE NGN {float(r.running_balance_ngn):,.2f}")
            txt_blocks.append("\n".join(lines))
        v4_txt.write_text("\n\n\n".join(txt_blocks) + "\n", encoding="utf-8")

        variants = [
            ("STANDARD_CSV", v1_csv),
            ("SWAPPED_ORIENTATION_CSV", v2_swap),
            ("TAB_DELIMITED_SYNONYMS", v3_tsv),
            ("PURE_TEXT_SYNONYMS", v4_txt),
        ]

        for label, vpath in variants:
            vprof, vrecs = ingest_document_to_ctl(vpath, source_bank=source_bank)
            vhash = compute_semantic_ctl_hash(vrecs)
            variant_results.append({
                "variant_label": label,
                "detected_doc_class": vprof.doc_class,
                "extracted_rows": len(vrecs),
                "semantic_ctl_hash": vhash,
                "invariant_match": vhash == baseline_hash,
            })

    matched_count = sum(1 for v in variant_results if v["invariant_match"])
    rate = round((matched_count / len(variant_results)) * 100.0, 2) if variant_results else 0.0
    return {
        "source_file": Path(statement_path).name,
        "baseline_ctl_rows": len(baseline_records),
        "baseline_semantic_hash": baseline_hash,
        "variants_tested": len(variant_results),
        "variants_matched": matched_count,
        "invariance_match_rate_pct": rate,
        "variants": variant_results,
    }