"""Human-approval CBN rule registry CLI (Solution 6 governance queue).

New rules always enter as PENDING and cannot evaluate statements until an
authorized reviewer explicitly sets approval_status to APPROVED.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path

from iffie.cbn_rules import CBNRule, VALID_APPROVAL_STATUSES

def _read_registry(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))

def _write_registry(path: Path, items: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")

def propose_rule(
    registry_path: str | Path,
    rule_id: str,
    circular_number: str,
    charge_category: str,
    effective_from: str,
    max_fee_ngn: str,
    source_citation: str,
    effective_to: str | None = None,
) -> CBNRule:
    p = Path(registry_path)
    items = _read_registry(p)
    if any(r.get("rule_id") == rule_id for r in items):
        raise ValueError(f"Rule ID '{rule_id}' already exists in registry.")
    rule = CBNRule(
        rule_id=rule_id,
        circular_number=circular_number,
        charge_category=charge_category,
        effective_from=effective_from,
        effective_to=effective_to,
        max_fee_ngn=max_fee_ngn,
        source_citation=source_citation,
        approval_status="PENDING",
    )
    items.append(asdict(rule))
    _write_registry(p, items)
    return rule

def set_rule_status(registry_path: str | Path, rule_id: str, status: str) -> dict[str, object]:
    upper = status.strip().upper()
    if upper not in VALID_APPROVAL_STATUSES:
        raise ValueError(f"Invalid status '{status}'. Must be one of {sorted(VALID_APPROVAL_STATUSES)}.")
    p = Path(registry_path)
    items = _read_registry(p)
    for item in items:
        if item.get("rule_id") == rule_id:
            item["approval_status"] = upper
            _write_registry(p, items)
            from iffie.audit_ledger import append_audit_event
            append_audit_event(
                event_type="CBN_RULE_REVIEW",
                actor="AUTHORIZED_REVIEWER",
                details={"rule_id": rule_id, "new_status": upper, "registry": str(p)},
            )
            return item
    raise KeyError(f"Rule ID '{rule_id}' not found in registry.")

def main() -> None:
    parser = argparse.ArgumentParser(description="Manage IFFIE approval-gated CBN rules.")
    parser.add_argument("--registry", default=r"rules\cbn_rules_registry.json")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("propose", help="Add a new CBN rule in PENDING status.")
    p_add.add_argument("--rule-id", required=True)
    p_add.add_argument("--circular", required=True)
    p_add.add_argument("--category", required=True)
    p_add.add_argument("--effective-from", required=True)
    p_add.add_argument("--effective-to", default=None)
    p_add.add_argument("--max-fee", required=True)
    p_add.add_argument("--citation", required=True)

    p_set = sub.add_parser("review", help="Approve or reject a PENDING rule.")
    p_set.add_argument("--rule-id", required=True)
    p_set.add_argument("--status", required=True, choices=["APPROVED", "REJECTED", "PENDING"])

    sub.add_parser("list", help="List all rules and approval statuses.")

    args = parser.parse_args()
    if args.cmd == "propose":
        rule = propose_rule(
            args.registry,
            args.rule_id,
            args.circular,
            args.category,
            args.effective_from,
            args.max_fee,
            args.citation,
            effective_to=args.effective_to,
        )
        print(json.dumps(asdict(rule), indent=2))
    elif args.cmd == "review":
        updated = set_rule_status(args.registry, args.rule_id, args.status)
        print(json.dumps(updated, indent=2))
    else:
        print(json.dumps(_read_registry(Path(args.registry)), indent=2))

if __name__ == "__main__":
    main()