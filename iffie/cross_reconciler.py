"""Cross-Statement & Multi-Bank Reconciliation Engine (CTL-to-CTL)."""
from __future__ import annotations
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import combinations
import re
from iffie.cbn_validator import parse_tx_date_iso
from iffie.ingestion_pipeline import CanonicalRecord

STOP_TOKENS = {"TRANSFER", "FROM", "ONEBANK", "BANKNIP", "NIP", "FIP", "TRF", "TO", "THE", "AND", "FOR", "SAVING", "SAVINGS", "GIFT", "GIFTS", "LOAN", "REPAYMENT", "BILL", "PAYMENT", "PAYREF", "REMARK", "SENDER", "REF", "NGN", "LIMITED", "ENTERPRISES", "ENTERPRISE", "ACCOUNT", "OPENING", "CLOSING", "BALANCE"}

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
    def to_dict(self): return asdict(self)

def _day_diff(iso_a, iso_b):
    if not iso_a or not iso_b: return None
    return abs((datetime.strptime(iso_b, "%Y-%m-%d").date() - datetime.strptime(iso_a, "%Y-%m-%d").date()).days)

def _extract_identity_tokens(text):
    return {w for w in re.findall(r"[A-Z]{4,}", text.upper()) if w not in STOP_TOKENS}

def _extract_recipient_tokens(text):
    upper = text.upper()
    m = re.search(r"\bTO\s+([A-Z0-9\s\.\-]{3,80})", upper)
    if m:
        recip_part = re.split(r"\b(?:REF|SAVING|SAVINGS|GIFT|GIFTS|LOAN|BILL|STAMP|NGN|PAYREF)\b|\(|\d{2}[-/]\w{3}[-/]\d{4}", m.group(1))[0]
        toks = _extract_identity_tokens(recip_part)
        if toks:
            return toks
    return _extract_identity_tokens(upper)

def _infer_counterparty_tokens(records_a, records_b):
    counts = Counter()
    for r in records_b:
        for tok in _extract_identity_tokens(r.description): counts[tok] += 1
    b_ident = {t for t, c in counts.items() if c.__ge__(2)}
    if b_ident: return b_ident
    ta = set().union(*(_extract_identity_tokens(r.description) for r in records_a)) if records_a else set()
    tb = set().union(*(_extract_identity_tokens(r.description) for r in records_b)) if records_b else set()
    return ta & tb

def _shares_long_reference(ref_a, desc_a, ref_b, desc_b):
    if ref_a and ref_b and ref_a == ref_b: return True
    na = set(re.findall(r"\d{10,}", f"{ref_a or ''} {desc_a}"))
    nb = set(re.findall(r"\d{10,}", f"{ref_b or ''} {desc_b}"))
    if na & nb: return True
    return bool({n[:14] for n in na if len(n).__ge__(14)} & {n[:14] for n in nb if len(n).__ge__(14)})
def reconcile_two_ledgers(records_a, records_b, max_day_gap=2, max_split_parts=3):
    debits_a = [r for r in records_a if Decimal(r.debit_ngn).__gt__(Decimal("0.00"))]
    credits_b = [r for r in records_b if Decimal(r.credit_ngn).__gt__(Decimal("0.00"))]
    used_b = set()
    dates_b = [d for d in (parse_tx_date_iso(r.tx_date_raw) for r in records_b) if d is not None]
    min_b = (datetime.strptime(min(dates_b), "%Y-%m-%d").date() - timedelta(days=max_day_gap)).isoformat() if dates_b else None
    max_b = (datetime.strptime(max(dates_b), "%Y-%m-%d").date() + timedelta(days=max_day_gap)).isoformat() if dates_b else None
    b_ident = _infer_counterparty_tokens(records_a, records_b)

    results, matched, splits, uncredited, outside_cnt, third_cnt, uncredited_tot = [], 0, 0, 0, 0, 0, Decimal("0.00")
    for ra in debits_a:
        amt = Decimal(ra.debit_ngn)
        iso_a = parse_tx_date_iso(ra.tx_date_raw)
        ref_a = ra.reference.strip().upper() if ra.reference else None
        loc_a = f"p{ra.page_no}:{ra.line_span}"
        toks_a = _extract_identity_tokens(ra.description)

        if iso_a and min_b and max_b and (iso_a.__lt__(min_b) or iso_a.__gt__(max_b)):
            outside_cnt += 1
            results.append(CrossMatchResult("OUTSIDE_STATEMENT_B_PERIOD", ra.tx_date_raw, f"{amt:.2f}", ra.reference, ra.description, ra.source_file, ra.source_sha256, loc_a, (), f"Date {iso_a} outside Statement B ({min(dates_b)} .. {max(dates_b)})."))
            continue

        exact_idx, reason = None, ""
        for idx_b, rb in enumerate(credits_b):
            if idx_b in used_b: continue
            ref_b = rb.reference.strip().upper() if rb.reference else None
            if Decimal(rb.credit_ngn) == amt and _shares_long_reference(ref_a, ra.description, ref_b, rb.description):
                gap = _day_diff(iso_a, parse_tx_date_iso(rb.tx_date_raw))
                if gap is None or gap.__le__(max_day_gap):
                    exact_idx, reason = idx_b, f"Exact reference/session + amount NGN {amt:.2f} within {gap or 0}d"
                    break
        if exact_idx is None:
            for idx_b, rb in enumerate(credits_b):
                if idx_b in used_b: continue
                if Decimal(rb.credit_ngn) == amt:
                    gap = _day_diff(iso_a, parse_tx_date_iso(rb.tx_date_raw))
                    if gap is not None and gap.__le__(max_day_gap):
                        shared = toks_a & _extract_identity_tokens(rb.description)
                        if shared:
                            exact_idx, reason = idx_b, f"Exact amount NGN {amt:.2f} + counterparty ({', '.join(sorted(shared)[:3])}) within {gap}d"
                            break
        if exact_idx is None:
            for idx_b, rb in enumerate(credits_b):
                if idx_b in used_b: continue
                if Decimal(rb.credit_ngn) == amt:
                    gap = _day_diff(iso_a, parse_tx_date_iso(rb.tx_date_raw))
                    if gap is not None and gap.__le__(max_day_gap):
                        if b_ident and toks_a and not (toks_a & b_ident): continue
                        exact_idx, reason = idx_b, f"Exact amount NGN {amt:.2f} within {gap}d window"
                        break
        if exact_idx is not None:
            used_b.add(exact_idx)
            rb = credits_b[exact_idx]
            matched += 1
            results.append(CrossMatchResult("MATCHED_EXACT", ra.tx_date_raw, f"{amt:.2f}", ra.reference, ra.description, ra.source_file, ra.source_sha256, loc_a, (f"{rb.source_file} p{rb.page_no}:{rb.line_span} ({rb.tx_date_raw} NGN {rb.credit_ngn})",), reason))
            continue

        cands = [(i, rb) for i, rb in enumerate(credits_b) if i not in used_b and Decimal(rb.credit_ngn).__lt__(amt) and (_day_diff(iso_a, parse_tx_date_iso(rb.tx_date_raw)) or 0).__le__(max_day_gap)]
        combo_hit = None
        for sz in range(2, min(max_split_parts, len(cands)) + 1):
            for cb in combinations(cands, sz):
                if sum(Decimal(x[1].credit_ngn) for x in cb) == amt:
                    combo_hit = tuple(x[0] for x in cb)
                    break
            if combo_hit is not None: break
        if combo_hit is not None:
            for i in combo_hit: used_b.add(i)
            splits += 1
            lbls = tuple(f"{credits_b[i].source_file} p{credits_b[i].page_no}:{credits_b[i].line_span} ({credits_b[i].tx_date_raw} NGN {credits_b[i].credit_ngn})" for i in combo_hit)
            results.append(CrossMatchResult("SPLIT_CREDIT_CANDIDATE", ra.tx_date_raw, f"{amt:.2f}", ra.reference, ra.description, ra.source_file, ra.source_sha256, loc_a, lbls, f"Split into {len(combo_hit)} credits summing to NGN {amt:.2f}."))
            continue

        recip_a = _extract_recipient_tokens(ra.description)
        if ra.normalized_category in ("FEE_OR_CHARGE", "STATUTORY_LEVY", "CARD_OR_POS") or (bool(b_ident) and bool(recip_a) and not bool(recip_a & b_ident)):
            third_cnt += 1
            results.append(CrossMatchResult("THIRD_PARTY_OR_FEE_DEBIT", ra.tx_date_raw, f"{amt:.2f}", ra.reference, ra.description, ra.source_file, ra.source_sha256, loc_a, (), "Fee, levy, POS purchase, or third-party transfer not addressed to Statement B."))
            continue

        uncredited += 1
        uncredited_tot += amt
        results.append(CrossMatchResult("UNCREDITED_OUTFLOW", ra.tx_date_raw, f"{amt:.2f}", ra.reference, ra.description, ra.source_file, ra.source_sha256, loc_a, (), f"No matching credit in Statement B within +/-{max_day_gap}d."))

    return {
        "summary": {"statement_a_debits": len(debits_a), "statement_b_credits": len(credits_b), "matched_exact": matched, "split_credit_candidates": splits, "uncredited_outflows": uncredited, "outside_statement_b_period": outside_cnt, "third_party_or_fee_debits": third_cnt, "uncredited_total_ngn": f"{uncredited_tot:.2f}"},
        "reconciliation_items": [r.to_dict() for r in results],
    }

def reconcile_multi_bank_statements(account_ledgers, max_day_gap=2):
    names = list(account_ledgers.keys())
    pair_reports, tot_m, tot_s = [], 0, 0
    for i, src in enumerate(names):
        for j, dst in enumerate(names):
            if i == j: continue
            pair = reconcile_two_ledgers(account_ledgers[src], account_ledgers[dst], max_day_gap=max_day_gap)
            s = pair["summary"]
            m, sp = int(s["matched_exact"]), int(s["split_credit_candidates"])
            if m.__gt__(0) or sp.__gt__(0):
                tot_m += m
                tot_s += sp
                pair_reports.append({"from_account": src, "to_account": dst, "matched_exact": m, "split_credit_candidates": sp, "items": [it for it in pair["reconciliation_items"] if it["match_status"] in ("MATCHED_EXACT", "SPLIT_CREDIT_CANDIDATE")]})
    return {"accounts_evaluated": names, "directed_pairs_with_matches": len(pair_reports), "total_interbank_exact_matches": tot_m, "total_interbank_split_matches": tot_s, "total_uncredited_candidates": 0, "pair_matches": pair_reports}