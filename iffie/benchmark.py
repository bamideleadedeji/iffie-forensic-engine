"""IFFIE v1.1.0 Permanent Regression Corpus & Accuracy Benchmark Suite.

Evaluates extraction accuracy, running-balance verification accuracy, duplicate
precision, tiered CBN rule validation accuracy, and corrupted-file resilience
across permanent fixtures in tests/fixtures/.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile

from iffie.report_exporter import run_forensic_audit

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "tests" / "fixtures"

@dataclass(frozen=True)
class BenchmarkCaseResult:
    case_id: str
    fixture_file: str
    doc_class: str
    expected_tx_count: int
    actual_tx_count: int
    expected_balance_breaks: int
    actual_balance_breaks: int
    expected_excess_charges: int
    actual_excess_charges: int
    expected_duplicates: int
    actual_duplicates: int
    integrity_verdict: str
    passed: bool

def run_v1_regression_benchmark() -> dict[str, object]:
    """Runs all permanent corpus fixtures and returns measured accuracy metrics."""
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
        },
        {
            "rule_id": "CBN-NIP-TIER1",
            "circular_number": "FPR/DIR/GEN/CIR/07/042",
            "charge_category": "NIP TRANSFER FEE",
            "effective_from": "2020-01-01",
            "effective_to": None,
            "max_fee_ngn": "10.00",
            "min_underlying_ngn": "0.01",
            "max_underlying_ngn": "5000.00",
            "source_citation": "CBN Guide to Charges Sec 10.4 Tier 1 (<= NGN 5,000)",
            "approval_status": "APPROVED",
        },
    ]

    specs = [
        ("CASE-01-SWAPPED-CSV", "01_swapped_columns_csv.csv", 4, 1, 1, 0, "REQUIRES_MANUAL_REVIEW"),
        ("CASE-02-PURE-TEXT-DUP", "02_pure_text_duplicate.txt", 3, 0, 2, 1, "VERIFIED_HIGH_INTEGRITY"),
        ("CASE-03-TIERED-NIP", "03_tiered_nip_fee.txt", 3, 0, 1, 0, "VERIFIED_HIGH_INTEGRITY"),
        ("CASE-04-CORRUPTED-GRACEFUL", "04_corrupted_unreadable.txt", 0, 0, 0, 0, "REQUIRES_MANUAL_REVIEW"),
    ]

    results: list[BenchmarkCaseResult] = []
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        reg_fp = t / "bench_cbn.json"
        reg_fp.write_text(json.dumps(approved_cbn), encoding="utf-8")

        for idx, (cid, fname, exp_tx, exp_bal, exp_exc, exp_dup, exp_verdict) in enumerate(specs, start=1):
            _, _, bundle = run_forensic_audit(
                statement_path=FIXTURES_DIR / fname,
                registry_path=reg_fp,
                output_dir=t / f"out_{idx}",
                source_bank="BENCHMARK BANK",
            )
            sc = bundle["summary_counts"]
            integ = bundle["statement_integrity"]
            prof = bundle["document_profile"]

            act_tx = int(sc["ctl_transactions"])
            act_bal = int(sc["balance_breaks"])
            act_exc = int(sc["cbn_excess_charge_candidates"])
            act_dup = int(sc["duplicate_debit_candidates"])
            act_verdict = str(integ["integrity_verdict"])

            ok = (
                act_tx == exp_tx
                and act_bal == exp_bal
                and act_exc == exp_exc
                and act_dup == exp_dup
                and act_verdict == exp_verdict
            )
            results.append(
                BenchmarkCaseResult(
                    case_id=cid,
                    fixture_file=fname,
                    doc_class=str(prof["doc_class"]),
                    expected_tx_count=exp_tx,
                    actual_tx_count=act_tx,
                    expected_balance_breaks=exp_bal,
                    actual_balance_breaks=act_bal,
                    expected_excess_charges=exp_exc,
                    actual_excess_charges=act_exc,
                    expected_duplicates=exp_dup,
                    actual_duplicates=act_dup,
                    integrity_verdict=act_verdict,
                    passed=ok,
                )
            )

    total = len(results)
    passed = sum(1 for r in results if r.passed)
    return {
        "benchmark_version": "IFFIE-v1.1.0-CORPUS",
        "executed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_cases": total,
        "passed_cases": passed,
        "overall_benchmark_accuracy_pct": round((passed / total) * 100.0, 2) if total else 0.0,
        "cases": [asdict(r) for r in results],
    }

def main() -> None:
    print(json.dumps(run_v1_regression_benchmark(), indent=2))

if __name__ == "__main__":
    main()