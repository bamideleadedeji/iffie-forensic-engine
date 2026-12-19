"""Stage 1 of downstream forensics: deterministic running-balance reconciliation."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from iffie.ingestion_pipeline import CanonicalRecord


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


def check_balance_breaks(records: list[CanonicalRecord]) -> list[ForensicFinding]:
    """Flags only verified running-balance arithmetic mismatches from CTL records."""
    findings: list[ForensicFinding] = []
    for rec in records:
        if rec.balance_check.startswith("MISMATCH("):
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