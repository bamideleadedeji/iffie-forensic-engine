"""Version 2.0 Institutional Case Workspace, Chronological Replay & Sealed Snapshots.

Organizes multi-account, multi-bank forensic engagements into formal cases:
  Case -> Client -> Accounts -> Evidence Hashes -> Chronological Timeline -> Sealed Snapshot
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

def open_or_update_case_workspace(
    case_id: str,
    customer_name: str,
    investigator: str,
    account_label: str = "",
    evidence_sha256: str = "",
    milestone_event: str = "",
    investigator_note: str = "",
    vault_dir: str | Path = "evidence",
) -> dict[str, object]:
    """Creates or updates an active investigation workspace with chronological event replay."""
    v_root = Path(vault_dir)
    v_root.mkdir(parents=True, exist_ok=True)
    snap_path = v_root / f"case_{case_id}_snapshot.json"
    if snap_path.exists():
        raise FileExistsError(f"Case '{case_id}' is already sealed and immutable.")

    ws_path = v_root / f"case_{case_id}_workspace.json"
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    if ws_path.exists():
        ws: dict[str, object] = json.loads(ws_path.read_text(encoding="utf-8"))
    else:
        ws = {
            "case_id": case_id,
            "customer_name": customer_name,
            "lead_investigator": investigator,
            "created_utc": now_utc,
            "status": "OPEN",
            "accounts": [],
            "evidence_sha256_hashes": [],
            "chronological_timeline": [
                {"timestamp_utc": now_utc, "actor": investigator, "event": "CASE_WORKSPACE_OPENED"}
            ],
            "investigator_notes": [],
        }

    accounts: list[str] = list(ws.get("accounts", []))  # type: ignore[arg-type]
    if account_label.strip() and account_label.strip() not in accounts:
        accounts.append(account_label.strip())
    ws["accounts"] = accounts

    hashes: list[str] = list(ws.get("evidence_sha256_hashes", []))  # type: ignore[arg-type]
    if evidence_sha256.strip() and evidence_sha256.strip() not in hashes:
        hashes.append(evidence_sha256.strip())
    ws["evidence_sha256_hashes"] = hashes

    timeline: list[dict[str, str]] = list(ws.get("chronological_timeline", []))  # type: ignore[arg-type]
    if milestone_event.strip():
        timeline.append({"timestamp_utc": now_utc, "actor": investigator, "event": milestone_event.strip()})
    ws["chronological_timeline"] = timeline

    notes: list[dict[str, str]] = list(ws.get("investigator_notes", []))  # type: ignore[arg-type]
    if investigator_note.strip():
        notes.append({"timestamp_utc": now_utc, "actor": investigator, "note": investigator_note.strip()})
    ws["investigator_notes"] = notes
    ws["updated_utc"] = now_utc

    ws_path.write_text(json.dumps(ws, indent=2) + "\n", encoding="utf-8")
    return ws

def seal_investigation_case(
    case_id: str,
    customer_name: str,
    investigator: str,
    accounts_covered: list[str],
    evidence_sha256_list: list[str],
    final_report_path: str | Path,
    investigator_notes: str = "",
    software_version: str = "v2.0.0",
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

    ws_path = v_root / f"case_{case_id}_workspace.json"
    replay_timeline: list[dict[str, str]] = []
    if ws_path.exists():
        ws_data = json.loads(ws_path.read_text(encoding="utf-8"))
        replay_timeline = list(ws_data.get("chronological_timeline", []))
        accounts_covered = sorted(set(accounts_covered) | set(ws_data.get("accounts", [])))
        evidence_sha256_list = sorted(set(evidence_sha256_list) | set(ws_data.get("evidence_sha256_hashes", [])))

    sealed_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    replay_timeline.append({"timestamp_utc": sealed_utc, "actor": investigator, "event": "CASE_INVESTIGATION_SEALED"})

    snapshot: dict[str, object] = {
        "case_id": case_id,
        "customer_name": customer_name,
        "investigator": investigator,
        "sealed_utc": sealed_utc,
        "software_version": software_version,
        "accounts_covered": sorted(set(accounts_covered)),
        "evidence_sha256_hashes": sorted(set(evidence_sha256_list)),
        "cbn_registry_sha256": _sha256_file(cbn_registry_path),
        "levy_registry_sha256": _sha256_file(levy_registry_path),
        "final_report_sha256": _sha256_file(final_report_path),
        "chronological_timeline": replay_timeline,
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