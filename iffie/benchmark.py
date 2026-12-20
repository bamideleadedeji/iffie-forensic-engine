"""IFFIE Empirical Real-Statement Corpus Benchmark & Accuracy Evaluator.

Zero synthetic fixtures and zero simulated data. Evaluates real bank statements
placed by the investigator inside corpus/ (or a custom directory) paired with
optional ground-truth manifest entries (corpus/manifest.json).
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile

from iffie.report_exporter import run_forensic_audit

SUPPORTED_EXTS = {".csv", ".tsv", ".xlsx", ".xls", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".txt"}

def evaluate_real_statement_corpus(
    corpus_dir: str | Path = "corpus",
    registry_path: str | Path = r"rules\cbn_rules_registry.json",
) -> dict[str, object]:
    """Audits every real statement in corpus_dir and computes empirical accuracy against manifest.json if present."""
    c_path = Path(corpus_dir)
    if not c_path.exists():
        return {
            "benchmark_mode": "EMPIRICAL_REAL_CORPUS_ONLY",
            "status": "NO_CORPUS_DIRECTORY",
            "corpus_dir": str(c_path),
            "statements_evaluated": 0,
            "message": "Place real anonymized statements in corpus/ (and optional manifest.json) to measure accuracy.",
        }

    manifest_file = c_path / "manifest.json"
    manifest: dict[str, dict[str, object]] = (
        json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {}
    )

    files = sorted(
        f for f in c_path.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTS
    )
    if not files:
        return {
            "benchmark_mode": "EMPIRICAL_REAL_CORPUS_ONLY",
            "status": "EMPTY_CORPUS",
            "corpus_dir": str(c_path),
            "statements_evaluated": 0,
            "message": "No statement files found in corpus/. Add real CSV, Excel, PDF, image, or TXT statements.",
        }

    evaluated: list[dict[str, object]] = []
    manifest_matches = 0
    manifest_checked = 0

    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp) / "bench_evidence"
        for stmt_fp in files:
            _, _, bundle = run_forensic_audit(
                statement_path=stmt_fp,
                registry_path=registry_path,
                output_dir=out_dir,
                source_bank=str(manifest.get(stmt_fp.name, {}).get("source_bank", "UNSPECIFIED")),
            )
            sc = bundle["summary_counts"]
            integ = bundle["statement_integrity"]
            row: dict[str, object] = {
                "file": stmt_fp.name,
                "doc_class": bundle["document_profile"]["doc_class"],
                "ctl_transactions": sc["ctl_transactions"],
                "balance_breaks": sc["balance_breaks"],
                "cbn_excess_charge_candidates": sc["cbn_excess_charge_candidates"],
                "duplicate_debit_candidates": sc["duplicate_debit_candidates"],
                "integrity_score_pct": integ["integrity_score_pct"],
                "integrity_verdict": integ["integrity_verdict"],
            }
            if stmt_fp.name in manifest:
                manifest_checked += 1
                exp = manifest[stmt_fp.name]
                matched = all(
                    sc.get(k) == v for k, v in exp.items() if k in sc
                )
                row["manifest_verified"] = matched
                if matched:
                    manifest_matches += 1
            evaluated.append(row)

    acc_pct = round((manifest_matches / manifest_checked) * 100.0, 2) if manifest_checked > 0 else None
    return {
        "benchmark_mode": "EMPIRICAL_REAL_CORPUS_ONLY",
        "executed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "corpus_dir": str(c_path),
        "statements_evaluated": len(evaluated),
        "manifest_cases_checked": manifest_checked,
        "manifest_accuracy_pct": acc_pct,
        "results": evaluated,
    }

def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Evaluate IFFIE against a real statement corpus (zero synthetic files).")
    parser.add_argument("--corpus-dir", default="corpus")
    parser.add_argument("--registry", default=r"rules\cbn_rules_registry.json")
    args = parser.parse_args()
    print(json.dumps(evaluate_real_statement_corpus(args.corpus_dir, args.registry), indent=2))

if __name__ == "__main__":
    main()