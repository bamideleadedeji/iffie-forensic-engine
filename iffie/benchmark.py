"""IFFIE v2.0 Empirical Real-Statement Corpus Benchmark & Release Tracker.

Zero synthetic fixtures and zero simulated data. Evaluates real bank statements
placed by the investigator inside corpus/ (or a custom directory) paired with
optional ground-truth manifest entries (corpus/manifest.json), appends each run
to evidence/benchmark_history.jsonl, and compares accuracy across releases.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile

from iffie.report_exporter import run_forensic_audit

SUPPORTED_EXTS = {".csv", ".tsv", ".xlsx", ".xls", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".txt"}

def init_corpus_workspace(corpus_dir: str | Path = "corpus") -> Path:
    """Initializes corpus/ with a blank manifest schema (never synthetic statements)."""
    c_path = Path(corpus_dir)
    c_path.mkdir(parents=True, exist_ok=True)
    tmpl = c_path / "manifest.schema.json"
    schema_doc = {
        "_instructions": (
            "Place real anonymized bank statements (CSV, Excel, PDF, Image, TXT) in corpus/. "
            "Optionally create corpus/manifest.json mapping exact filename -> expected ground-truth counts."
        ),
        "example_filename_key": {
            "source_bank": "INSTITUTION_LABEL",
            "ctl_transactions": 0,
            "balance_breaks": 0,
            "cbn_excess_charge_candidates": 0,
            "duplicate_debit_candidates": 0,
        },
    }
    tmpl.write_text(json.dumps(schema_doc, indent=2) + "\n", encoding="utf-8")
    return tmpl

def _load_previous_accuracy(history_path: Path) -> float | None:
    if not history_path.exists():
        return None
    lines = [ln.strip() for ln in history_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    for raw in reversed(lines):
        rec = json.loads(raw)
        if rec.get("manifest_accuracy_pct") is not None:
            return float(rec["manifest_accuracy_pct"])
    return None

def evaluate_real_statement_corpus(
    corpus_dir: str | Path = "corpus",
    registry_path: str | Path = r"rules\cbn_rules_registry.json",
    release_tag: str = "v2.0.0-dev",
    history_path: str | Path | None = r"evidence\benchmark_history.jsonl",
) -> dict[str, object]:
    """Audits every real statement in corpus_dir, computes empirical accuracy, and logs release history."""
    c_path = Path(corpus_dir)
    if not c_path.exists():
        return {
            "benchmark_mode": "EMPIRICAL_REAL_CORPUS_ONLY",
            "release_tag": release_tag,
            "status": "NO_CORPUS_DIRECTORY",
            "corpus_dir": str(c_path),
            "statements_evaluated": 0,
            "message": "Run `python -m iffie.benchmark --init-corpus` and place real anonymized statements in corpus/.",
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
            "release_tag": release_tag,
            "status": "EMPTY_CORPUS",
            "corpus_dir": str(c_path),
            "statements_evaluated": 0,
            "message": "No real statement files found in corpus/. Add CSV, Excel, PDF, image, or TXT statements.",
        }

    evaluated: list[dict[str, object]] = []
    manifest_matches = 0
    manifest_checked = 0
    integrity_scores: list[float] = []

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
            score_val = float(integ["integrity_score_pct"])
            integrity_scores.append(score_val)

            row: dict[str, object] = {
                "file": stmt_fp.name,
                "source_sha256": bundle["document_profile"]["source_sha256"],
                "doc_class": bundle["document_profile"]["doc_class"],
                "ctl_transactions": sc["ctl_transactions"],
                "balance_breaks": sc["balance_breaks"],
                "cbn_excess_charge_candidates": sc["cbn_excess_charge_candidates"],
                "duplicate_debit_candidates": sc["duplicate_debit_candidates"],
                "integrity_score_pct": score_val,
                "integrity_verdict": integ["integrity_verdict"],
            }
            if stmt_fp.name in manifest:
                manifest_checked += 1
                exp = manifest[stmt_fp.name]
                matched = all(sc.get(k) == v for k, v in exp.items() if k in sc)
                row["manifest_verified"] = matched
                if matched:
                    manifest_matches += 1
            evaluated.append(row)

    acc_pct = round((manifest_matches / manifest_checked) * 100.0, 2) if manifest_checked > 0 else None
    mean_integrity = round(sum(integrity_scores) / len(integrity_scores), 2) if integrity_scores else 0.0

    regression_status = "BASELINE_RECORDED"
    prev_acc: float | None = None
    if history_path is not None:
        h_path = Path(history_path)
        prev_acc = _load_previous_accuracy(h_path)
        if prev_acc is not None and acc_pct is not None:
            regression_status = "REGRESSION_DETECTED" if acc_pct < prev_acc else "IMPROVED_OR_STABLE"

    report: dict[str, object] = {
        "benchmark_mode": "EMPIRICAL_REAL_CORPUS_ONLY",
        "release_tag": release_tag,
        "executed_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "corpus_dir": str(c_path),
        "statements_evaluated": len(evaluated),
        "mean_statement_integrity_pct": mean_integrity,
        "manifest_cases_checked": manifest_checked,
        "manifest_accuracy_pct": acc_pct,
        "previous_release_accuracy_pct": prev_acc,
        "regression_status": regression_status,
        "results": evaluated,
    }

    if history_path is not None:
        h_path = Path(history_path)
        h_path.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(
            json.dumps(report, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        history_entry = {**report, "benchmark_sha256": digest}
        with open(h_path, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(history_entry, sort_keys=True) + "\n")

    return report

def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Evaluate IFFIE against a real statement corpus (zero synthetic files).")
    parser.add_argument("--corpus-dir", default="corpus")
    parser.add_argument("--registry", default=r"rules\cbn_rules_registry.json")
    parser.add_argument("--release-tag", default="v2.0.0-dev")
    parser.add_argument("--history", default=r"evidence\benchmark_history.jsonl")
    parser.add_argument("--init-corpus", action="store_true", help="Create corpus/ directory with manifest.schema.json")
    args = parser.parse_args()
    if args.init_corpus:
        schema_p = init_corpus_workspace(args.corpus_dir)
        print(f"Initialized empirical corpus workspace: {schema_p}")
        return
    print(json.dumps(
        evaluate_real_statement_corpus(
            corpus_dir=args.corpus_dir,
            registry_path=args.registry,
            release_tag=args.release_tag,
            history_path=args.history,
        ),
        indent=2,
    ))

if __name__ == "__main__":
    main()