"""Version 1.1 Improvements 1 & 2: Bank Layout Fingerprinting & Extraction Failure Queue.

1. Structural Layout Fingerprinting: Generates a deterministic SHA-256 layout
   signature from column structure, extraction strategy, and applied rule markers
   (never hardcoding bank names) and assigns sequential Layout Versions (v1, v2, v3...)
   in rules/layout_fingerprints.json whenever an institution alters its statement format.
2. Self-Learning Extraction Failure Queue: Captures unparsed or unanchored statement
   lines into rules/extraction_failure_queue.json as PENDING for engineer review.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from iffie.document_classifier import DocumentProfile
from iffie.ingestion_pipeline import CanonicalRecord

def compute_layout_signature(
    profile: DocumentProfile,
    records: list[CanonicalRecord],
) -> str:
    """Computes a structural fingerprint independent of transaction values or dates."""
    norm_cols = [c.strip().lower() for c in profile.detected_columns if c.strip()]
    rule_set = sorted({rule for r in records for rule in r.extraction_rules_applied})
    has_bal = any(r.running_balance_ngn is not None for r in records)
    has_val_dt = any(r.value_date_raw is not None for r in records)

    sig_payload = {
        "doc_class": profile.doc_class,
        "extraction_route": profile.extraction_route,
        "normalized_columns": norm_cols,
        "rule_markers": rule_set,
        "has_running_balance": has_bal,
        "has_value_date": has_val_dt,
    }
    raw = json.dumps(sig_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16].upper()

def register_layout_fingerprint(
    profile: DocumentProfile,
    records: list[CanonicalRecord],
    source_bank: str = "UNSPECIFIED",
    registry_path: str | Path = r"rules\layout_fingerprints.json",
) -> dict[str, object]:
    """Assigns or retrieves a sequential Layout Version (v1, v2, ...) for the institution."""
    bank_key = (source_bank.strip() or "UNSPECIFIED").upper()
    sig = compute_layout_signature(profile, records)
    p = Path(registry_path)
    items: list[dict[str, object]] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []

    for item in items:
        if item.get("institution") == bank_key and item.get("layout_signature") == sig:
            item["last_seen_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            item["documents_seen"] = int(item.get("documents_seen", 1)) + 1
            p.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")
            return item

    bank_versions = [int(i.get("layout_version", 0)) for i in items if i.get("institution") == bank_key]
    next_ver = (max(bank_versions) + 1) if bank_versions else 1
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    entry: dict[str, object] = {
        "institution": bank_key,
        "layout_version": next_ver,
        "layout_label": f"{bank_key} Layout Version {next_ver}",
        "layout_signature": sig,
        "doc_class": profile.doc_class,
        "extraction_route": profile.extraction_route,
        "detected_columns": list(profile.detected_columns),
        "first_seen_utc": now_utc,
        "last_seen_utc": now_utc,
        "documents_seen": 1,
    }
    items.append(entry)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")
    return entry

def record_extraction_anomalies(
    profile: DocumentProfile,
    records: list[CanonicalRecord],
    queue_path: str | Path = r"rules\extraction_failure_queue.json",
) -> int:
    """Queues zero-record extractions or unanchored/mismatched rows as PENDING for engineer review."""
    p = Path(queue_path)
    queue: list[dict[str, object]] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    existing_ids = {str(q.get("failure_id")) for q in queue}
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    added = 0

    if not records:
        fid = hashlib.sha256(f"ZERO_RECORDS|{profile.source_sha256}".encode("utf-8")).hexdigest()[:12].upper()
        if fid not in existing_ids:
            queue.append({
                "failure_id": f"FAIL-{fid}",
                "recorded_utc": now_utc,
                "source_file": profile.source_file,
                "source_sha256": profile.source_sha256,
                "doc_class": profile.doc_class,
                "issue_type": "ZERO_TRANSACTIONS_EXTRACTED",
                "line_span": "N/A",
                "raw_snippet": profile.notes,
                "review_status": "PENDING",
                "engineer_note": "",
            })
            added += 1
    else:
        for r in records:
            if r.balance_check.startswith("MISMATCH"):
                fid = hashlib.sha256(
                    f"{profile.source_sha256}|{r.page_no}|{r.line_span}|{r.balance_check}".encode("utf-8")
                ).hexdigest()[:12].upper()
                if fid not in existing_ids:
                    queue.append({
                        "failure_id": f"FAIL-{fid}",
                        "recorded_utc": now_utc,
                        "source_file": profile.source_file,
                        "source_sha256": profile.source_sha256,
                        "doc_class": profile.doc_class,
                        "issue_type": r.balance_check,
                        "line_span": f"p{r.page_no}:{r.line_span}",
                        "raw_snippet": r.raw_text[:240],
                        "review_status": "PENDING",
                        "engineer_note": "",
                    })
                    existing_ids.add(fid)
                    added += 1

    if added > 0:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(queue, indent=2) + "\n", encoding="utf-8")
    return added