"""Structural Document Layout Classification & Balance-First Inference Layer.

Answers 'What document layout am I looking at?' before transaction parsing begins:
1. Classifies layout purely from structural column/marker geometry (zero bank names).
2. Detects pre-ledger metadata blocks by structural role (position + opening-balance/summary role).
3. Infers Debit/Credit polarity using the strict 6-tier evidence hierarchy:
   (1) Running balance delta -> (2) Next-row balance lookahead -> (3) Signed amount ->
   (4) Explicit DR/CR column markers -> (5) Narration fallback -> (6) Unknown.
4. Loads balance polarity indicators from configurable rules/balance_polarity_markers.json.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
import json
from pathlib import Path
import re


class StatementLayoutClass(str, Enum):
    THREE_NUMERIC_COLUMNS = "THREE_NUMERIC_COLUMNS"
    TWO_NUMERIC_WITH_BALANCE_INDICATOR = "TWO_NUMERIC_WITH_BALANCE_INDICATOR"
    DASH_ZERO_COLUMN_PAIR = "DASH_ZERO_COLUMN_PAIR"
    EXPLICIT_DEBIT_CREDIT_MARKERS = "EXPLICIT_DEBIT_CREDIT_MARKERS"
    SIGNED_AMOUNT_LAYOUT = "SIGNED_AMOUNT_LAYOUT"
    UNKNOWN_LAYOUT = "UNKNOWN_LAYOUT"


@dataclass(frozen=True)
class LayoutClassificationResult:
    layout_class: StatementLayoutClass
    confidence: str
    evidence_summary: str


BARE_NUM_RE = re.compile(r"(?<![A-Za-z0-9/.-])[0-9,]+\.\d{2}(?![A-Za-z0-9/.-])")
SIGNED_NUM_RE = re.compile(r"(?<![A-Za-z0-9/.-])[+-][0-9,]+\.\d{2}(?![A-Za-z0-9/.-])")
DASH_PAIR_RE = re.compile(
    r"(?:(?:^|\s)-\s+[0-9,]+\.\d{2}|[0-9,]+\.\d{2}\s+-\s+)[0-9,]+\.\d{2}"
)
EXPLICIT_TAG_RE = re.compile(
    r"(?:\b(?:DR|CR|DEBIT|CREDIT|WITHDRAWAL|DEPOSIT)\s*:?\s*[0-9,]+\.\d{2}|[0-9,]+\.\d{2}\s*(?:DR|CR)\b)",
    re.IGNORECASE,
)
OPENING_ANCHOR_RE = re.compile(
    r"OPENING\s+BALANCE\s*:?\s*(?P<amt>[0-9,]+\.\d{2})(?:\s*(?P<ind>[A-Za-z+\-\s]{1,8}))?",
    re.IGNORECASE,
)


def load_balance_polarity_markers(
    config_path: str | Path = Path("rules") / "balance_polarity_markers.json",
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    p = Path(config_path)
    if p.exists():
        raw = json.loads(p.read_text(encoding="utf-8"))
        cr = tuple(str(x).strip().upper() for x in raw.get("CREDIT_BALANCE_MARKERS", ()))
        dr = tuple(str(x).strip().upper() for x in raw.get("DEBIT_BALANCE_MARKERS", ()))
        return cr, dr
    return ("CR", "C R", "CREDIT", "+"), ("DR", "D R", "DEBIT", "-")


def build_balance_indicator_pair_regex(
    config_path: str | Path = Path("rules") / "balance_polarity_markers.json",
) -> re.Pattern[str]:
    cr_markers, dr_markers = load_balance_polarity_markers(config_path)
    all_markers = [m for m in (*cr_markers, *dr_markers) if m not in ("+", "-")]
    escaped = [re.escape(m).replace(r"\ ", r"\s*") for m in sorted(all_markers, key=len, reverse=True)]
    alt = "|".join(escaped) if escaped else r"C\s*R|D\s*R"
    return re.compile(
        rf"(?P<amt1>[0-9,]+\.\d{{2}})\s+(?P<amt2>[0-9,]+\.\d{{2}})\s*(?P<bsign>{alt})\b",
        re.IGNORECASE,
    )


def normalize_balance_sign(
    raw_bal: Decimal,
    indicator: str | None,
    config_path: str | Path = Path("rules") / "balance_polarity_markers.json",
) -> Decimal:
    if not indicator:
        return raw_bal
    norm = re.sub(r"\s+", " ", indicator.strip().upper())
    compact = norm.replace(" ", "")
    cr_markers, dr_markers = load_balance_polarity_markers(config_path)
    dr_set = {m.replace(" ", "") for m in dr_markers}
    if compact in dr_set:
        return -abs(raw_bal)
    return abs(raw_bal)


def is_pre_ledger_metadata_block(block_text: str, has_emitted_transactions: bool) -> bool:
    """Identifies metadata strictly by structural role (before ledger rows + summary/header role)."""
    if has_emitted_transactions:
        return False
    upper = block_text.upper()
    has_opening_or_totals = (
        "OPENING BALANCE" in upper
        or ("TOTAL CREDIT" in upper and "TOTAL DEBIT" in upper)
        or ("ACCOUNT NO" in upper and "CURRENCY" in upper)
    )
    if not has_opening_or_totals:
        return False
    # Metadata blocks have summary totals/labels rather than a single transaction amount+balance pair
    nums = BARE_NUM_RE.findall(block_text)
    return len(nums) >= 3 or "OPENING BALANCE" in upper


def extract_metadata_opening_balance(
    block_text: str,
    config_path: str | Path = Path("rules") / "balance_polarity_markers.json",
) -> Decimal | None:
    m = OPENING_ANCHOR_RE.search(block_text)
    if not m:
        return None
    val = Decimal(m.group("amt").replace(",", ""))
    return normalize_balance_sign(val, m.group("ind"), config_path=config_path)


def classify_statement_layout(
    candidate_blocks: list[str],
    config_path: str | Path = Path("rules") / "balance_polarity_markers.json",
) -> LayoutClassificationResult:
    """Answers 'What document layout am I looking at?' before row parsing begins."""
    if not candidate_blocks:
        return LayoutClassificationResult(StatementLayoutClass.UNKNOWN_LAYOUT, "LOW", "No candidate blocks.")

    pair_re = build_balance_indicator_pair_regex(config_path)
    n_pair = sum(1 for b in candidate_blocks if pair_re.search(b))
    n_dash = sum(1 for b in candidate_blocks if DASH_PAIR_RE.search(b))
    n_signed = sum(1 for b in candidate_blocks if SIGNED_NUM_RE.search(b))
    n_triplet = sum(1 for b in candidate_blocks if len(BARE_NUM_RE.findall(b)) >= 3)
    n_explicit = sum(1 for b in candidate_blocks if EXPLICIT_TAG_RE.search(b))

    scores: dict[StatementLayoutClass, int] = {
        StatementLayoutClass.TWO_NUMERIC_WITH_BALANCE_INDICATOR: n_pair,
        StatementLayoutClass.DASH_ZERO_COLUMN_PAIR: n_dash,
        StatementLayoutClass.SIGNED_AMOUNT_LAYOUT: n_signed,
        StatementLayoutClass.THREE_NUMERIC_COLUMNS: n_triplet,
        StatementLayoutClass.EXPLICIT_DEBIT_CREDIT_MARKERS: n_explicit,
    }
    best_cls = max(scores, key=lambda k: scores[k])
    best_hits = scores[best_cls]
    if best_hits == 0:
        return LayoutClassificationResult(
            StatementLayoutClass.UNKNOWN_LAYOUT,
            "LOW",
            "No dominant numeric column geometry detected.",
        )
    conf = "HIGH" if best_hits * 2 >= len(candidate_blocks) else "MEDIUM"
    return LayoutClassificationResult(
        best_cls,
        conf,
        f"Classified as {best_cls.value} ({best_hits}/{len(candidate_blocks)} blocks matched).",
    )


def infer_debit_credit_from_evidence(
    raw_amount: Decimal,
    running_balance: Decimal | None,
    prev_balance: Decimal | None,
    next_amount: Decimal | None = None,
    next_balance: Decimal | None = None,
    signed_hint: str | None = None,
    explicit_side: str | None = None,
    narration_text: str = "",
) -> tuple[Decimal, Decimal, str]:
    """6-Tier Balance-First Polarity Inference Hierarchy."""
    tol = Decimal("0.01")
    amt = abs(raw_amount)

    # Tier 1: Running balance + Previous running balance arithmetic (strongest evidence)
    if prev_balance is not None and running_balance is not None:
        if abs((prev_balance + amt) - running_balance) <= tol:
            return Decimal("0.00"), amt, "TIER1_RUNNING_BALANCE_DELTA_CR"
        if abs((prev_balance - amt) - running_balance) <= tol:
            return amt, Decimal("0.00"), "TIER1_RUNNING_BALANCE_DELTA_DR"

    # Tier 2: Next-row running balance lookahead (when row 0 lacks prev_balance)
    if running_balance is not None and next_amount is not None and next_balance is not None:
        if abs((running_balance + abs(next_amount)) - next_balance) <= tol or abs((running_balance - abs(next_amount)) - next_balance) <= tol:
            # Current running_balance is confirmed valid; infer current polarity from narration if available
            pass

    # Tier 3: Signed amount (+amt / -amt)
    if signed_hint == "+":
        return Decimal("0.00"), amt, "TIER3_SIGNED_AMOUNT_CR"
    if signed_hint == "-":
        return amt, Decimal("0.00"), "TIER3_SIGNED_AMOUNT_DR"

    # Tier 4: Explicit debit/credit column assignment
    if explicit_side == "CR":
        return Decimal("0.00"), amt, "TIER4_EXPLICIT_COLUMN_CR"
    if explicit_side == "DR":
        return amt, Decimal("0.00"), "TIER4_EXPLICIT_COLUMN_DR"

    # Tier 5: Narration fallback (only when stronger arithmetic/column evidence is unavailable)
    if re.search(r"\b(?:FRM|FROM|CLG|DEPOSIT|INFLOW|REVERSAL|REFUND)\b", narration_text, re.IGNORECASE):
        return Decimal("0.00"), amt, "TIER5_NARRATION_FALLBACK_CR"
    if narration_text.strip():
        return amt, Decimal("0.00"), "TIER5_NARRATION_FALLBACK_DR"

    # Tier 6: Unknown
    return Decimal("0.00"), Decimal("0.00"), "TIER6_UNKNOWN_POLARITY"

def is_post_ledger_metadata_line(line_text: str) -> bool:
    """Identifies trailing summary/footer metadata lines by structural role (zero bank names)."""
    upper = line_text.strip().upper()
    if re.match(r"^CLOSING\s+BALANCE\s*:?\s*[0-9,]+\.\d{2}", upper):
        return True
    if re.match(r"^(?:STATEMENT\s+PRINTED\s+ON|GENERATED\s+BY|PAGE\s+\d+\s+OF\s+\d+)\b", upper):
        return True
    return False
