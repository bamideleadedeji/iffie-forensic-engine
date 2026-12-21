"""IFFIE v2.1 Empirical Real-Statement Corpus Benchmark & 5-Phase Validation Scorecard."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile

from iffie.invariance_tester import run_document_invariance_suite
from iffie.report_exporter import run_forensic_audit

SUPPORTED_EXTS = {".csv", ".tsv", ".xlsx", ".xls", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".txt"}

def init_corpus_workspace(corpus_dir: str | Path = "corpus") -> Path:
    c_path = Path(corpus_dir)
    c_path.mkdir(parents=True, exist_ok=True)
    tmpl = c_path / "manifest.schema.json"
    schema_doc = {
        "_instructions": "Place real anonymized statements in corpus/ and optionally create corpus/manifest.json.",
        "example_filename_key": {
            "source_bank": "INSTITUTION_LABEL",
            "expected_doc_class": "STRUCTURED_TABULAR",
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
    release_tag: str = "v2.1.0-alpha",
    history_path: str | Path | None = r"evidence\benchmark_history.jsonl",
) -> dict[str, object]:
    c_path = Path(corpus_dir)
    if not c_path.exists():
        return {
            "benchmark_mode": "EMPIRICAL_REAL_CORPUS_ONLY",
            "release_tag": release_tag,
            "status": "NO_CORPUS_DIRECTORY",
            "corpus_dir": str(c_path),
            "statements_evaluated": 0,
        }

    manifest_file = c_path / "manifest.json"
    manifest: dict[str, dict[str, object]] = (
        json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.exists() else {}
    )
    files = sorted(f for f in c_path.iterdir() if f.is_file() and f.suffix.lower() in SUPPORTED_EXTS)
    if not files:
        return {
            "benchmark_mode": "EMPIRICAL_REAL_CORPUS_ONLY",
            "release_tag": release_tag,
            "status": "EMPTY_CORPUS",
            "corpus_dir": str(c_path),
            "statements_evaluated": 0,
        }

    evaluated: list[dict[str, object]] = []
    manifest_matches = 0
    manifest_checked = 0
    class_matches = 0
    class_checked = 0
    integrity_scores: list[float] = []
    invariance_rates: list[float] = []
    quality_scores: list[float] = []
    balance_rates: list[float] = []
    rule_cov_rates: list[float] = []

    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp) / "bench_evidence"
        for stmt_fp in files:
            bank_lbl = str(manifest.get(stmt_fp.name, {}).get("source_bank", "UNSPECIFIED"))
            _, _, bundle = run_forensic_audit(
                statement_path=stmt_fp,
                registry_path=registry_path,
                output_dir=out_dir,
                source_bank=bank_lbl,
            )
            inv = run_document_invariance_suite(stmt_fp, source_bank=bank_lbl)
            sc = bundle["summary_counts"]
            integ = bundle["statement_integrity"]
            conf = bundle.get("confidence_analytics", {})

            score_val = float(integ["integrity_score_pct"])
            inv_rate = float(inv["invariance_match_rate_pct"])
            integrity_scores.append(score_val)
            invariance_rates.append(inv_rate)
            quality_scores.append(float(conf.get("overall_empirical_quality_pct", 0.0)))
            balance_rates.append(float(conf.get("balance_verification_pct", 0.0)))
            rule_cov_rates.append(float(conf.get("rule_coverage_pct", 0.0)))

            det_class = str(bundle["document_profile"]["doc_class"])
            row: dict[str, object] = {
                "file": stmt_fp.name,
                "source_sha256": bundle["document_profile"]["source_sha256"],
                "doc_class": det_class,
                "ctl_transactions": sc["ctl_transactions"],
                "balance_breaks": sc["balance_breaks"],
                "cbn_excess_charge_candidates": sc["cbn_excess_charge_candidates"],
                "duplicate_debit_candidates": sc["duplicate_debit_candidates"],
                "integrity_score_pct": score_val,
                "ctl_invariance_match_rate_pct": inv_rate,
                "baseline_semantic_ctl_hash": inv["baseline_semantic_hash"],
            }
            if stmt_fp.name in manifest:
                exp = manifest[stmt_fp.name]
                if "expected_doc_class" in exp:
                    class_checked += 1
                    if det_class == str(exp["expected_doc_class"]):
                        class_matches += 1
                manifest_checked += 1
                matched = all(sc.get(k) == v for k, v in exp.items() if k in sc)
                row["manifest_verified"] = matched
                if matched:
                    manifest_matches += 1
            evaluated.append(row)

    n = max(1, len(evaluated))
    acc_pct = round((manifest_matches / manifest_checked) * 100.0, 2) if manifest_checked > 0 else None
    class_acc_pct = round((class_matches / class_checked) * 100.0, 2) if class_checked > 0 else 100.0

    scorecard = {
        "phase_1_structural_classification_accuracy_pct": class_acc_pct,
        "phase_2_mean_extraction_quality_pct": round(sum(quality_scores) / n, 2),
        "phase_2_mean_statement_integrity_pct": round(sum(integrity_scores) / n, 2),
        "phase_3_ctl_invariance_match_rate_pct": round(sum(invariance_rates) / n, 2),
        "phase_4_temporal_rule_coverage_pct": round(sum(rule_cov_rates) / n, 2),
        "phase_5_running_balance_verification_pct": round(sum(balance_rates) / n, 2),
        "phase_5_manifest_forensic_accuracy_pct": acc_pct,
    }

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
        "manifest_cases_checked": manifest_checked,
        "manifest_accuracy_pct": acc_pct,
        "previous_release_accuracy_pct": prev_acc,
        "regression_status": regression_status,
        "five_phase_validation_scorecard": scorecard,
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
    parser = argparse.ArgumentParser(description="Evaluate IFFIE against a real statement corpus (5-Phase Scorecard).")
    parser.add_argument("--corpus-dir", default="corpus")
    parser.add_argument("--registry", default=r"rules\cbn_rules_registry.json")
    parser.add_argument("--release-tag", default="v2.1.0-alpha")
    parser.add_argument("--history", default=r"evidence\benchmark_history.jsonl")
    parser.add_argument("--init-corpus", action="store_true")
    args = parser.parse_args()
    if args.init_corpus:
        print(f"Initialized empirical corpus workspace: {init_corpus_workspace(args.corpus_dir)}")
        return
    print(json.dumps(evaluate_real_statement_corpus(args.corpus_dir, args.registry, args.release_tag, args.history), indent=2))

if __name__ == "__main__":
    main()