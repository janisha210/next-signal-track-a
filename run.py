#!/usr/bin/env python3
"""
Next-Signal: Track A - Banking, NBFCs & Financial Services Research Agent
Entry Point: run.py
-----------------------------------------------------------------------
Executes the Next-Signal deterministic financial anomaly analysis pipeline:
1. Loads and audits input dataset (empty cells treated as missing, never 0).
2. Computes peer comparisons for TARGET bank (configurable via CLI or TARGET env var).
3. Evaluates growth-risk divergence, asset-quality signals, and CUSUM change-points.
4. Generates an interactive, self-contained HTML research dossier at out/report.html.
"""

import os
import sys
from pathlib import Path

# Ensure UTF-8 console output on Windows
if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

from src.analysis import (
    analyze_all_banks,
    compute_analytical_signals,
    compute_peer_comparison,
    validate_and_load_csv,
)
from src.report import generate_html_report

# Configuration defaults
DEFAULT_TARGET = "ICICI Bank"
DEFAULT_DATA_PATH = Path("data/sample.csv")
DEFAULT_OUTPUT_PATH = Path("out/report.html")


def parse_args() -> tuple[Path, str, Path]:
    """Parses optional CLI arguments for dataset path, target bank, and output path."""
    data_path = DEFAULT_DATA_PATH
    target_bank = os.environ.get("TARGET", DEFAULT_TARGET).strip()
    output_path = DEFAULT_OUTPUT_PATH

    args = sys.argv[1:]
    idx = 0
    while idx < len(args):
        arg = args[idx]
        if arg in ("--target", "-t") and idx + 1 < len(args):
            target_bank = args[idx + 1].strip()
            idx += 2
        elif arg in ("--out", "-o") and idx + 1 < len(args):
            output_path = Path(args[idx + 1])
            idx += 2
        elif not arg.startswith("-") and data_path == DEFAULT_DATA_PATH:
            data_path = Path(arg)
            idx += 1
        elif not arg.startswith("-") and target_bank == DEFAULT_TARGET:
            target_bank = arg.strip()
            idx += 1
        else:
            idx += 1

    return data_path, target_bank, output_path


def main() -> int:
    data_path, target_bank, output_path = parse_args()

    print("=" * 72)
    print("NEXT-SIGNAL: TRACK A FINANCIAL RESEARCH ENGINE (PROTOTYPE)")
    print(f"Target Institution: {target_bank}")
    print(f"Input Dataset:      {data_path.resolve()}")
    print("=" * 72)

    # 1. Check Input File Existence
    if not data_path.exists():
        print(f"\n[ERROR] Input dataset does not exist at: {data_path}")
        print("Please supply a valid CSV file with required columns.")
        return 1

    # 2. Load & Audit Data
    print("\n[1/4] Loading and auditing CSV data integrity...")
    try:
        df, audit_summary = validate_and_load_csv(data_path)
    except Exception as e:
        print(f"[ERROR] Failed loading dataset: {e}")
        return 1

    print(f"      Total records loaded:    {audit_summary['total_rows']}")
    print(f"      Institutions identified: {', '.join(audit_summary['banks_present'])}")
    print(f"      Reporting quarters:      {', '.join(audit_summary['quarters_present'])}")

    if audit_summary["warnings"]:
        print(f"      Data Integrity Alerts ({len(audit_summary['warnings'])} notice(s)):")
        for w in audit_summary["warnings"][:5]:
            print(f"        • {w}")
        if len(audit_summary["warnings"]) > 5:
            print(f"        ... and {len(audit_summary['warnings']) - 5} more.")
    else:
        print("      Data integrity check: 100% complete (zero missing cells).")

    # 3. Peer Comparison
    print(f"\n[2/4] Benchmarking '{target_bank}' against peer universe...")
    try:
        comparison = compute_peer_comparison(df, target_bank=target_bank, min_peers=2)
    except Exception as e:
        print(f"[ERROR] Peer comparison failed: {e}")
        return 1

    for q_item in comparison["quarterly_comparisons"]:
        q = q_item["quarter"]
        print(f"      Quarter: {q}")
        for kpi_name, kpi_res in q_item["kpis"].items():
            if kpi_res["status"] == "VALID":
                t_val = kpi_res["target_value"]
                p_med = kpi_res["peer_median"]
                gap = kpi_res["gap"]
                peers_n = kpi_res["valid_peer_count"]
                print(f"        - {kpi_name:<20}: Target={t_val:.2f}% | PeerMed={p_med:.2f}% ({peers_n} peers) | Gap={gap:+.2f} pp")
            else:
                print(f"        - {kpi_name:<20}: [Insufficient Data] {kpi_res['reason']}")

    # 4. Analytical Signals & Disconfirmation
    print("\n[3/4] Evaluating analytical signals and disconfirmation rules...")
    signals = compute_analytical_signals(comparison, df)

    strongest = signals["strongest_signal"]
    print(f"      Strongest Signal: {strongest['title']}")
    print(f"      Summary:          {strongest['summary']}")
    print(f"      Change Point:     {signals['change_point']['status']} - {signals['change_point']['explanation']}")
    print(f"      Evidence Rating:  {signals['evidence_strength']['label']} ({signals['evidence_strength']['score']}/{signals['evidence_strength']['max_score']})")

    # Precompute multi-bank data so HTML report supports interactive switching for all banks
    print("\n[4/4] Precomputing peer models for all banks and generating dossier...")
    all_banks_data = analyze_all_banks(df, min_peers=2)

    try:
        out_file = generate_html_report(
            target_bank=target_bank,
            df_raw=df,
            audit_summary=audit_summary,
            comparison=comparison,
            signals=signals,
            output_path=output_path,
            all_banks_data=all_banks_data,
        )
        print(f"\n" + "=" * 72)
        print("ANALYSIS COMPLETE")
        print(f"Interactive Dossier: file:///{out_file.resolve().as_posix()}")
        print(f"Tip: Switch between HDFC, ICICI, Axis, and Kotak dynamically in the report!")
        print("=" * 72)
    except Exception as e:
        print(f"[ERROR] Failed generating HTML dossier: {e}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
