"""Cross-Statement & Multi-Bank Reconciliation Engine (CTL-to-CTL).

Matches outgoing debits on Statement A against incoming credits on Statement B
by exact reference, exact amount within a configurable day window, or split
credits summing to the outgoing debit. Preserves full SHA-256 and raw-line provenance.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from itertools import combinations

from iffie.cbn_validator import parse_tx_date_iso
from iffie.ingestion_pipeline import CanonicalRecord

@dataclass(frozen=True)
class CrossMatchResult:
    match_status: str
    tx_date_a: str
    amount_ngn: str
    reference_a: str | None
    description_a: str
    source_a: str
    sha256_a: str
    location_a: str
    matched_entries_b: tuple[str, ...]
    detail: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

def _day_diff(iso_a: str | None, iso_b: str | None) -> int | None:
    if not iso_a or not iso_b:
        return None
    da = datetime.strptime(iso_a, "%Y-%m-%d").date()
    db = datetime.strptime(iso_b, "%Y-%m-%d").date()
    return abs((db - da).days)

def reconcile_two_ledgers(
    records_a: list[CanonicalRecord],
    records_b: list[CanonicalRecord],
    max_day_gap: int = 2,
    max_split_parts: int = 3,
) -> dict[str, object]:
    """Reconciles Statement A debits against Statement B credits."""
    debits_a = [r for r in records_a if Decimal(r.debit_ngn) > Decimal("0.00")]
    credits_b = [r for r in records_b if Decimal(r.credit_ngn) > Decimal("0.00")]
    used_b: set[int] = set()

    results: list[CrossMatchResult] = []
    matched_count = 0
    split_count = 0
    uncredited_count = 0
    uncredited_total = Decimal("0.00")

    for rec_a in debits_a:
        amt_a = Decimal(rec_a.debit_ngn)
        iso_a = parse_tx_date_iso(rec_a.tx_date_raw)
        ref_a = rec_a.reference.strip().upper() if rec_a.reference else None
        loc_a = f"p{rec_a.page_no}:{rec_a.line_span}"

        exact_idx: int | None = None
        match_reason = ""

        # Pass 1: Exact reference + exact amount within date window
        if ref_a:
            for idx_b, rec_b in enumerate(credits_b):
                if idx_b in used_b:
                    continue
                ref_b = rec_b.reference.strip().upper() if rec_b.reference else None
                if ref_b == ref_a and Decimal(rec_b.credit_ngn) == amt_a:
                    gap = _day_diff(iso_a, parse_tx_date_iso(rec_b.tx_date_raw))
                    if gap is None or gap <= max_day_gap:
                        exact_idx = idx_b
                        match_reason = f"Exact reference ({ref_a}) + exact amount within {gap if gap is not None else 'unparsed'}d"
                        break

        # Pass 2: Exact amount within date window (when reference differs across banks)
        if exact_idx is None:
            for idx_b, rec_b in enumerate(credits_b):
                if idx_b in used_b:
                    continue
                if Decimal(rec_b.credit_ngn) == amt_a:
                    gap = _day_diff(iso_a, parse_tx_date_iso(rec_b.tx_date_raw))
                    if gap is not None and gap <= max_day_gap:
                        exact_idx = idx_b
                        match_reason = f"Exact amount NGN {amt_a:.2f} within {gap}d window"
                        break

        if exact_idx is not None:
            used_b.add(exact_idx)
            rb = credits_b[exact_idx]
            matched_count += 1
            results.append(
                CrossMatchResult(
                    match_status="MATCHED_EXACT",
                    tx_date_a=rec_a.tx_date_raw,
                    amount_ngn=f"{amt_a:.2f}",
                    reference_a=rec_a.reference,
                    description_a=rec_a.description,
                    source_a=rec_a.source_file,
                    sha256_a=rec_a.source_sha256,
                    location_a=loc_a,
                    matched_entries_b=(f"{rb.source_file} p{rb.page_no}:{rb.line_span} ({rb.tx_date_raw} NGN {rb.credit_ngn})",),
                    detail=match_reason,
                )
            )
            continue

        # Pass 3: Split incoming credits summing to amt_a within date window
        candidates = [
            (i, rb)
            for i, rb in enumerate(credits_b)
            if i not in used_b
            and Decimal(rb.credit_ngn) < amt_a
            and (_day_diff(iso_a, parse_tx_date_iso(rb.tx_date_raw)) or 0) <= max_day_gap
        ]
        split_combo: tuple[int, ...] | None = None
        for size in range(2, min(max_split_parts, len(candidates)) + 1):
            for combo in combinations(candidates, size):
                if sum(Decimal(item[1].credit_ngn) for item in combo) == amt_a:
                    split_combo = tuple(item[0] for item in combo)
                    break
            if split_combo is not None:
                break

        if split_combo is not None:
            for i in split_combo:
                used_b.add(i)
            split_count += 1
            matched_labels = tuple(
                f"{credits_b[i].source_file} p{credits_b[i].page_no}:{credits_b[i].line_span} ({credits_b[i].tx_date_raw} NGN {credits_b[i].credit_ngn})"
                for i in split_combo
            )
            results.append(
                CrossMatchResult(
                    match_status="SPLIT_CREDIT_CANDIDATE",
                    tx_date_a=rec_a.tx_date_raw,
                    amount_ngn=f"{amt_a:.2f}",
                    reference_a=rec_a.reference,
                    description_a=rec_a.description,
                    source_a=rec_a.source_file,
                    sha256_a=rec_a.source_sha256,
                    location_a=loc_a,
                    matched_entries_b=matched_labels,
                    detail=f"Split into {len(split_combo)} credits summing to NGN {amt_a:.2f} within {max_day_gap}d.",
                )
            )
            continue

        uncredited_count += 1
        uncredited_total += amt_a
        results.append(
            CrossMatchResult(
                match_status="UNCREDITED_OUTFLOW",
                tx_date_a=rec_a.tx_date_raw,
                amount_ngn=f"{amt_a:.2f}",
                reference_a=rec_a.reference,
                description_a=rec_a.description,
                source_a=rec_a.source_file,
                sha256_a=rec_a.source_sha256,
                location_a=loc_a,
                matched_entries_b=(),
                detail=f"No matching or split credit found in Statement B within +/-{max_day_gap} day(s).",
            )
        )

    return {
        "summary": {
            "statement_a_debits": len(debits_a),
            "statement_b_credits": len(credits_b),
            "matched_exact": matched_count,
            "split_credit_candidates": split_count,
            "uncredited_outflows": uncredited_count,
            "uncredited_total_ngn": f"{uncredited_total:.2f}",
        },
        "reconciliation_items": [r.to_dict() for r in results],
    }
def reconcile_multi_bank_statements(
    account_ledgers: dict[str, list[CanonicalRecord]],
    max_day_gap: int = 2,
) -> dict[str, object]:
    """Reconciles transfers simultaneously across 3+ institutions/accounts."""
    names = list(account_ledgers.keys())
    pair_reports: list[dict[str, object]] = []
    total_matched = 0
    total_splits = 0
    total_uncredited = 0

    for i, src_name in enumerate(names):
        for j, dst_name in enumerate(names):
            if i == j:
                continue
            pair = reconcile_two_ledgers(
                account_ledgers[src_name],
                account_ledgers[dst_name],
                max_day_gap=max_day_gap,
            )
            s = pair["summary"]
            matched = int(s["matched_exact"])
            splits = int(s["split_credit_candidates"])
            if matched > 0 or splits > 0:
                total_matched += matched
                total_splits += splits
                pair_reports.append({
                    "from_account": src_name,
                    "to_account": dst_name,
                    "matched_exact": matched,
                    "split_credit_candidates": splits,
                    "items": [
                        it for it in pair["reconciliation_items"]
                        if it["match_status"] != "UNCREDITED_OUTFLOW"
                    ],
                })

    return {
        "accounts_evaluated": names,
        "directed_pairs_with_matches": len(pair_reports),
        "total_interbank_exact_matches": total_matched,
        "total_interbank_split_matches": total_splits,
        "total_uncredited_candidates": total_uncredited,
        "pair_matches": pair_reports,
    }
