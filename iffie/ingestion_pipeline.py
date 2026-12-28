"""Dynamic ingestion pipeline -> Canonical Transaction Ledger (CTL) + Evidence Preservation."""
from __future__ import annotations

import csv
import hashlib
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

from iffie.document_classifier import (
    DocumentProfile,
    classify_document,
    infer_semantic_columns,
    verify_debit_credit_orientation,
)

DATE_RE = re.compile(
    r"(?P<dt>\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\d{1,2}[/-][A-Za-z]{3}[/-]\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b)"
)
BAL_RE = re.compile(
    r"(?:RUNNING\s+BALANCE|AVAILABLE\s+BALANCE|BALANCE|BAL)\s*[:\-]?\s*(?:NGN|₦)?\s*([0-9][0-9,]*\.\d{2})",
    re.IGNORECASE,
)
DR_CR_RE = re.compile(
    r"(?:(?P<pre>DR|DEBIT|WITHDRAWAL|OUTFLOW|CHARGE|FEE|CR|CREDIT|DEPOSIT|INFLOW|REFUND)\s*(?:NGN|₦)?\s*(?P<a1>[0-9][0-9,]*\.\d{2}))"
    r"|(?:(?:NGN|₦)?\s*(?P<a2>[0-9][0-9,]*\.\d{2})\s*(?P<suf>DR|CR)\b)",
    re.IGNORECASE,
)
REF_RE = re.compile(r"\b(?:REF|RRN|STAN|SESSION\s*ID)[:\s#-]*([A-Za-z0-9-]+(?:\s+[0-9A-Fa-f]{4,})?)", re.IGNORECASE)

CHANNEL_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("NIP", ("NIP", "INSTANT TRANSFER", "TRF", "TRANSFER")),
    ("POS", ("POS", "POINT OF SALE")),
    ("ATM", ("ATM", "CASH WITHDRAWAL")),
    ("SMS", ("SMS", "ALERT")),
    ("CARD", ("CARD", "WEB", "ONLINE", "VISA", "MASTERCARD", "VERVE")),
    ("FEE_OR_TAX", ("FEE", "CHARGE", "COMMISSION", "VAT", "LEVY", "STAMP", "MAINTENANCE")),
)

CUSTOMER_ORIGIN_RE = re.compile(
    r"(?:\b[A-Z]{3,15}:[A-Z0-9\s\.\-]{2,45}(?::|/)|\bFROM\s+[A-Z0-9\s\.]{3,40}\s+TO\s+[A-Z0-9]|\b(?:NIP|MOBILE|APP|WEB|ONLINE)?\s*TRANSFER\s+TO\b|\bPOS\s+(?:PURCHASE|TRAN|WDR)\b|\bATM\s+WITHDRAWAL\b)",
    re.IGNORECASE,
)

def is_customer_initiated_transfer(description: str) -> bool:
    upper = description.upper()
    if re.search(r"\b(?:ACCOUNT\s+MAINTENANCE|CARD\s+MAINTENANCE|SMS\s+(?:ALERT|NOTIFICATION)|TRANSFER\s+FEE|NIP\s+CHARGE|FIP\s+CHARGE|UPSL\s+CHARGE)\b", upper):
        return False
    return bool(CUSTOMER_ORIGIN_RE.search(upper))

def classify_normalized_category(description: str, debit_ngn: str, credit_ngn: str) -> str:
    upper = description.upper()
    if any(k in upper for k in ("REVERSAL", "REV/", "RVSL")):
        return "REVERSAL"
    if any(k in upper for k in ("VAT", "VALUE ADDED TAX", "STAMP DUTY", "EMTL", "ELECTRONIC MONEY TRANSFER")):
        return "STATUTORY_LEVY"
    if is_customer_initiated_transfer(upper):
        return "TRANSFER" if "POS" not in upper and "ATM" not in upper else "CARD_OR_POS"
    if any(k in upper for k in ("FEE", "CHARGE", "SMS ALERT", "MAINTENANCE", "COMMISSION", "TOKEN")):
        return "FEE_OR_CHARGE"
    if any(k in upper for k in ("POS", "ATM", "CARD", "WEB")):
        return "CARD_OR_POS"
    if any(k in upper for k in ("NIP", "TRANSFER", "TRF", "USSD", "NEFT", "RTGS")):
        return "TRANSFER"
    if Decimal(credit_ngn) > Decimal("0.00") and Decimal(debit_ngn) == Decimal("0.00"):
        return "DEPOSIT_OR_INFLOW"
    return "GENERAL_ENTRY"

def compute_evidence_link_id(source_sha256: str, page_no: int, line_span: str, raw_text: str) -> str:
    payload = f"{source_sha256}|p{page_no}|{line_span}|{raw_text}".encode("utf-8")
    return "EVID-" + hashlib.sha256(payload).hexdigest()[:16].upper()

@dataclass(frozen=True)
class CanonicalRecord:
    tx_date_raw: str
    value_date_raw: str | None
    description: str
    debit_ngn: str
    credit_ngn: str
    running_balance_ngn: str | None
    reference: str | None
    channel: str
    source_bank: str
    source_file: str
    source_sha256: str
    doc_tier: str
    extraction_strategy: str
    extraction_rules_applied: tuple[str, ...]
    ocr_confidence: float | None
    page_no: int
    line_span: str
    raw_text: str
    balance_check: str = "UNCHECKED"
    normalized_category: str = ""
    evidence_link_id: str = ""
    applicable_rule_id: str = "UNASSIGNED"
    investigation_status: str = "UNREVIEWED"
    anomaly_flags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.normalized_category:
            object.__setattr__(
                self,
                "normalized_category",
                classify_normalized_category(self.description, self.debit_ngn, self.credit_ngn),
            )
        if not self.evidence_link_id:
            object.__setattr__(
                self,
                "evidence_link_id",
                compute_evidence_link_id(self.source_sha256, self.page_no, self.line_span, self.raw_text),
            )

    def to_dict(self) -> dict[str, object]:
        d = asdict(self)
        d["extraction_rules_applied"] = list(self.extraction_rules_applied)
        d["anomaly_flags"] = list(self.anomaly_flags)
        return d

def infer_channel(description: str) -> str:
    upper = description.upper()
    for ch, tokens in CHANNEL_KEYWORDS:
        if any(re.search(rf"\b{re.escape(tok)}\b", upper) for tok in tokens):
            return ch
    return "UNCLASSIFIED"

def _to_dec(val: object) -> Decimal | None:
    if val is None:
        return None
    cleaned = re.sub(r"[^\d.\-]", "", str(val).replace(",", ""))
    if not cleaned or cleaned in ("-", ".", "-."):
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None

def _map_tier(doc_class: str) -> str:
    if doc_class in ("STRUCTURED_TABULAR", "STRUCTURED_SPREADSHEET"):
        return "STRUCTURED"
    if doc_class == "SEARCHABLE_PDF":
        return "SEMI_STRUCTURED"
    return "UNSTRUCTURED"

def _check_balance(prev_bal: Decimal | None, dr: Decimal, cr: Decimal, bal: Decimal | None) -> str:
    if prev_bal is not None and bal is not None:
        expected = prev_bal + cr - dr
        if abs(expected - bal) <= Decimal("0.01"):
            return "PASS"
        return f"MISMATCH(expected={expected:.2f},actual={bal:.2f})"
    if bal is not None:
        return "OPENING_OR_UNANCHORED"
    return "MISSING_BALANCE"

PERIOD_RANGE_RE = re.compile(
    r"\b\d{1,2}[/-](?:[A-Za-z]{3}|\d{1,2})[/-]\d{2,4}\s+to\s+\d{1,2}[/-](?:[A-Za-z]{3}|\d{1,2})[/-]\d{2,4}\b",
    re.IGNORECASE,
)
FOOTER_OR_HEADER_RE = re.compile(
    r"(?:FOR\s+FURTHER\s+ENQUIRIES|TRANS\s+DATE\s*\||NARRATION\s*\||SAVINGS\s*-\s*REGULAR|CUSTOMERCARE@)",
    re.IGNORECASE,
)
BARE_DEC_RE = re.compile(r"(?<![A-Za-z0-9./-])([0-9]{1,3}(?:,[0-9]{3})*\.\d{2}|[0-9]+\.\d{2})(?![A-Za-z0-9./-])")

def _classify_ocr_line_role(line: str) -> str:
    s = line.strip()
    if not s:
        return "EMPTY"
    if PERIOD_RANGE_RE.search(s) or FOOTER_OR_HEADER_RE.search(s):
        return "METADATA_OR_FOOTER"
    return "CONTENT"

def resolve_triplet_with_balance_arithmetic(
    a: Decimal,
    b: Decimal,
    c: Decimal,
    prev_bal: Decimal | None,
    learned_order: str = "DR_CR_BAL",
) -> tuple[Decimal, Decimal, Decimal, str, str]:
    """Resolves (A, B, C) into (debit, credit, balance, orientation, rule_tag) via banking arithmetic."""
    tol = Decimal("0.01")
    if prev_bal is not None:
        if abs((prev_bal - a + b) - c) <= tol:
            return a, b, c, "DR_CR_BAL", "BALANCE_ARITHMETIC_DR_CR_BAL"
        if abs((prev_bal + a - b) - c) <= tol:
            return b, a, c, "CR_DR_BAL", "BALANCE_ARITHMETIC_CR_DR_BAL"
    if learned_order == "CR_DR_BAL":
        return b, a, c, "CR_DR_BAL", "POSITIONAL_TRIPLET_CR_DR_BAL"
    return a, b, c, "DR_CR_BAL", "POSITIONAL_TRIPLET_DR_CR_BAL"

def _parse_column_major_ocr_page(
    clean_lines: list[str],
    profile: DocumentProfile,
    doc_tier: str,
    page_no: int,
    source_bank: str,
    ocr_confidence: float | None,
    prev_bal: Decimal | None,
) -> list[CanonicalRecord]:
    """Handles OCR pages where table columns (dates, narrations, debits, credits, balances) were read vertically."""
    standalone_dates = [ln for ln in clean_lines if DATE_RE.fullmatch(ln)]
    if len(standalone_dates) < 4 or len(standalone_dates) % 2 != 0:
        return []
    n_tx = len(standalone_dates) // 2
    tx_dates = standalone_dates[:n_tx]
    val_dates = standalone_dates[n_tx:]

    dec_tokens = [ln for ln in clean_lines if BARE_DEC_RE.fullmatch(ln)]
    if len(dec_tokens) > n_tx * 3:
        dec_tokens = dec_tokens[-(n_tx * 3):]
    if len(dec_tokens) < n_tx * 3:
        return []

    debits = [_to_dec(x) or Decimal("0.00") for x in dec_tokens[:n_tx]]
    credits = [_to_dec(x) or Decimal("0.00") for x in dec_tokens[n_tx : 2 * n_tx]]
    balances = [_to_dec(x) or Decimal("0.00") for x in dec_tokens[2 * n_tx : 3 * n_tx]]

    narr_lines = [
        ln for ln in clean_lines
        if not DATE_RE.fullmatch(ln)
        and not BARE_DEC_RE.fullmatch(ln)
        and not ln.startswith("@")
        and not re.fullmatch(r"\d{10}", ln)
        and ln.upper() not in ("NAIRA", "ACCOUNT HOLDER", "SAVINGS", "CURRENT")
    ]
    joined_narr = " ".join(narr_lines)
    marked_narr = re.sub(r"(\bRef:\s?[A-Za-z0-9-]{6,})\s+", r"\1\n", joined_narr)
    split_parts = marked_narr.split("\n")
    narr_blocks = [" ".join(p.split()) for p in split_parts if p.strip()]
    if len(narr_blocks) > n_tx and len(narr_blocks) >= 2:
        # Merge any leading header fragment into the first transaction narration
        narr_blocks = [narr_blocks[0] + " " + narr_blocks[1]] + narr_blocks[2:]

    out: list[CanonicalRecord] = []
    running_prev = prev_bal
    for idx in range(n_tx):
        narr = narr_blocks[idx] if idx < len(narr_blocks) else f"OCR COLUMN-MAJOR ENTRY {idx + 1}"
        dr, cr, bal = debits[idx], credits[idx], balances[idx]
        ref_m = REF_RE.search(narr)
        status = _check_balance(running_prev, dr, cr, bal)
        running_prev = bal
        raw_joined = f"{tx_dates[idx]} | {narr} | {val_dates[idx]} | {dr:.2f} | {cr:.2f} | {bal:.2f}"
        out.append(
            CanonicalRecord(
                tx_date_raw=tx_dates[idx],
                value_date_raw=val_dates[idx],
                description=narr,
                debit_ngn=f"{dr:.2f}",
                credit_ngn=f"{cr:.2f}",
                running_balance_ngn=f"{bal:.2f}",
                reference=re.sub(r"\s+", "", ref_m.group(1)) if ref_m else None,
                channel=infer_channel(narr),
                source_bank=source_bank,
                source_file=profile.source_file,
                source_sha256=profile.source_sha256,
                doc_tier=doc_tier,
                extraction_strategy=profile.extraction_route,
                extraction_rules_applied=("COLUMN_MAJOR_OCR_RECONSTRUCTION", "BALANCE_ARITHMETIC_VERIFIED"),
                ocr_confidence=ocr_confidence,
                page_no=page_no,
                line_span=f"col-tx-{idx + 1}",
                raw_text=raw_joined,
                balance_check=status,
            )
        )
    return out

def _reconstruct_from_text_lines(
    lines: list[str],
    profile: DocumentProfile,
    doc_tier: str,
    page_no: int = 1,
    source_bank: str = "UNSPECIFIED",
    ocr_confidence: float | None = None,
    initial_prev_bal: Decimal | None = None,
) -> list[CanonicalRecord]:
    clean_lines = [ln.strip() for ln in lines if _classify_ocr_line_role(ln) == "CONTENT"]

    col_major = _parse_column_major_ocr_page(
        clean_lines, profile, doc_tier, page_no, source_bank, ocr_confidence, None
    )
    if col_major:
        return col_major

    blocks: list[tuple[int, int, list[str]]] = []
    pre_ledger_lines: list[str] = []
    start_idx: int | None = None
    buf: list[str] = []

    from iffie.layout_classifier import (
        StatementLayoutClass,
        build_balance_indicator_pair_regex,
        classify_statement_layout,
        extract_metadata_opening_balance,
        infer_debit_credit_from_evidence,
        is_pre_ledger_metadata_block,
        is_post_ledger_metadata_line,
        normalize_balance_sign,
    )

    pair_ind_re = build_balance_indicator_pair_regex()
    PRINT_TIMESTAMP_LINE_RE = re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4},\s*\d{1,2}:\d{2}\s*(?:AM|PM)?$", re.IGNORECASE)

    for idx, s in enumerate(clean_lines, start=1):
        if PRINT_TIMESTAMP_LINE_RE.match(s.strip()) or is_post_ledger_metadata_line(s):
            continue
        if DATE_RE.search(s):
            buf_joined = " ".join(buf)
            has_explicit = bool(DR_CR_RE.search(buf_joined)) or bool(BAL_RE.search(buf_joined)) or bool(pair_ind_re.search(buf_joined))
            has_triplet = len(BARE_DEC_RE.findall(buf_joined)) >= 3
            has_dash_pair = bool(re.search(r"(?:^|\s)-\s+[0-9,]+\.\d{2}\s+[0-9,]+\.\d{2}|[0-9,]+\.\d{2}\s+-\s+[0-9,]+\.\d{2}", buf_joined)) and len(BARE_DEC_RE.findall(buf_joined)) >= 2
            if buf and start_idx is not None and (has_explicit or has_triplet or has_dash_pair):
                blocks.append((start_idx, idx - 1, buf))
                start_idx = idx
                buf = [s]
            elif not buf:
                start_idx = idx
                buf = [s]
            else:
                buf.append(s)
        elif buf:
            buf.append(s)
        else:
            pre_ledger_lines.append(s)
    if buf and start_idx is not None:
        blocks.append((start_idx, len(clean_lines), buf))

    layout_info = classify_statement_layout([" ".join(b[2]) for b in blocks])
    layout_tag = f"LAYOUT_CLASS:{layout_info.layout_class.value}"

    out: list[CanonicalRecord] = []
    meta_obal = extract_metadata_opening_balance(" ".join(pre_ledger_lines)) if pre_ledger_lines else None
    prev_bal: Decimal | None = meta_obal if meta_obal is not None else initial_prev_bal
    learned_order = "DR_CR_BAL"
    # Universal 2-row accounting lookahead: infer CR_DR_BAL vs DR_CR_BAL from row 0->1 balance transition
    if any(re.search(r"[0-9,]+\.\d{2}\s+-\s+[0-9,]+\.\d{2}", " ".join(b[2])) for b in blocks):
        # If statement contains "Amount - Balance" rows, check whether they increase balance (CR_DR_BAL) or decrease balance (DR_CR_BAL)
        for bi in range(1, len(blocks)):
            jb_prev, jb_curr = " ".join(blocks[bi - 1][2]), " ".join(blocks[bi][2])
            mb0 = re.search(r"([0-9,]+\.\d{2})(?:\s+\d{1,3}|\s+[A-Za-z].*)?$", jb_prev)
            mb1 = re.search(r"(?:(?P<d1>-)\s+(?P<c1>[0-9,]+\.\d{2})|(?P<a1>[0-9,]+\.\d{2})\s+(?P<e1>-))\s+(?P<b1>[0-9,]+\.\d{2})(?:\s+\d{1,3}|\s+[A-Za-z].*)?$", jb_curr)
            if mb0 and mb1:
                pb0, pb1 = _to_dec(mb0.group(1)), _to_dec(mb1.group("b1"))
                pv1 = _to_dec(mb1.group("a1") or mb1.group("c1"))
                if pb0 is not None and pb1 is not None and pv1 is not None:
                    if mb1.group("a1") and abs((pb0 + pv1) - pb1) <= Decimal("0.01"):
                        learned_order = "CR_DR_BAL"
                        break
                    if mb1.group("c1") and abs((pb0 - pv1) - pb1) <= Decimal("0.01"):
                        learned_order = "CR_DR_BAL"
                        break
    if len(blocks) >= 2:
        j0, j1 = " ".join(blocks[0][2]), " ".join(blocks[1][2])
        m0 = re.search(r"(?:(?P<d0>-)\s+(?P<c0>[0-9,]+\.\d{2})|(?P<a0>[0-9,]+\.\d{2})\s+(?P<e0>-))\s+(?P<b0>[0-9,]+\.\d{2})\s*$", j0)
        m1 = re.search(r"(?:(?P<d1>-)\s+(?P<c1>[0-9,]+\.\d{2})|(?P<a1>[0-9,]+\.\d{2})\s+(?P<e1>-))\s+(?P<b1>[0-9,]+\.\d{2})\s*$", j1)
        if m0 and m1:
            b0, b1 = _to_dec(m0.group("b0")), _to_dec(m1.group("b1"))
            v1 = _to_dec(m1.group("a1") or m1.group("c1"))
            if b0 is not None and b1 is not None and v1 is not None:
                if m1.group("c1") and abs(b0 - v1 - b1) <= Decimal("0.01"):
                    learned_order = "CR_DR_BAL"
                elif m1.group("a1") and abs(b0 + v1 - b1) <= Decimal("0.01"):
                    learned_order = "CR_DR_BAL"

    for b_idx, (l0, l1, blk) in enumerate(blocks):
        joined = " ".join(blk)
        if is_pre_ledger_metadata_block(joined, has_emitted_transactions=bool(out)):
            meta_obal = extract_metadata_opening_balance(joined)
            if meta_obal is not None:
                prev_bal = meta_obal
            continue

        dates = [m.group("dt") for m in DATE_RE.finditer(joined)]
        if not dates:
            continue
        tx_dt = dates[0]
        val_dt = dates[1] if len(dates) > 1 else None

        bal_m = BAL_RE.search(joined)
        bal = _to_dec(bal_m.group(1)) if bal_m else None

        dr = Decimal("0.00")
        cr = Decimal("0.00")
        rules_used: list[str] = [layout_tag, "DATE_ANCHOR_GROUPING"]
        explicit_matches = list(DR_CR_RE.finditer(joined))
        pair_ind_m = pair_ind_re.search(joined)
        dash_pair_m = re.search(
            r"(?:(?P<dash_dr>-)\s+(?P<cr_amt>[0-9,]+\.\d{2})|(?P<dr_amt>[0-9,]+\.\d{2})\s+(?P<dash_cr>-))\s+(?P<bal_amt>[0-9,]+\.\d{2})(?:\s+\d{1,3}|\s+[A-Za-z].*)?$",
            joined,
        )

        if pair_ind_m and not dash_pair_m:
            raw_tx = _to_dec(pair_ind_m.group("amt1")) or Decimal("0.00")
            raw_bal = _to_dec(pair_ind_m.group("amt2"))
            bal = normalize_balance_sign(raw_bal, pair_ind_m.group("bsign")) if raw_bal is not None else None
            next_amt: Decimal | None = None
            next_bal: Decimal | None = None
            if b_idx + 1 < len(blocks):
                nm = pair_ind_re.search(" ".join(blocks[b_idx + 1][2]))
                if nm:
                    next_amt = _to_dec(nm.group("amt1"))
                    nb_raw = _to_dec(nm.group("amt2"))
                    next_bal = normalize_balance_sign(nb_raw, nm.group("bsign")) if nb_raw is not None else None
            dr, cr, inf_rule = infer_debit_credit_from_evidence(
                raw_amount=raw_tx,
                running_balance=bal,
                prev_balance=prev_bal,
                next_amount=next_amt,
                next_balance=next_bal,
                narration_text=joined,
            )
            rules_used.extend(["TWO_NUMERIC_WITH_BALANCE_INDICATOR", inf_rule])
        elif dash_pair_m:
            bal = _to_dec(dash_pair_m.group("bal_amt"))
            raw_amt = _to_dec(dash_pair_m.group("dr_amt") or dash_pair_m.group("cr_amt")) or Decimal("0.00")
            if learned_order == "CR_DR_BAL":
                if dash_pair_m.group("dr_amt"):
                    dr, cr = Decimal("0.00"), raw_amt
                else:
                    dr, cr = raw_amt, Decimal("0.00")
                rules_used.extend(["DASH_ZERO_COLUMN_PAIR", "ORIENTATION_CR_DR_BAL"])
            else:
                if dash_pair_m.group("dr_amt"):
                    a, b = raw_amt, Decimal("0.00")
                else:
                    a, b = Decimal("0.00"), raw_amt
                if bal is not None:
                    dr, cr, bal, learned_order, arith_rule = resolve_triplet_with_balance_arithmetic(
                        a, b, bal, prev_bal, learned_order=learned_order
                    )
                    rules_used.extend(["DASH_ZERO_COLUMN_PAIR", arith_rule])
                else:
                    dr, cr = a, b
                    rules_used.append("DASH_ZERO_COLUMN_PAIR")
        elif explicit_matches:
            for m in explicit_matches:
                tag = (m.group("pre") or m.group("suf") or "").upper()
                amt = _to_dec(m.group("a1") or m.group("a2"))
                if amt is None:
                    continue
                if tag in ("DR", "DEBIT", "WITHDRAWAL", "OUTFLOW", "CHARGE", "FEE"):
                    dr += amt
                    rules_used.append(f"DR_MARKER:{tag}")
                elif tag in ("CR", "CREDIT", "DEPOSIT", "INFLOW", "REFUND"):
                    cr += amt
                    rules_used.append(f"CR_MARKER:{tag}")
            if bal is not None:
                rules_used.append("RUNNING_BALANCE_MARKER")
        else:
            bare_decs = [v for v in (_to_dec(x) for x in BARE_DEC_RE.findall(joined)) if v is not None]
            if len(bare_decs) >= 3:
                a, b, c = bare_decs[-3], bare_decs[-2], bare_decs[-1]
                dr, cr, bal, learned_order, arith_rule = resolve_triplet_with_balance_arithmetic(
                    a, b, c, prev_bal, learned_order=learned_order
                )
                rules_used.append(arith_rule)

        ref_m = REF_RE.search(joined)
        if ref_m:
            rules_used.append("REF_TOKEN_EXTRACTION")
        status = _check_balance(prev_bal, dr, cr, bal)
        if bal is not None:
            prev_bal = bal

        out.append(
            CanonicalRecord(
                tx_date_raw=tx_dt,
                value_date_raw=val_dt,
                description=joined,
                debit_ngn=f"{dr:.2f}",
                credit_ngn=f"{cr:.2f}",
                running_balance_ngn=f"{bal:.2f}" if bal is not None else None,
                reference=re.sub(r"\s+", "", ref_m.group(1)) if ref_m else None,
                channel=infer_channel(joined),
                source_bank=source_bank,
                source_file=profile.source_file,
                source_sha256=profile.source_sha256,
                doc_tier=doc_tier,
                extraction_strategy=profile.extraction_route,
                extraction_rules_applied=tuple(rules_used),
                ocr_confidence=ocr_confidence,
                page_no=page_no,
                line_span=f"{l0}-{l1}",
                raw_text=chr(10).join(blk),
                balance_check=status,
            )
        )
    return out

def _reconstruct_from_rows(
    raw_rows: list[list[str]],
    profile: DocumentProfile,
    doc_tier: str,
    source_bank: str = "UNSPECIFIED",
) -> list[CanonicalRecord]:
    non_empty = [(idx, r) for idx, r in enumerate(raw_rows, start=1) if any(str(c).strip() for c in r)]
    if not non_empty:
        return []

    hdr_pos, hdr_cells = max(
        non_empty[:30],
        key=lambda pair: len(infer_semantic_columns([str(x) for x in pair[1]])),
    )
    headers = [str(c).strip() for c in hdr_cells]
    raw_col_map = infer_semantic_columns(headers)
    val_col = next((h for h in headers if "value" in h.lower() and "date" in h.lower()), None)

    dict_rows: list[tuple[int, dict[str, str]]] = []
    for line_no, cells in non_empty:
        if line_no <= hdr_pos:
            continue
        padded = [str(c).strip() for c in cells] + [""] * max(0, len(headers) - len(cells))
        dict_rows.append((line_no, dict(zip(headers, padded))))

    col_map = verify_debit_credit_orientation([r for _, r in dict_rows], raw_col_map)
    swapped = col_map.get("debit") != raw_col_map.get("debit")

    out: list[CanonicalRecord] = []
    prev_bal: Decimal | None = None

    for line_no, r in dict_rows:
        dt_val = r.get(col_map["date"], "") if "date" in col_map else ""
        val_dt = (r.get(val_col, "") or None) if val_col else None
        desc_val = (
            r.get(col_map["description"], "")
            if "description" in col_map
            else " | ".join(v for v in r.values() if v)
        )
        dt_match = DATE_RE.search(desc_val)
        if not dt_val and not dt_match:
            continue
        dr_d = _to_dec(r.get(col_map["debit"])) if "debit" in col_map else None
        cr_d = _to_dec(r.get(col_map["credit"])) if "credit" in col_map else None
        bal = _to_dec(r.get(col_map["balance"])) if "balance" in col_map else None
        dr_val = dr_d if dr_d is not None else Decimal("0.00")
        cr_val = cr_d if cr_d is not None else Decimal("0.00")
        ref_val = (r.get(col_map["reference"]) or None) if "reference" in col_map else None
        status = _check_balance(prev_bal, dr_val, cr_val, bal)
        if bal is not None:
            prev_bal = bal

        rules_used = [f"HEADER_ROW:{hdr_pos}", "SEMANTIC_COLUMN_MAP"]
        if swapped:
            rules_used.append("BALANCE_VERIFIED_DR_CR_SWAP")

        out.append(
            CanonicalRecord(
                tx_date_raw=dt_val or dt_match.group("dt"),
                value_date_raw=val_dt,
                description=desc_val,
                debit_ngn=f"{dr_val:.2f}",
                credit_ngn=f"{cr_val:.2f}",
                running_balance_ngn=f"{bal:.2f}" if bal is not None else None,
                reference=ref_val,
                channel=infer_channel(desc_val),
                source_bank=source_bank,
                source_file=profile.source_file,
                source_sha256=profile.source_sha256,
                doc_tier=doc_tier,
                extraction_strategy=profile.extraction_route,
                extraction_rules_applied=tuple(rules_used),
                ocr_confidence=None,
                page_no=1,
                line_span=f"{line_no}-{line_no}",
                raw_text=" | ".join(r.values()),
                balance_check=status,
            )
        )
    return out

def ingest_document_to_ctl(
    path: str | Path,
    source_bank: str = "UNSPECIFIED",
) -> tuple[DocumentProfile, list[CanonicalRecord]]:
    p = Path(path)
    profile = classify_document(p)
    tier = _map_tier(profile.doc_class)

    if profile.doc_class == "STRUCTURED_TABULAR":
        delim = "\t" if p.suffix.lower() == ".tsv" else ","
        with open(p, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
            rows = list(csv.reader(f, delimiter=delim))
        return profile, _reconstruct_from_rows(rows, profile, tier, source_bank=source_bank)

    if profile.doc_class == "STRUCTURED_SPREADSHEET":
        import pandas as pd
        df = pd.read_excel(p, header=None, dtype=str).fillna("")
        return profile, _reconstruct_from_rows(df.values.tolist(), profile, tier, source_bank=source_bank)

    if profile.doc_class == "SEARCHABLE_PDF":
        from pypdf import PdfReader
        reader = PdfReader(str(p))
        records: list[CanonicalRecord] = []
        running_prev: Decimal | None = None
        for pno, page in enumerate(reader.pages, start=1):
            txt = page.extract_text() or ""
            page_recs = _reconstruct_from_text_lines(
                txt.splitlines(),
                profile,
                tier,
                page_no=pno,
                source_bank=source_bank,
                initial_prev_bal=running_prev,
            )
            for r in page_recs:
                if r.running_balance_ngn is not None:
                    running_prev = Decimal(r.running_balance_ngn)
            records.extend(page_recs)
        return profile, records

    if profile.doc_class in ("IMAGE_SCAN", "SCANNED_IMAGE_PDF"):
        from iffie.ocr_adapter import extract_ocr_pages
        ocr_pages = extract_ocr_pages(p)
        records: list[CanonicalRecord] = []
        running_prev: Decimal | None = None
        for page_res in ocr_pages:
            page_recs = _reconstruct_from_text_lines(
                page_res.text.splitlines(),
                profile,
                tier,
                page_no=page_res.page_no,
                source_bank=source_bank,
                ocr_confidence=page_res.mean_confidence,
                initial_prev_bal=running_prev,
            )
            for r in page_recs:
                if r.running_balance_ngn is not None:
                    running_prev = Decimal(r.running_balance_ngn)
            for r in page_recs:
                tagged = tuple(list(r.extraction_rules_applied) + ["OCR_TESSERACT_PAGE"])
                records.append(CanonicalRecord(**{**r.to_dict(), "extraction_rules_applied": tagged}))
        return profile, records

    raw_text = p.read_text(encoding="utf-8-sig", errors="replace")
    return profile, _reconstruct_from_text_lines(raw_text.splitlines(), profile, tier, page_no=1, source_bank=source_bank)
