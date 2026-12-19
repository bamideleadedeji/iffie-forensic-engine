"""Append-only SHA-256 hash-chained audit ledger (Solution 10: Immutable Audit Trail).

Every statement audit and every CBN/statutory rule governance action is appended
as a canonical JSON line linked to the previous entry's SHA-256 digest, providing
tamper-evident chain of custody for CBN disputes and litigation.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

GENESIS_HASH = "0" * 64

def _canonical_hash(payload: dict[str, object]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()

def append_audit_event(
    event_type: str,
    actor: str,
    details: dict[str, object],
    ledger_path: str | Path = r"evidence\immutable_audit_ledger.jsonl",
) -> dict[str, object]:
    """Appends a hash-chained event to the immutable JSONL audit ledger."""
    p = Path(ledger_path)
    p.parent.mkdir(parents=True, exist_ok=True)

    prev_hash = GENESIS_HASH
    seq = 1
    if p.exists():
        lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if lines:
            last = json.loads(lines[-1])
            prev_hash = str(last["entry_hash"])
            seq = int(last["seq"]) + 1

    record_body: dict[str, object] = {
        "seq": seq,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "event_type": event_type,
        "actor": actor,
        "prev_hash": prev_hash,
        "details": details,
    }
    entry_hash = _canonical_hash(record_body)
    full_entry = {**record_body, "entry_hash": entry_hash}

    with open(p, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(full_entry, sort_keys=True) + "\n")
    return full_entry

def verify_audit_ledger(
    ledger_path: str | Path = r"evidence\immutable_audit_ledger.jsonl",
) -> tuple[bool, int, str]:
    """Verifies intact SHA-256 chain from genesis to latest entry."""
    p = Path(ledger_path)
    if not p.exists():
        return True, 0, "Ledger does not exist yet (0 entries)."
    lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    expected_prev = GENESIS_HASH
    for idx, raw in enumerate(lines, start=1):
        entry = json.loads(raw)
        if entry.get("seq") != idx:
            return False, idx, f"Sequence break at line {idx}: found seq={entry.get('seq')}."
        if entry.get("prev_hash") != expected_prev:
            return False, idx, f"Previous-hash mismatch at seq {idx}."
        recorded_hash = str(entry.get("entry_hash", ""))
        body = {k: v for k, v in entry.items() if k != "entry_hash"}
        recomputed = _canonical_hash(body)
        if recorded_hash != recomputed:
            return False, idx, f"Tamper detected at seq {idx}: hash mismatch."
        expected_prev = recorded_hash
    return True, len(lines), f"VERIFIED_INTACT ({len(lines)} chained entries)."