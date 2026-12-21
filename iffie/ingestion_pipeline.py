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
    r"(?P<dt>\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\d{1,2}-[A-Za-z]{3}-\d{2,4}\b|\b\d{4}-\d{2}-\d{2}\b)"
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
REF_RE = re.compile(r"\b(?:REF|RRN|STAN|SESSION\s*ID)[:\s#-]*([A-Za-z0-9-]+)", re.IGNORECASE)

CHANNEL_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("NIP", ("NIP", "INSTANT TRANSFER", "TRF", "TRANSFER")),
    ("POS", ("POS", "POINT OF SALE")),
    ("ATM", ("ATM", "CASH WITHDRAWAL")),
    ("SMS", ("SMS", "ALERT")),
    ("CARD", ("CARD", "WEB", "ONLINE", "VISA", "MASTERCARD", "VERVE")),
    ("FEE_OR_TAX", ("FEE", "CHARGE", "COMMISSION", "VAT", "LEVY", "STAMP", "MAINTENANCE")),
)

def classify_normalized_category(description: str, debit_ngn: str, credit_ngn: str) -> str:
    upper = description.upper()
    if any(k in upper for k in ("REVERSAL", "REV/", "RVSL")):
        return "REVERSAL"
    if any(k in upper for k in ("VAT", "VALUE ADDED TAX", "STAMP DUTY", "EMTL", "ELECTRONIC MONEY TRANSFER")):
        return "STATUTORY_LEVY"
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

def _reconstruct_from_text_lines(
    lines: list[str],
    profile: DocumentProfile,
    doc_tier: str,
    page_no: int = 1,
    source_bank: str = "UNSPECIFIED",
    ocr_confidence: float | None = None,
) -> list[CanonicalRecord]:
    blocks: list[tuple[int, int, list[str]]] = []
    start_idx: int | None = None
    buf: list[str] = []

    for idx, line in enumerate(lines, start=1):
        s = line.strip()
        if not s:
            continue
        if DATE_RE.search(s):
            buf_joined = " ".join(buf)
            has_amt_or_bal = bool(buf) and (bool(DR_CR_RE.search(buf_joined)) or bool(BAL_RE.search(buf_joined)))
            if buf and start_idx is not None and has_amt_or_bal:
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
    if buf and start_idx is not None:
        blocks.append((start_idx, len(lines), buf))

    out: list[CanonicalRecord] = []
    prev_bal: Decimal | None = None
    for l0, l1, blk in blocks:
        joined = " ".join(blk)
        dates = [m.group("dt") for m in DATE_RE.finditer(joined)]
        if not dates:
            continue
        tx_dt = dates[0]
        val_dt = dates[1] if len(dates) > 1 else None

        bal_m = BAL_RE.search(joined)
        bal = _to_dec(bal_m.group(1)) if bal_m else None

        dr = Decimal("0.00")
        cr = Decimal("0.00")
        rules_used: list[str] = ["DATE_ANCHOR_GROUPING"]
        for m in DR_CR_RE.finditer(joined):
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
                reference=ref_m.group(1) if ref_m else None,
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
        for pno, page in enumerate(reader.pages, start=1):
            txt = page.extract_text() or ""
            records.extend(_reconstruct_from_text_lines(txt.splitlines(), profile, tier, page_no=pno, source_bank=source_bank))
        return profile, records

    if profile.doc_class in ("IMAGE_SCAN", "SCANNED_IMAGE_PDF"):
        from iffie.ocr_adapter import extract_ocr_pages
        ocr_pages = extract_ocr_pages(p)
        records: list[CanonicalRecord] = []
        for page_res in ocr_pages:
            page_recs = _reconstruct_from_text_lines(
                page_res.text.splitlines(),
                profile,
                tier,
                page_no=page_res.page_no,
                source_bank=source_bank,
                ocr_confidence=page_res.mean_confidence,
            )
            for r in page_recs:
                tagged = tuple(list(r.extraction_rules_applied) + ["OCR_TESSERACT_PAGE"])
                records.append(CanonicalRecord(**{**r.to_dict(), "extraction_rules_applied": tagged}))
        return profile, records

    raw_text = p.read_text(encoding="utf-8-sig", errors="replace")
    return profile, _reconstruct_from_text_lines(raw_text.splitlines(), profile, tier, page_no=1, source_bank=source_bank)
