"""Stage 1 of downstream forensics: Ledger Continuity Analysis & reversal inference."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime
from itertools import permutations
from decimal import Decimal
import re

from iffie.ingestion_pipeline import CanonicalRecord

MISMATCH_RE = re.compile(r"MISMATCH\(expected=([0-9.-]+),actual=([0-9.-]+)\)")

@dataclass(frozen=True)
class ForensicFinding:
    finding_type: str
    verification_status: str
    tx_date_raw: str
    amount_ngn: str
    rule_citation: str
    evidence_detail: str
    source_file: str
    source_sha256: str
    page_no: int
    line_span: str
    raw_text: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

def parse_tx_date_iso(raw: str) -> str | None:
    s = raw.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None

def _norm_tokens(text: str) -> set[str]:
    clean = re.sub(r"\b(?:REV|REVERSAL|RVSL|BILL|PAYMENT|TO|ON|POS|FROM|REF|LANG)\b", " ", text.upper())
    return {t for t in re.findall(r"[A-Z]{3,}", clean) if t not in {"NGN", "ACCOUNT", "BALANCE", "STATEMENT"}}

def infer_reversal_pairs(records: list[CanonicalRecord], max_days: int = 3) -> list[dict[str, object]]:
    debits: list[tuple[int, CanonicalRecord, Decimal, date | None]] = []
    credits: list[tuple[int, CanonicalRecord, Decimal, date | None]] = []
    for idx, r in enumerate(records):
        dr, cr = Decimal(r.debit_ngn), Decimal(r.credit_ngn)
        iso = parse_tx_date_iso(r.tx_date_raw)
        dt_obj = date.fromisoformat(iso) if iso else None
        if dr > Decimal("0.00"):
            debits.append((idx, r, dr, dt_obj))
        if cr > Decimal("0.00"):
            credits.append((idx, r, cr, dt_obj))

    used_credits: set[int] = set()
    out: list[dict[str, object]] = []
    for d_idx, d_rec, d_amt, d_dt in debits:
        best_c = None
        best_score = 0.0
        best_reasons: list[str] = []
        for c_idx, c_rec, c_amt, c_dt in credits:
            if c_idx in used_credits or c_idx <= d_idx or abs(d_amt - c_amt) > Decimal("0.01"):
                continue
            score = 0.45
            reasons = ["Equal opposite-direction amount"]
            if d_dt and c_dt and abs((c_dt - d_dt).days) <= max_days:
                score += 0.20
                reasons.append("Temporal proximity")
            elif d_rec.tx_date_raw == c_rec.tx_date_raw:
                score += 0.20
                reasons.append("Same posting date")
            d_ref, c_ref = (d_rec.reference or "").strip(), (c_rec.reference or "").strip()
            if d_ref and c_ref and d_ref[:14] == c_ref[:14]:
                score += 0.20
                reasons.append("Shared reference root")
            if _norm_tokens(d_rec.description) & _norm_tokens(c_rec.description):
                score += 0.15
                reasons.append("Shared merchant tokens")
            if score > best_score:
                best_score, best_c, best_reasons = score, (c_idx, c_rec), reasons
        if best_c is not None and best_score >= 0.70:
            c_idx, c_rec = best_c
            used_credits.add(c_idx)
            conf_pct = round(min(99.9, best_score * 100.0), 1)
            out.append({
                "hypothesis": "CONFIRMED_OR_PROBABLE_REVERSAL" if conf_pct >= 90.0 else "POSSIBLE_REVERSAL",
                "confidence_pct": conf_pct,
                "amount_ngn": f"{d_amt:.2f}",
                "debit_fact": {"tx_date_raw": d_rec.tx_date_raw, "evidence_link_id": d_rec.evidence_link_id, "page_no": d_rec.page_no, "line_span": d_rec.line_span},
                "credit_fact": {"tx_date_raw": c_rec.tx_date_raw, "evidence_link_id": c_rec.evidence_link_id, "page_no": c_rec.page_no, "line_span": c_rec.line_span},
                "reasons": best_reasons,
            })
    return out
def check_balance_breaks(records: list[CanonicalRecord]) -> list[ForensicFinding]:
    """Classifies Ledger Continuity Exceptions into REVERSAL_TIMING, OUT_OF_ORDER_POSTING, or UNRESOLVED."""
    raw_breaks: list[tuple[int, CanonicalRecord, Decimal]] = []
    for idx, rec in enumerate(records):
        m = MISMATCH_RE.match(rec.balance_check)
        if m:
            raw_breaks.append((idx, rec, Decimal(m.group(2)) - Decimal(m.group(1))))
    if not raw_breaks:
        return []

    reversal_pairs = infer_reversal_pairs(records)
    reversed_links = {
        str(p["debit_fact"]["evidence_link_id"])  # type: ignore[index]
        for p in reversal_pairs if float(p["confidence_pct"]) >= 90.0
    }

    resolved_indices: set[int] = set()
    cls_by_idx: dict[int, str] = {}
    for i, (idx_a, rec_a, delta_a) in enumerate(raw_breaks):
        if idx_a in resolved_indices:
            continue
        if rec_a.evidence_link_id in reversed_links:
            resolved_indices.add(idx_a)
            cls_by_idx[idx_a] = "REVERSAL_TIMING"
            for j in range(i + 1, len(raw_breaks)):
                idx_b, _, delta_b = raw_breaks[j]
                if idx_b not in resolved_indices and abs(delta_a + delta_b) <= Decimal("0.01"):
                    resolved_indices.add(idx_b)
                    cls_by_idx[idx_b] = "REVERSAL_TIMING"
                    break
            continue
        # Generic local permutation check across 2..5 consecutive same-day entries from last anchored balance
        if idx_a > 0:
            anchor_idx = idx_a - 1
            while anchor_idx > 0 and records[anchor_idx].balance_check not in ("PASS", "OPENING_OR_UNANCHORED"):
                anchor_idx -= 1
            anchor_bal_str = records[anchor_idx].running_balance_ngn
            if anchor_bal_str is not None:
                prev_b = Decimal(anchor_bal_str)
                max_end = min(len(records) - 1, idx_a + 4)
                for end_idx in range(idx_a + 1, max_end + 1):
                    if records[end_idx].tx_date_raw != rec_a.tx_date_raw:
                        break
                    span = records[idx_a : end_idx + 1]
                    if any(r.running_balance_ngn is None for r in span):
                        continue
                    valid_perm = False
                    for perm in permutations(span):
                        sim_bal = prev_b
                        ok = True
                        for r_item in perm:
                            sim_bal = sim_bal + Decimal(r_item.credit_ngn) - Decimal(r_item.debit_ngn)
                            if abs(sim_bal - Decimal(r_item.running_balance_ngn)) > Decimal("0.01"):
                                ok = False
                                break
                        if ok:
                            valid_perm = True
                            break
                    if valid_perm:
                        for k in range(idx_a, end_idx + 1):
                            if any(rb[0] == k for rb in raw_breaks):
                                resolved_indices.add(k)
                                cls_by_idx[k] = "OUT_OF_ORDER_POSTING"
                        break

    findings: list[ForensicFinding] = []
    for idx_r, rec, signed_delta in raw_breaks:
        amt_str = rec.debit_ngn if rec.debit_ngn != "0.00" else rec.credit_ngn
        if idx_r in resolved_indices:
            lbl = cls_by_idx[idx_r]
            findings.append(ForensicFinding(
                finding_type="POSTING_ORDER_TIMING_OFFSET",
                verification_status=f"{lbl} (Reconciled Net Effect: NGN 0.00)",
                tx_date_raw=rec.tx_date_raw, amount_ngn=amt_str,
                rule_citation=f"LEDGER_CONTINUITY_ANALYSIS [{lbl}]: Cumulative balance reconciles",
                evidence_detail=f"{rec.balance_check} | SignedDelta={signed_delta:+.2f} | Class={lbl}",
                source_file=rec.source_file, source_sha256=rec.source_sha256,
                page_no=rec.page_no, line_span=rec.line_span, raw_text=rec.raw_text,
            ))
        else:
            findings.append(ForensicFinding(
                finding_type="RUNNING_BALANCE_BREAK",
                verification_status="UNRESOLVED_CONTINUITY_EXCEPTION",
                tx_date_raw=rec.tx_date_raw, amount_ngn=amt_str,
                rule_citation="LEDGER_CONTINUITY_ANALYSIS [UNRESOLVED]: prev_balance + credit - debit != running_balance",
                evidence_detail=f"{rec.balance_check} | SignedDelta={signed_delta:+.2f}",
                source_file=rec.source_file, source_sha256=rec.source_sha256,
                page_no=rec.page_no, line_span=rec.line_span, raw_text=rec.raw_text,
            ))
    return findings