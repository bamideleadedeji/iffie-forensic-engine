"""Institutional Case Management & Immutable Investigation Snapshots.

Organizes multi-account, multi-bank forensic engagements into formal cases
and seals completed investigations with a deterministic SHA-256 snapshot
binding software version, rule registry hash, evidence hashes, investigator,
and final report digest into evidence/immutable_audit_ledger.jsonl.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from iffie.audit_ledger import append_audit_event

def _sha256_file(path: str | Path) -> str:
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "MISSING"

def seal_investigation_case(
    case_id: str,
    customer_name: str,
    investigator: str,
    accounts_covered: list[str],
    evidence_sha256_list: list[str],
    final_report_path: str | Path,
    investigator_notes: str = "",
    software_version: str = "v1.1.0",
    cbn_registry_path: str | Path = r"rules\cbn_rules_registry.json",
    levy_registry_path: str | Path = r"rules\statutory_levy_registry.json",
    vault_dir: str | Path = "evidence",
) -> dict[str, object]:
    """Creates an immutable, write-once case snapshot and appends it to the hash-chained audit ledger."""
    v_root = Path(vault_dir)
    v_root.mkdir(parents=True, exist_ok=True)
    snap_path = v_root / f"case_{case_id}_snapshot.json"
    if snap_path.exists():
        raise FileExistsError(f"Case snapshot '{snap_path}' already exists and is immutable.")

    snapshot: dict[str, object] = {
        "case_id": case_id,
        "customer_name": customer_name,
        "investigator": investigator,
        "sealed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "software_version": software_version,
        "accounts_covered": list(accounts_covered),
        "evidence_sha256_hashes": sorted(set(evidence_sha256_list)),
        "cbn_registry_sha256": _sha256_file(cbn_registry_path),
        "levy_registry_sha256": _sha256_file(levy_registry_path),
        "final_report_sha256": _sha256_file(final_report_path),
        "investigator_notes": investigator_notes,
    }
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode("utf-8")
    snapshot["snapshot_seal_sha256"] = hashlib.sha256(canonical).hexdigest()

    snap_path.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    append_audit_event(
        event_type="CASE_INVESTIGATION_SEALED",
        actor=investigator,
        details={
            "case_id": case_id,
            "snapshot_seal_sha256": snapshot["snapshot_seal_sha256"],
            "final_report_sha256": snapshot["final_report_sha256"],
        },
        ledger_path=v_root / "immutable_audit_ledger.jsonl",
    )
    return snapshot