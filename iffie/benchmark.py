"""IFFIE v1.0 Regression & Accuracy Benchmark Harness.

Measures objective extraction accuracy, running-balance continuity accuracy,
and regulatory/forensic detection accuracy across multi-format ground-truth
cases without hardcoded bank templates or unapproved tariffs.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile

from iffie.report_exporter import run_forensic_audit

@dataclass(frozen=True)
class BenchmarkCaseResult:
    case_id: str
    doc_tier: str
    expected_tx_count: int
    actual_tx_count: int
    tx_extraction_accuracy_pct: float
    expected_balance_breaks: int
    actual_balance_breaks: int
    balance_detection_exact: bool
    expected_excess_charges: int
    actual_excess_charges: int
    expected_duplicates: int
    actual_duplicates: int
    passed: bool

def run_v1_regression_benchmark() -> dict[str, object]:
    """Executes deterministic multi-format accuracy cases and returns a scored report."""
    cases: list[BenchmarkCaseResult] = []

    approved_cbn = [
        {
            "rule_id": "CBN-SMS-2020-001",
            "circular_number": "FPR/DIR/GEN/CIR/07/042",
            "charge_category": "SMS ALERT CHARGE",
            "effective_from": "2020-01-01",
            "effective_to": None,
            "max_fee_ngn": "4.00",
            "source_citation": "CBN Guide to Charges (Jan 2020), Sec. 10.6",
            "approval_status": "APPROVED",
        }
    ]

    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        reg_fp = t / "cbn_reg.json"
        reg_fp.write_text(json.dumps(approved_cbn), encoding="utf-8")

        # Case 1: Structured CSV with swapped Debit/Credit columns + 1 balance break + 1 CBN overcharge
        c1_fp = t / "case1_swapped.csv"
        c1_fp.write_text(
            "\n".join([
                "Statement Header Line",
                "Txn Date,Value Date,Particulars,Reference,Credit,Debit,Running Balance",
                "2026-12-01,2026-12-01,OPENING BALANCE,OPEN1,0.00,0.00,100000.00",
                "2026-12-02,2026-12-02,SMS ALERT CHARGE,REF1,10.00,0.00,99990.00",
                "2026-12-03,2026-12-03,CUSTOMER INFLOW,REF2,0.00,25000.00,124990.00",
                "2026-12-04,2026-12-04,UNEXPLAINED DEBIT DROP,REF3,500.00,0.00,124000.00",
            ]) + "\n",
            encoding="utf-8",
        )
        _, _, b1 = run_forensic_audit(c1_fp, registry_path=reg_fp, output_dir=t / "out1", source_bank="BENCH BANK A")
        s1 = b1["summary_counts"]
        cases.append(
            BenchmarkCaseResult(
                case_id="CASE-01-SWAPPED-CSV",
                doc_tier="STRUCTURED",
                expected_tx_count=4,
                actual_tx_count=int(s1["ctl_transactions"]),
                tx_extraction_accuracy_pct=100.0 if int(s1["ctl_transactions"]) == 4 else 0.0,
                expected_balance_breaks=1,
                actual_balance_breaks=int(s1["balance_breaks"]),
                balance_detection_exact=int(s1["balance_breaks"]) == 1,
                expected_excess_charges=1,
                actual_excess_charges=int(s1["cbn_excess_charge_candidates"]),
                expected_duplicates=0,
                actual_duplicates=int(s1["duplicate_debit_candidates"]),
                passed=(
                    int(s1["ctl_transactions"]) == 4
                    and int(s1["balance_breaks"]) == 1
                    and int(s1["cbn_excess_charge_candidates"]) == 1
                ),
            )
        )

        # Case 2: Unstructured Pure-Text statement + 1 duplicate debit + 2 CBN overcharges
        c2_fp = t / "case2_pure_text.txt"
        c2_fp.write_text(
            "\n".join([
                "01/12/2026",
                "OPENING DEPOSIT",
                "CR NGN 50,000.00",
                "BAL NGN 50,000.00",
                "",
                "05/12/2026",
                "SMS ALERT CHARGE",
                "REF DUP01",
                "DR NGN 10.00",
                "BAL NGN 49,990.00",
                "",
                "05/12/2026",
                "SMS ALERT CHARGE",
                "REF DUP01",
                "DR NGN 10.00",
                "BAL NGN 49,980.00",
            ]) + "\n",
            encoding="utf-8",
        )
        _, _, b2 = run_forensic_audit(c2_fp, registry_path=reg_fp, output_dir=t / "out2", source_bank="BENCH BANK B")
        s2 = b2["summary_counts"]
        cases.append(
            BenchmarkCaseResult(
                case_id="CASE-02-PURE-TEXT",
                doc_tier="UNSTRUCTURED",
                expected_tx_count=3,
                actual_tx_count=int(s2["ctl_transactions"]),
                tx_extraction_accuracy_pct=100.0 if int(s2["ctl_transactions"]) == 3 else 0.0,
                expected_balance_breaks=0,
                actual_balance_breaks=int(s2["balance_breaks"]),
                balance_detection_exact=int(s2["balance_breaks"]) == 0,
                expected_excess_charges=2,
                actual_excess_charges=int(s2["cbn_excess_charge_candidates"]),
                expected_duplicates=1,
                actual_duplicates=int(s2["duplicate_debit_candidates"]),
                passed=(
                    int(s2["ctl_transactions"]) == 3
                    and int(s2["balance_breaks"]) == 0
                    and int(s2["cbn_excess_charge_candidates"]) == 2
                    and int(s2["duplicate_debit_candidates"]) == 1
                ),
            )
        )

    total_cases = len(cases)
    passed_cases = sum(1 for c in cases if c.passed)
    overall_acc = round((passed_cases / total_cases) * 100.0, 2) if total_cases else 0.0
    return {
        "benchmark_version": "IFFIE-v1.0-BASELINE",
        "executed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_cases": total_cases,
        "passed_cases": passed_cases,
        "overall_benchmark_accuracy_pct": overall_acc,
        "cases": [asdict(c) for c in cases],
    }

def main() -> None:
    print(json.dumps(run_v1_regression_benchmark(), indent=2))

if __name__ == "__main__":
    main()