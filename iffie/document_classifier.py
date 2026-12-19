"""Dynamic document classifier and semantic schema mapper (bank-agnostic)."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
from pathlib import Path
import re

ROLE_SYNONYMS: dict[str, tuple[str, ...]] = {
    "date": ("date", "txn date", "trans date", "posting", "value date"),
    "description": ("narration", "description", "details", "particulars", "remarks", "memo"),
    "debit": ("debit", "dr", "withdrawal", "withdrawals", "money out", "outflow", "charge", "fee"),
    "credit": ("credit", "cr", "deposit", "deposits", "money in", "inflow", "refund"),
    "balance": ("running balance", "available balance", "balance", "bal", "closing"),
    "reference": ("reference", "ref", "rrn", "session id", "stan", "trace"),
}


@dataclass(frozen=True)
class DocumentProfile:
    source_file: str
    source_sha256: str
    doc_class: str
    extraction_route: str
    detected_columns: dict[str, str]
    notes: str


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def infer_semantic_columns(headers: list[str]) -> dict[str, str]:
    mapped: dict[str, str] = {}
    used: set[str] = set()
    for role, synonyms in ROLE_SYNONYMS.items():
        for h in headers:
            if h in used:
                continue
            norm = re.sub(r"[^a-z0-9]+", " ", str(h).strip().lower()).strip()
            if any(norm == syn or syn in norm.split() or (len(syn.split()) > 1 and syn in norm) for syn in synonyms):
                mapped[role] = h
                used.add(h)
                break
    return mapped


def _dec(val: object) -> Decimal | None:
    if val is None:
        return None
    s = re.sub(r"[^\d.\-]", "", str(val).replace(",", ""))
    if not s or s in ("-", ".", "-."):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def verify_debit_credit_orientation(rows: list[dict[str, object]], col_map: dict[str, str]) -> dict[str, str]:
    if not all(k in col_map for k in ("debit", "credit", "balance")):
        return col_map

    def score_mapping(dr_col: str, cr_col: str) -> int:
        matches = 0
        prev_bal: Decimal | None = None
        for r in rows:
            bal = _dec(r.get(col_map["balance"]))
            dr = _dec(r.get(dr_col)) or Decimal("0")
            cr = _dec(r.get(cr_col)) or Decimal("0")
            if prev_bal is not None and bal is not None:
                if abs((prev_bal + cr - dr) - bal) <= Decimal("0.01"):
                    matches += 1
            if bal is not None:
                prev_bal = bal
        return matches

    if score_mapping(col_map["credit"], col_map["debit"]) > score_mapping(col_map["debit"], col_map["credit"]):
        fixed = dict(col_map)
        fixed["debit"], fixed["credit"] = col_map["credit"], col_map["debit"]
        return fixed
    return col_map


def classify_document(path: str | Path) -> DocumentProfile:
    p = Path(path)
    digest = sha256_file(p)
    ext = p.suffix.lower()

    if ext in (".csv", ".tsv"):
        delim = "\t" if ext == ".tsv" else ","
        with open(p, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
            reader = csv.reader(f, delimiter=delim)
            first_rows = [r for _, r in zip(range(25), reader) if any(c.strip() for c in r)]
        header_row = max(first_rows, key=lambda r: len(infer_semantic_columns(r)), default=[])
        col_map = infer_semantic_columns(header_row)
        return DocumentProfile(
            source_file=p.name,
            source_sha256=digest,
            doc_class="STRUCTURED_TABULAR",
            extraction_route="DYNAMIC_HEADER_AND_BALANCE_VERIFIED_CSV",
            detected_columns=col_map,
            notes=f"Detected {len(col_map)} semantic roles dynamically from {len(header_row)} columns.",
        )

    if ext in (".xlsx", ".xls"):
        return DocumentProfile(
            source_file=p.name,
            source_sha256=digest,
            doc_class="STRUCTURED_SPREADSHEET",
            extraction_route="DYNAMIC_SHEET_SCAN_AND_BALANCE_VERIFIED_EXCEL",
            detected_columns={},
            notes="Scans rows dynamically to locate header row regardless of preamble lines.",
        )

    if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"):
        return DocumentProfile(
            source_file=p.name,
            source_sha256=digest,
            doc_class="IMAGE_SCAN",
            extraction_route="OCR_THEN_SEMANTIC_PURE_TEXT_RECONSTRUCTION",
            detected_columns={},
            notes="Image scan detected; routes to OCR before line reconstruction.",
        )

    if ext == ".pdf":
        raw_bytes = p.read_bytes()
        if b"BT" in raw_bytes and (b"Tj" in raw_bytes or b"TJ" in raw_bytes):
            return DocumentProfile(
                source_file=p.name,
                source_sha256=digest,
                doc_class="SEARCHABLE_PDF",
                extraction_route="TEXT_STREAM_THEN_SEMANTIC_RECONSTRUCTION",
                detected_columns={},
                notes="Embedded PDF text operators found; extracts lines without assuming fixed tables.",
            )
        return DocumentProfile(
            source_file=p.name,
            source_sha256=digest,
            doc_class="SCANNED_IMAGE_PDF",
            extraction_route="OCR_THEN_SEMANTIC_PURE_TEXT_RECONSTRUCTION",
            detected_columns={},
            notes="No embedded PDF text operators found; routes to OCR.",
        )

    return DocumentProfile(
        source_file=p.name,
        source_sha256=digest,
        doc_class="UNSTRUCTURED_PURE_TEXT",
        extraction_route="SEMANTIC_PURE_TEXT_RECONSTRUCTION",
        detected_columns={},
        notes="Treated as pure text: reconstructs entries by date, DR/CR markers, and running balance.",
    )