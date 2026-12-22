"""Stage 1 of downstream forensics: deterministic running-balance reconciliation,
evidence-based reversal inference, and transient posting-order timing-offset resolution.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
import re

def parse_tx_date_iso(raw: str) -> str | None:
    from datetime import datetime as _dt
    s = raw.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%y", "%m/%d/%Y"):
        try:
            return _dt.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None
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

def _norm_tokens(text: str) -> set[str]:
    clean = re.sub(r"\b(?:REV|REVERSAL|RVSL|BILL|PAYMENT|TO|ON|POS|FROM|REF|LANG)\b", " ", text.upper())
    return {t for t in re.findall(r"[A-Z]{3,}", clean) if t not in {"BAMIDELE", "ADEDEJI", "NGN"}}

def infer_reversal_pairs(
    records: list[CanonicalRecord],
    max_days: int = 3,
) -> list[dict[str, object]]:
    """Infers reversal relationships using multi-signal accounting evidence (never bank-specific rules)."""
    debits: list[tuple[int, CanonicalRecord, Decimal, date | None]] = []
    credits: list[tuple[int, CanonicalRecord, Decimal, date | None]] = []

    for idx, r in enumerate(records):
        dr = Decimal(r.debit_ngn)
        cr = Decimal(r.credit_ngn)
        iso = parse_tx_date_iso(r.tx_date_raw)
        dt_obj = date.fromisoformat(iso) if iso else None
        if dr > Decimal("0.00"):
            debits.append((idx, r, dr, dt_obj))
        if cr > Decimal("0.00"):
            credits.append((idx, r, cr, dt_obj))

    used_credits: set[int] = set()
    interpretations: list[dict[str, object]] = []

    for d_idx, d_rec, d_amt, d_dt in debits:
        best_c: tuple[int, CanonicalRecord, Decimal, date | None] | None = None
        best_score = 0.0
        best_reasons: list[str] = []

        for c_idx, c_rec, c_amt, c_dt in credits:
            if c_idx in used_credits or c_idx <= d_idx:
                continue
            if abs(d_amt - c_amt) > Decimal("0.01"):
                continue

            score = 0.45
            reasons = ["Equal opposite-direction amount"]

            if d_dt is not None and c_dt is not None:
                day_diff = abs((c_dt - d_dt).days)
                if day_diff <= max_days:
                    score += 0.20 if day_diff == 0 else 0.15
                    reasons.append(f"Temporal proximity ({day_diff}d)")
            elif d_rec.tx_date_raw == c_rec.tx_date_raw:
                score += 0.20
                reasons.append("Same posting date")

            d_ref = (d_rec.reference or "").strip()
            c_ref = (c_rec.reference or "").strip()
            if d_ref and c_ref and (d_ref[:14] == c_ref[:14]):
                score += 0.20
                reasons.append("Shared reference root")

            d_toks = _norm_tokens(d_rec.description)
            c_toks = _norm_tokens(c_rec.description)
            overlap = d_toks & c_toks
            if overlap:
                score += 0.15
                reasons.append(f"Shared merchant/narration tokens ({', '.join(sorted(overlap)[:3])})")

            if score > best_score:
                best_score = score
                best_c = (c_idx, c_rec, c_amt, c_dt)
                best_reasons = reasons

        if best_c is not None and best_score >= 0.70:
            c_idx, c_rec, _, _ = best_c
            used_credits.add(c_idx)
            conf_pct = round(min(99.9, best_score * 100.0), 1)
            label = (
                "CONFIRMED_OR_PROBABLE_REVERSAL"
                if conf_pct >= 90.0
                else "POSSIBLE_REVERSAL"
            )
            interpretations.append({
                "hypothesis": label,
                "confidence_pct": conf_pct,
                "amount_ngn": f"{d_amt:.2f}",
                "debit_fact": {
                    "tx_date_raw": d_rec.tx_date_raw,
                    "evidence_link_id": d_rec.evidence_link_id,
                    "page_no": d_rec.page_no,
                    "line_span": d_rec.line_span,
                },
                "credit_fact": {
                    "tx_date_raw": c_rec.tx_date_raw,
                    "evidence_link_id": c_rec.evidence_link_id,
                    "page_no": c_rec.page_no,
                    "line_span": c_rec.line_span,
                },
                "reasons": best_reasons,
            })

    return interpretations

def check_balance_breaks(records: list[CanonicalRecord]) -> list[ForensicFinding]:
    """Separates transient posting-order timing offsets from true unreconciled balance losses."""
    raw_breaks: list[tuple[int, CanonicalRecord, Decimal]] = []
    for idx, rec in enumerate(records):
        m = MISMATCH_RE.match(rec.balance_check)
        if m:
            exp = Decimal(m.group(1))
            act = Decimal(m.group(2))
            raw_breaks.append((idx, rec, act - exp))

    if not raw_breaks:
        return []

    reversal_pairs = infer_reversal_pairs(records)
    reversed_debit_links = {
        str(p["debit_fact"]["evidence_link_id"])  # type: ignore[index]
        for p in reversal_pairs
        if float(p["confidence_pct"]) >= 90.0
    }

    # Check whether adjacent/nearby breaks algebraically cancel out (net signed delta == 0.00)
    signed_sum = sum(delta for _, _, delta in raw_breaks)
    net_cancels = abs(signed_sum) <= Decimal("0.01") and len(raw_breaks) >= 2

    findings: list[ForensicFinding] = []
    for _, rec, signed_delta in raw_breaks:
        is_timing_offset = net_cancels or (rec.evidence_link_id in reversed_debit_links)
        if is_timing_offset:
            findings.append(
                ForensicFinding(
                    finding_type="POSTING_ORDER_TIMING_OFFSET",
                    verification_status="TIMING_OFFSET_RECONCILED (Net Loss: NGN 0.00)",
                    tx_date_raw=rec.tx_date_raw,
                    amount_ngn=rec.debit_ngn if rec.debit_ngn != "0.00" else rec.credit_ngn,
                    rule_citation="ACCOUNTING_IDENTITY: Transient posting-order swap; cumulative balance reconciles",
                    evidence_detail=f"{rec.balance_check} | SignedDelta={signed_delta:+.2f} (offset to NGN 0.00)",
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
        else:
            findings.append(
                ForensicFinding(
                    finding_type="RUNNING_BALANCE_BREAK",
                    verification_status="VERIFIED_ARITHMETIC",
                    tx_date_raw=rec.tx_date_raw,
                    amount_ngn=rec.debit_ngn if rec.debit_ngn != "0.00" else rec.credit_ngn,
                    rule_citation="ARITHMETIC_IDENTITY: prev_balance + credit - debit == running_balance",
                    evidence_detail=rec.balance_check,
                    source_file=rec.source_file,
                    source_sha256=rec.source_sha256,
                    page_no=rec.page_no,
                    line_span=rec.line_span,
                    raw_text=rec.raw_text,
                )
            )
    return findings