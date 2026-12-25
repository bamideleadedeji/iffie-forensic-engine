"""Version 1.1 Improvements 4, 8 & 10: Temporal Regulatory Knowledge Graph & Explainable Decision Chains.

Connects approved CBN circulars, Guide to Charges sections, fee categories,
superseding rule links, statutory exemptions, and CBN/court decisions into a
navigable knowledge graph (rules/regulatory_knowledge_graph.json) and generates
a step-by-step Explainable Decision Tree for every forensic finding.
"""
from __future__ import annotations

import json
from pathlib import Path

from iffie.cbn_validator import parse_tx_date_iso

def build_regulatory_knowledge_graph(
    cbn_registry_path: str | Path = Path("rules") / "cbn_rules_registry.json",
    levy_registry_path: str | Path = Path("rules") / "statutory_levy_registry.json",
    graph_out_path: str | Path = r"rules\regulatory_knowledge_graph.json",
) -> dict[str, object]:
    """Builds a navigable regulatory graph linking circulars, fee categories, supersessions, and precedents."""
    cbn_p = Path(cbn_registry_path)
    levy_p = Path(levy_registry_path)
    cbn_rules: list[dict[str, object]] = json.loads(cbn_p.read_text(encoding="utf-8")) if cbn_p.exists() else []
    levy_rules: list[dict[str, object]] = json.loads(levy_p.read_text(encoding="utf-8")) if levy_p.exists() else []

    nodes: list[dict[str, object]] = []
    edges: list[dict[str, object]] = []
    seen_nodes: set[str] = set()

    def _add_node(node_id: str, node_type: str, label: str, meta: dict[str, object]) -> None:
        if node_id not in seen_nodes:
            seen_nodes.add(node_id)
            nodes.append({"node_id": node_id, "node_type": node_type, "label": label, "metadata": meta})

    # Group approved CBN rules by charge category to trace temporal supersession chains
    by_category: dict[str, list[dict[str, object]]] = {}
    for r in cbn_rules:
        rid = str(r.get("rule_id", ""))
        circ = str(r.get("circular_number", ""))
        cat = str(r.get("charge_category", "")).upper()
        status = str(r.get("approval_status", "PENDING"))

        circ_node = f"CIRCULAR:{circ}"
        cat_node = f"CATEGORY:{cat}"
        rule_node = f"RULE:{rid}"

        _add_node(circ_node, "CBN_CIRCULAR", circ, {"citation": r.get("source_citation", "")})
        _add_node(cat_node, "FEE_CATEGORY", cat, {})
        _add_node(
            rule_node,
            "TARIFF_RULE",
            f"{rid} (Max NGN {r.get('max_fee_ngn')})",
            {
                "approval_status": status,
                "effective_from": r.get("effective_from"),
                "effective_to": r.get("effective_to"),
                "max_fee_ngn": r.get("max_fee_ngn"),
                "min_underlying_ngn": r.get("min_underlying_ngn", "0.00"),
                "max_underlying_ngn": r.get("max_underlying_ngn"),
            },
        )
        edges.append({"from": circ_node, "relation": "ESTABLISHES_RULE", "to": rule_node})
        edges.append({"from": rule_node, "relation": "GOVERNS_CATEGORY", "to": cat_node})

        if status == "APPROVED":
            by_category.setdefault(cat, []).append(r)

    for cat, cat_rules in by_category.items():
        ordered = sorted(cat_rules, key=lambda x: str(x.get("effective_from", "")))
        for i in range(len(ordered) - 1):
            older_id = f"RULE:{ordered[i]['rule_id']}"
            newer_id = f"RULE:{ordered[i + 1]['rule_id']}"
            edges.append({
                "from": newer_id,
                "relation": "SUPERSEDES",
                "to": older_id,
                "effective_from": ordered[i + 1].get("effective_from"),
            })

    for lr in levy_rules:
        lrid = str(lr.get("rule_id", ""))
        kw = str(lr.get("keyword_pattern", "")).upper()
        l_node = f"STATUTE_RULE:{lrid}"
        k_node = f"LEVY_CATEGORY:{kw}"
        _add_node(
            l_node,
            "STATUTORY_LEVY_RULE",
            f"{lrid} ({lr.get('levy_type')})",
            {
                "approval_status": lr.get("approval_status", "PENDING"),
                "effective_from": lr.get("effective_from"),
                "effective_to": lr.get("effective_to"),
                "rate_or_flat_ngn": lr.get("rate_or_flat_ngn"),
                "min_underlying_ngn": lr.get("min_underlying_ngn", "0.00"),
                "citation": lr.get("statute_citation", ""),
            },
        )
        _add_node(k_node, "LEVY_CATEGORY", kw, {})
        edges.append({"from": l_node, "relation": "GOVERNS_LEVY", "to": k_node})

    graph = {
        "graph_summary": {
            "total_nodes": len(nodes),
            "total_edges": len(edges),
            "approved_cbn_rules": sum(1 for r in cbn_rules if r.get("approval_status") == "APPROVED"),
            "approved_statutory_rules": sum(1 for r in levy_rules if r.get("approval_status") == "APPROVED"),
        },
        "nodes": nodes,
        "edges": edges,
    }
    out_p = Path(graph_out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(graph, indent=2) + "\n", encoding="utf-8")
    return graph

def explain_finding_decision_chain(
    finding: dict[str, object],
    graph: dict[str, object],
) -> dict[str, object]:
    """Builds a step-by-step Explainable Decision Tree for a forensic finding."""
    tx_date = str(finding.get("tx_date_raw", ""))
    tx_iso = parse_tx_date_iso(tx_date) or tx_date
    ftype = str(finding.get("finding_type", ""))
    status = str(finding.get("verification_status", ""))
    citation = str(finding.get("rule_citation", ""))

    supersession_notes = [
        f"{e['from']} supersedes {e['to']} (effective {e.get('effective_from')})"
        for e in graph.get("edges", [])  # type: ignore[union-attr]
        if e.get("relation") == "SUPERSEDES" and (e["from"] in citation or e["to"] in citation)
    ]

    if status.startswith("VERIFIED"):
        action = "Include in client recovery claim and CBN dispute schedule with attached verbatim source evidence."
    elif status == "REQUIRES_HUMAN_REVIEW":
        action = "Verify whether a subsequent reversal credit exists before including in recovery claim."
    else:
        action = "Hold as UNVERIFIED until an authorized reviewer approves a governing CBN/statutory rule for this date."

    return {
        "step_1_transaction": f"{tx_date} (ISO {tx_iso}) | NGN {finding.get('amount_ngn')} | Page {finding.get('page_no')} Lines {finding.get('line_span')}",
        "step_2_verbatim_evidence": str(finding.get("raw_text", "")).replace("\n", " / "),
        "step_3_temporal_policy_lookup": citation,
        "step_4_supersession_history": supersession_notes or ["No superseding amendment recorded for this rule node."],
        "step_5_analytical_basis": str(finding.get("evidence_detail", "")),
        "step_6_verdict": f"{ftype} -> {status}",
        "step_7_recommended_action": action,
    }
from datetime import date as _dt_date

def classify_temporal_lifecycle(
    effective_from: str,
    effective_to: str | None,
    as_of_iso: str | None = None,
) -> str:
    """Classifies any CBN or statutory rule as ACTIVE, HISTORICAL, or SCHEDULED purely from dates."""
    ref_iso = as_of_iso or _dt_date.today().isoformat()
    if ref_iso < effective_from:
        return "SCHEDULED"
    if effective_to and ref_iso > effective_to:
        return "HISTORICAL"
    return "ACTIVE"

def resolve_active_regulatory_context(
    tx_date_iso: str,
    cbn_registry_path: str | Path = Path("rules") / "cbn_rules_registry.json",
    levy_registry_path: str | Path = Path("rules") / "statutory_levy_registry.json",
) -> dict[str, object]:
    """Resolves the complete legal & tax environment in force on tx_date_iso (never by rule_id)."""
    from iffie.cbn_rules import load_approved_rules
    from iffie.statutory_levy_checker import load_approved_levy_rules, resolve_effective_vat_rate

    cbn_active = load_approved_rules(cbn_registry_path, tx_date_iso)
    levy_active = load_approved_levy_rules(levy_registry_path, tx_date_iso)
    vat_rate, vat_citation = resolve_effective_vat_rate(tx_date_iso, levy_registry_path)
    return {
        "tx_date_iso": tx_date_iso,
        "active_cbn_rule_count": len(cbn_active),
        "active_levy_rule_count": len(levy_active),
        "vat_rate": str(vat_rate),
        "vat_citation": vat_citation,
        "active_cbn_categories": sorted({r.charge_category for r in cbn_active}),
        "active_levy_types": sorted({r.levy_type for r in levy_active}),
    }