"""Command-line entry point for IFFIE forensic statement audits."""
from __future__ import annotations

import argparse
import json

from iffie.report_exporter import run_forensic_audit

def main() -> None:
    parser = argparse.ArgumentParser(description="Run an IFFIE forensic audit on any statement file.")
    parser.add_argument("statement", help="Path to CSV, Excel, PDF, image, or pure-text statement.")
    parser.add_argument("--registry", default=r"rules\cbn_rules_registry.json", help="Path to approval-gated CBN JSON registry.")
    parser.add_argument("--output-dir", default="evidence", help="Directory for SHA-256 anchored JSON & Markdown reports.")
    parser.add_argument("--bank", default="UNSPECIFIED", help="Optional bank label for CTL metadata.")
    args = parser.parse_args()

    from iffie.litigation_pack import build_litigation_pack_files
    json_path, md_path, bundle = run_forensic_audit(
        statement_path=args.statement,
        registry_path=args.registry,
        output_dir=args.output_dir,
        source_bank=args.bank,
    )
    pdf_path, html_path, risk = build_litigation_pack_files(bundle, output_dir=args.output_dir)
    print(json.dumps({"summary_counts": bundle["summary_counts"], "forensic_risk_summary": risk}, indent=2))
    print(f"JSON Evidence Pack : {json_path}")
    print(f"Markdown Report    : {md_path}")
    print(f"Court-Ready PDF    : {pdf_path}")
    print(f"Printable Brief    : {html_path}")

if __name__ == "__main__":
    main()