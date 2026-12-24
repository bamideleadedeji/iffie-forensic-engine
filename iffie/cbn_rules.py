"""Approval-gated, date-effective CBN regulatory rule store (zero hardcoded tariffs)."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

VALID_APPROVAL_STATUSES = {"PENDING", "APPROVED", "REJECTED"}

@dataclass(frozen=True)
class CBNRule:
    rule_id: str
    circular_number: str
    charge_category: str
    effective_from: str
    effective_to: str | None
    max_fee_ngn: str
    source_citation: str
    approval_status: str = "PENDING"
    min_underlying_ngn: str = "0.00"
    max_underlying_ngn: str | None = None
    charging_unit: str = "PER_TRANSACTION"
    evidence_required: str | None = None

def load_approved_rules(registry_path: str | Path, tx_date_iso: str) -> list[CBNRule]:
    p = Path(registry_path)
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    active: list[CBNRule] = []
    for item in raw:
        rule = CBNRule(**item)
        if rule.approval_status not in VALID_APPROVAL_STATUSES:
            continue
        if rule.approval_status != "APPROVED":
            continue
        if tx_date_iso < rule.effective_from:
            continue
        if rule.effective_to and tx_date_iso > rule.effective_to:
            continue
        active.append(rule)
    return active