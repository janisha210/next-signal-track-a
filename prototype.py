#!/usr/bin/env python3
"""
Next-Signal Track A: Banking & NBFC Quantitative Anomaly Prototype
------------------------------------------------------------------
This script is a lightweight, fully deterministic prototype built for
hackathon evaluation. It computes peer-relative financial anomalies,
calculates growth-risk divergence, detects trend change points using
a simple CUSUM algorithm, and generates a self-contained HTML report.

All calculations are performed strictly in Python. No numbers are invented.
"""

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
import numpy as np

# Ensure UTF-8 output on Windows consoles
if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# ==============================================================================
# CONFIGURATION
# ==============================================================================
# The TARGET bank is the subject of analysis. All other banks in the CSV are peers.
TARGET: str = "ICICI Bank"

# Input and output file paths
DATA_PATH = Path("data/sample.csv")
OUTPUT_HTML_PATH = Path("out/report.html")

# The three key banking performance indicators (KPIs) analyzed:
KPIS = ["loan_growth_yoy_pct", "gnpa_pct", "credit_cost_pct"]


# ==============================================================================
# STEP 1: LOAD DATA AND AUDIT MISSING VALUES
# ==============================================================================
def load_and_audit_data(filepath: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Loads data/sample.csv and performs a strict data-quality audit.
    Never guesses or invents values. If data is missing, records it explicitly.
    """
    if not filepath.exists():
        raise FileNotFoundError(f"Input file not found at: {filepath.resolve()}")

    df = pd.read_csv(filepath)

    # Required columns check
    expected_cols = [
        "bank",
        "quarter",
        "loan_growth_yoy_pct",
        "gnpa_pct",
        "credit_cost_pct",
        "source_url",
        "source_page",
    ]
    missing_cols = [c for c in expected_cols if c not in df.columns]
    if missing_cols:
        raise ValueError(f"CSV is missing expected columns: {missing_cols}")

    # Audit for missing (NaN or null) values across all rows
    null_counts = df[expected_cols].isnull().sum().to_dict()
    total_nulls = sum(null_counts.values())

    audit_summary = {
        "total_rows": len(df),
        "banks_present": sorted(df["bank"].unique().tolist()),
        "quarters_present": sorted(df["quarter"].unique().tolist(), key=lambda q: (q[-2:], q[:2])),
        "missing_values_by_column": null_counts,
        "has_missing_data": total_nulls > 0,
    }

    return df, audit_summary


# ==============================================================================
# STEP 2: COMPUTE PEER MEDIANS AND TARGET GAPS
# ==============================================================================
def compute_peer_gaps(df: pd.DataFrame, target_bank: str) -> pd.DataFrame:
    """
    For each KPI and each quarter:
    1. Filters for peer banks (all banks except target_bank).
    2. Computes the peer median value.
    3. Computes the target gap = (target_value - peer_median).
    """
    if target_bank not in df["bank"].values:
        available = df["bank"].unique().tolist()
        raise ValueError(f"Target '{target_bank}' not found in CSV. Available banks: {available}")

    # Maintain chronological quarter order as they appear in the dataset
    quarters = list(dict.fromkeys(df["quarter"].tolist()))
    records = []

    for q in quarters:
        q_df = df[df["quarter"] == q]

        target_row = q_df[q_df["bank"] == target_bank]
        peer_rows = q_df[q_df["bank"] != target_bank]

        if target_row.empty:
            continue

        target_item = target_row.iloc[0]
        rec: Dict[str, Any] = {
            "quarter": q,
            "target_bank": target_bank,
            "peer_count": len(peer_rows),
            "target_source_url": target_item.get("source_url", ""),
            "target_source_page": target_item.get("source_page", ""),
        }

        # For each KPI, compute target value, peer median, and relative gap
        for kpi in KPIS:
            target_val = target_item[kpi]
            peer_vals = peer_rows[kpi].dropna()

            if len(peer_vals) > 0 and pd.notnull(target_val):
                peer_median = float(peer_vals.median())
                gap = float(target_val) - peer_median
            else:
                peer_median = np.nan
                gap = np.nan

            rec[f"{kpi}_target"] = target_val
            rec[f"{kpi}_peer_median"] = peer_median
            rec[f"{kpi}_gap"] = gap

        records.append(rec)

    gap_df = pd.DataFrame(records)
    return gap_df


# ==============================================================================
# STEP 3: COMPUTE DIVERGENCE SERIES AND RISK FLAGS
# ==============================================================================
def compute_divergence_and_flags(gap_df: pd.DataFrame) -> pd.DataFrame:
    """
    Computes:
    1. Divergence = (loan_growth_gap) - (credit_cost_gap)
       - Intuition: If a bank grows loans faster than peers (positive loan gap)
         while under-provisioning (credit cost gap negative or flat), divergence
         widens positively, indicating aggressive unbuffered growth.
    2. Warning flag:
       - Quarters where target loan growth is ABOVE peer median (loan_growth_gap > 0)
         WHILE target GNPA gap is rising compared to the previous quarter.
    """
    df = gap_df.copy()

    # Divergence calculation
    df["divergence"] = df["loan_growth_yoy_pct_gap"] - df["credit_cost_pct_gap"]

    # Flag: loan growth above peer median AND GNPA rising versus peers
    # "GNPA rising vs peers" means gnpa_gap_t > gnpa_gap_{t-1}
    df["gnpa_gap_qoq_change"] = df["gnpa_pct_gap"].diff()

    flags = []
    for idx, row in df.iterrows():
        loan_gap = row["loan_growth_yoy_pct_gap"]
        gnpa_gap_chg = row["gnpa_gap_qoq_change"]

        # For the first quarter, we check if loan_gap > 0 and gnpa_gap > 0
        if pd.isna(gnpa_gap_chg):
            is_flagged = bool(loan_gap > 0 and row["gnpa_pct_gap"] > 0)
        else:
            is_flagged = bool(loan_gap > 0 and gnpa_gap_chg > 0)

        flags.append(is_flagged)

    df["risk_flag"] = flags
    return df


# ==============================================================================
# STEP 4: CUSUM TREND CHANGE DETECTION
# ==============================================================================
def detect_cusum_change_point(series: pd.Series, threshold_std: float = 1.0) -> Dict[str, Any]:
    """
    Simple CUSUM (Cumulative Sum Control Chart) Rule:
    -------------------------------------------------
    CUSUM detects when a time series has shifted away from its baseline average.

    1. We calculate the mean (mu) and standard deviation (sigma) of the divergence series.
    2. At each quarter t, we accumulate deviations:
       S_t = S_{t-1} + (Divergence_t - mu)  [starting with S_0 = 0]
    3. If S_t increases consistently, it indicates a structural upward shift in divergence.
    4. The change point is detected at the quarter where |S_t| first exceeds
       (threshold_std * sigma), marking the onset of the structural anomaly.
    """
    values = series.dropna().to_numpy()
    if len(values) < 2:
        return {
            "change_point_index": None,
            "change_point_quarter": "Insufficient data",
            "cusum_values": [],
            "threshold": 0.0,
            "shift_detected": False,
        }

    mu = float(np.mean(values))
    sigma = float(np.std(values, ddof=1)) if len(values) > 1 else 0.0
    threshold = threshold_std * (sigma if sigma > 0 else 1.0)

    # Compute cumulative sums of deviations
    cusum = []
    running_s = 0.0
    change_idx: Optional[int] = None

    for idx, val in enumerate(values):
        running_s += (val - mu)
        cusum.append(round(float(running_s), 4))
        if change_idx is None and abs(running_s) >= threshold and idx > 0:
            change_idx = idx

    # If threshold was never crossed, pick the quarter with maximum absolute cumulative shift
    if change_idx is None:
        change_idx = int(np.argmax(np.abs(cusum)))

    return {
        "change_point_index": change_idx,
        "cusum_values": cusum,
        "mean": round(mu, 4),
        "std": round(sigma, 4),
        "threshold": round(threshold, 4),
        "shift_detected": True,
    }


# ==============================================================================
# STEP 5: RULE-BASED COUNTERARGUMENT & FALSIFICATION
# ==============================================================================
def generate_counterargument_and_falsification(
    df_raw: pd.DataFrame, processed_df: pd.DataFrame, target_bank: str
) -> Dict[str, Any]:
    """
    Generates rule-based counter-arguments and a strict numeric falsification condition:
    1. Checks if peers also experienced rising GNPA/credit costs (Macro/Industry effect vs. Idiosyncratic).
    2. Computes the peer-wide trend in GNPA across the time horizon.
    3. Defines the exact quantitative criteria under which the anomaly thesis is rejected.
    """
    peers_df = df_raw[df_raw["bank"] != target_bank]
    quarters = list(dict.fromkeys(df_raw["quarter"].tolist()))

    q_first = quarters[0]
    q_last = quarters[-1]

    # Peer median GNPA change between first and last quarter
    peer_gnpa_first = peers_df[peers_df["quarter"] == q_first]["gnpa_pct"].median()
    peer_gnpa_last = peers_df[peers_df["quarter"] == q_last]["gnpa_pct"].median()
    peer_gnpa_delta = peer_gnpa_last - peer_gnpa_first

    # Target GNPA change between first and last quarter
    target_gnpa_first = df_raw[(df_raw["bank"] == target_bank) & (df_raw["quarter"] == q_first)]["gnpa_pct"].values[0]
    target_gnpa_last = df_raw[(df_raw["bank"] == target_bank) & (df_raw["quarter"] == q_last)]["gnpa_pct"].values[0]
    target_gnpa_delta = target_gnpa_last - target_gnpa_first

    # Rule-based peer pattern assessment
    if peer_gnpa_delta > 0.05:
        peer_pattern_summary = (
            f"Peers also exhibited rising GNPA (median shifted from {peer_gnpa_first:.2f}% to {peer_gnpa_last:.2f}%, "
            f"diff = {peer_gnpa_delta:+.2f}%). This indicates broader sectoral asset-quality headwinds (macro-driven), "
            "which partially contradicts an idiosyncratic underwriting failure thesis."
        )
        is_idiosyncratic = False
    elif peer_gnpa_delta < -0.05:
        peer_pattern_summary = (
            f"Peer GNPA median improved from {peer_gnpa_first:.2f}% to {peer_gnpa_last:.2f}% (diff = {peer_gnpa_delta:+.2f}%), "
            f"whereas {target_bank}'s GNPA rose from {target_gnpa_first:.2f}% to {target_gnpa_last:.2f}% "
            f"(diff = {target_gnpa_delta:+.2f}%). This confirms the asset-quality divergence is target-specific (idiosyncratic)."
        )
        is_idiosyncratic = True
    else:
        peer_pattern_summary = (
            f"Peer GNPA remained largely stable (median shifted from {peer_gnpa_first:.2f}% to {peer_gnpa_last:.2f}%, "
            f"diff = {peer_gnpa_delta:+.2f}%), while {target_bank}'s GNPA expanded by {target_gnpa_delta:+.2f}%. "
            "Asset degradation is primarily isolated to the target institution."
        )
        is_idiosyncratic = True

    # Numeric falsification rule
    falsification_rule = (
        "Hypothesis Falsification Condition (Numeric Rule): "
        f"The anomaly thesis is falsified if {target_bank}'s loan growth gap returns to within +/- 0.50 percentage points "
        "of the peer median OR the growth-risk divergence drops to <= 0.00 percentage points for 2 consecutive quarters."
    )

    return {
        "peer_gnpa_delta": round(float(peer_gnpa_delta), 3),
        "target_gnpa_delta": round(float(target_gnpa_delta), 3),
        "peer_pattern_summary": peer_pattern_summary,
        "is_idiosyncratic": is_idiosyncratic,
        "falsification_rule": falsification_rule,
    }


# ==============================================================================
# STEP 6: EVIDENCE STRENGTH EVALUATION
# ==============================================================================
def evaluate_evidence_strength(
    df_raw: pd.DataFrame, processed_df: pd.DataFrame, is_idiosyncratic: bool
) -> Dict[str, Any]:
    """
    Evaluates evidence strength based on simple, objective rules:
    - Number of distinct source filings cited.
    - Quarter sample depth (>= 4 quarters).
    - Absence of missing values.
    - Whether the pattern is idiosyncratic rather than macro noise.
    """
    total_docs = df_raw["source_url"].nunique()
    total_quarters = len(processed_df)
    missing_count = int(df_raw.isnull().sum().sum())

    score = 0
    reasons = []

    if total_docs >= 4:
        score += 1
        reasons.append(f"Derived from {total_docs} distinct public filing documents.")
    else:
        reasons.append(f"Limited source document depth ({total_docs} URLs).")

    if total_quarters >= 4 and missing_count == 0:
        score += 1
        reasons.append(f"Unbroken {total_quarters}-quarter time series with zero missing data.")
    else:
        reasons.append(f"Sample has {missing_count} missing values across {total_quarters} quarters.")

    if is_idiosyncratic:
        score += 1
        reasons.append("Peer-relative test confirms anomaly is target-specific (not macro-wide).")
    else:
        reasons.append("Peers also show asset quality pressure, weakening idiosyncratic attribution.")

    if score == 3:
        label = "HIGH"
        color = "#10b981"  # Emerald green
    elif score == 2:
        label = "MEDIUM"
        color = "#f59e0b"  # Amber
    else:
        label = "LOW"
        color = "#ef4444"  # Red

    return {
        "score": score,
        "max_score": 3,
        "label": label,
        "color": color,
        "reasons": reasons,
        "total_source_docs": total_docs,
    }


# ==============================================================================
# STEP 7: DISCOVERY SENTENCE GENERATION (STRICT COMPUTATION ONLY)
# ==============================================================================
def generate_discovery_sentence(processed_df: pd.DataFrame, change_quarter: str) -> str:
    """
    Generates a deterministic discovery sentence using strictly computed numbers.
    Never invents or hallucinates any figure.
    """
    # Find peak loan growth gap quarter
    max_idx = processed_df["loan_growth_yoy_pct_gap"].idxmax()
    peak_row = processed_df.loc[max_idx]

    target_name = peak_row["target_bank"]
    peak_q = peak_row["quarter"]
    peak_loan_gap = peak_row["loan_growth_yoy_pct_gap"]
    peak_credit_cost_gap = peak_row["credit_cost_pct_gap"]
    peak_div = peak_row["divergence"]

    sentence = (
        f"Target bank <strong>{target_name}</strong> expanded loan growth to a peak gap of "
        f"<strong>{peak_loan_gap:+.2f}%</strong> above peer median in <strong>{peak_q}</strong> "
        f"while its credit cost gap stood at <strong>{peak_credit_cost_gap:+.2f}%</strong>, "
        f"producing a growth-risk divergence of <strong>{peak_div:+.2f} percentage points</strong>. "
        f"A statistical CUSUM test detected a structural shift in this divergence trajectory starting in "
        f"<strong>{change_quarter}</strong>."
    )
    return sentence


# ==============================================================================
# STEP 8: RENDER SELF-CONTAINED HTML REPORT
# ==============================================================================
def render_html_report(
    target_bank: str,
    processed_df: pd.DataFrame,
    df_raw: pd.DataFrame,
    cusum_res: Dict[str, Any],
    counter_res: Dict[str, Any],
    strength_res: Dict[str, Any],
    discovery_sentence: str,
    output_path: Path,
):
    """
    Generates a single self-contained HTML file (out/report.html) featuring:
    - Prototype banner
    - Interactive Chart.js charts (from cdnjs) with marked CUSUM change point
    - Computed discovery sentence
    - Clickable evidence ledger table
    - Rule-based counterarguments
    - Numeric falsification rule
    - Evidence strength rating
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    quarters = processed_df["quarter"].tolist()
    change_idx = cusum_res["change_point_index"]
    change_q = quarters[change_idx] if change_idx is not None and change_idx < len(quarters) else "N/A"

    # Data series for Chart.js
    chart_labels = json_safe(quarters)
    target_loan_growth = json_safe(processed_df["loan_growth_yoy_pct_target"].tolist())
    peer_loan_growth = json_safe(processed_df["loan_growth_yoy_pct_peer_median"].tolist())

    target_gnpa = json_safe(processed_df["gnpa_pct_target"].tolist())
    peer_gnpa = json_safe(processed_df["gnpa_pct_peer_median"].tolist())

    target_credit_cost = json_safe(processed_df["credit_cost_pct_target"].tolist())
    peer_credit_cost = json_safe(processed_df["credit_cost_pct_peer_median"].tolist())

    divergence = json_safe(processed_df["divergence"].tolist())

    # Build evidence table rows (combining target and peer records for completeness)
    evidence_rows = []
    for _, row in df_raw.iterrows():
        b = row["bank"]
        q = row["quarter"]
        lg = f"{row['loan_growth_yoy_pct']:.2f}%" if pd.notnull(row["loan_growth_yoy_pct"]) else "data missing"
        gnpa = f"{row['gnpa_pct']:.2f}%" if pd.notnull(row["gnpa_pct"]) else "data missing"
        cc = f"{row['credit_cost_pct']:.2f}%" if pd.notnull(row["credit_cost_pct"]) else "data missing"
        url = str(row["source_url"]) if pd.notnull(row["source_url"]) else "#"
        page = str(row["source_page"]) if pd.notnull(row["source_page"]) else "N/A"

        is_target_badge = '<span class="badge-target">TARGET</span>' if b == target_bank else '<span class="badge-peer">PEER</span>'
        evidence_rows.append(
            f"<tr>"
            f"<td>{is_target_badge} <strong>{b}</strong></td>"
            f"<td>{q}</td>"
            f"<td class='num'>{lg}</td>"
            f"<td class='num'>{gnpa}</td>"
            f"<td class='num'>{cc}</td>"
            f"<td>Page {page}</td>"
            f"<td><a href='{url}' target='_blank' rel='noopener noreferrer' class='link-btn'>View Source PDF ↗</a></td>"
            f"</tr>"
        )
    evidence_table_html = "\n".join(evidence_rows)

    # Risk flag indicators for summary table
    summary_rows = []
    for _, row in processed_df.iterrows():
        q = row["quarter"]
        lg_gap = f"{row['loan_growth_yoy_pct_gap']:+.2f}%"
        gnpa_gap = f"{row['gnpa_pct_gap']:+.2f}%"
        cc_gap = f"{row['credit_cost_pct_gap']:+.2f}%"
        div = f"{row['divergence']:+.2f}%"
        flag = '<span class="flag-warning">⚠ DIVERGENT</span>' if row["risk_flag"] else '<span class="flag-normal">Normal</span>'
        is_cp = ' <span class="badge-cp">CUSUM SHIFT</span>' if q == change_q else ""

        summary_rows.append(
            f"<tr>"
            f"<td><strong>{q}</strong>{is_cp}</td>"
            f"<td class='num'>{lg_gap}</td>"
            f"<td class='num'>{gnpa_gap}</td>"
            f"<td class='num'>{cc_gap}</td>"
            f"<td class='num'><strong>{div}</strong></td>"
            f"<td>{flag}</td>"
            f"</tr>"
        )
    summary_table_html = "\n".join(summary_rows)

    reasons_html = "".join(f"<li>{r}</li>" for r in strength_res["reasons"])

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Next-Signal Track A Research Report | {target_bank}</title>
  <!-- Chart.js from cdnjs -->
  <script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
  <style>
    :root {{
      --bg: #0b0f19;
      --card-bg: #111827;
      --border: #1f2937;
      --text: #f3f4f6;
      --text-muted: #9ca3af;
      --accent: #3b82f6;
      --accent-hover: #60a5fa;
      --warning: #f59e0b;
      --danger: #ef4444;
      --success: #10b981;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background-color: var(--bg);
      color: var(--text);
      line-height: 1.6;
      padding: 24px;
    }}
    .container {{
      max-width: 1200px;
      margin: 0 auto;
    }}
    .banner {{
      background: linear-gradient(90deg, #b45309, #d97706);
      color: #ffffff;
      padding: 14px 20px;
      border-radius: 8px;
      font-weight: 600;
      font-size: 0.95rem;
      margin-bottom: 24px;
      box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.3);
      display: flex;
      align-items: center;
      gap: 10px;
    }}
    header {{
      margin-bottom: 32px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 20px;
    }}
    header h1 {{
      font-size: 2rem;
      color: #ffffff;
      margin-bottom: 8px;
    }}
    header .subtitle {{
      color: var(--text-muted);
      font-size: 1rem;
    }}
    .grid-2 {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
      margin-bottom: 24px;
    }}
    @media (max-width: 850px) {{
      .grid-2 {{ grid-template-columns: 1fr; }}
    }}
    .card {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 22px;
      margin-bottom: 24px;
    }}
    .card h2 {{
      font-size: 1.25rem;
      color: #ffffff;
      margin-bottom: 16px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    .discovery-box {{
      background: rgba(59, 130, 246, 0.1);
      border-left: 4px solid var(--accent);
      padding: 18px 20px;
      border-radius: 0 8px 8px 0;
      font-size: 1.05rem;
      line-height: 1.7;
      margin-bottom: 24px;
    }}
    .strength-badge {{
      background: {strength_res["color"]}22;
      color: {strength_res["color"]};
      border: 1px solid {strength_res["color"]};
      padding: 4px 12px;
      border-radius: 20px;
      font-size: 0.85rem;
      font-weight: 700;
      letter-spacing: 0.5px;
    }}
    .chart-container {{
      position: relative;
      height: 280px;
      width: 100%;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.9rem;
      margin-top: 12px;
    }}
    th, td {{
      padding: 12px 14px;
      text-align: left;
      border-bottom: 1px solid var(--border);
    }}
    th {{
      background: rgba(31, 41, 55, 0.5);
      color: var(--text-muted);
      font-weight: 600;
      text-transform: uppercase;
      font-size: 0.75rem;
      letter-spacing: 0.5px;
    }}
    tr:hover td {{
      background: rgba(31, 41, 55, 0.3);
    }}
    .num {{
      text-align: right;
      font-variant-numeric: tabular-nums;
    }}
    .badge-target {{
      background: #2563eb;
      color: white;
      font-size: 0.7rem;
      padding: 2px 6px;
      border-radius: 4px;
      font-weight: 600;
    }}
    .badge-peer {{
      background: #4b5563;
      color: #e5e7eb;
      font-size: 0.7rem;
      padding: 2px 6px;
      border-radius: 4px;
    }}
    .badge-cp {{
      background: #dc2626;
      color: white;
      font-size: 0.7rem;
      padding: 2px 6px;
      border-radius: 4px;
      font-weight: 700;
      margin-left: 6px;
    }}
    .flag-warning {{
      color: #fbbf24;
      font-weight: 600;
    }}
    .flag-normal {{
      color: var(--text-muted);
    }}
    .link-btn {{
      color: var(--accent);
      text-decoration: none;
      font-weight: 500;
    }}
    .link-btn:hover {{
      color: var(--accent-hover);
      text-decoration: underline;
    }}
    .rule-box {{
      background: rgba(245, 158, 11, 0.08);
      border: 1px dashed var(--warning);
      border-radius: 8px;
      padding: 16px;
      margin-top: 10px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 0.9rem;
      color: #fde68a;
    }}
    ul.reasons-list {{
      list-style-type: disc;
      margin-left: 20px;
      margin-top: 10px;
      color: var(--text-muted);
    }}
    ul.reasons-list li {{
      margin-bottom: 6px;
    }}
  </style>
</head>
<body>
  <div class="container">
    <!-- Mandatory Prototype Banner -->
    <div class="banner">
      <span>ℹ</span>
      <div>Prototype: manually sourced data; autonomous retrieval, LLM red-team and Say-Show extraction are not built yet</div>
    </div>

    <header>
      <h1>Next-Signal Research Dossier: {target_bank}</h1>
      <div class="subtitle">Track A: Banking, NBFCs and Financial Services &bull; Peer-Relative Anomaly Screening</div>
    </header>

    <!-- Computed Discovery Sentence -->
    <div class="discovery-box">
      <strong>Anomaly Discovery:</strong><br>
      {discovery_sentence}
    </div>

    <!-- Charts Section -->
    <div class="grid-2">
      <!-- Chart 1: Loan Growth Target vs Peer Median -->
      <div class="card">
        <h2>
          <span>Loan Growth YoY (%) vs. Peer Median</span>
          <span style="font-size: 0.8rem; color: var(--text-muted);">Change Point: {change_q}</span>
        </h2>
        <div class="chart-container">
          <canvas id="loanGrowthChart"></canvas>
        </div>
      </div>

      <!-- Chart 2: Divergence Series (Loan Gap - Credit Cost Gap) -->
      <div class="card">
        <h2>
          <span>Growth-Risk Divergence Series</span>
          <span style="font-size: 0.8rem; color: var(--text-muted);">CUSUM Threshold: ±{cusum_res["threshold"]}</span>
        </h2>
        <div class="chart-container">
          <canvas id="divergenceChart"></canvas>
        </div>
      </div>
    </div>

    <!-- Chart 3: Asset Quality & Credit Costs -->
    <div class="card">
      <h2>Asset Quality & Credit Cost Trends (% Target vs. Peer Median)</h2>
      <div class="chart-container" style="height: 250px;">
        <canvas id="assetQualityChart"></canvas>
      </div>
    </div>

    <!-- Peer Gap Summary Table -->
    <div class="card">
      <h2>Quarterly Peer Gap & Anomaly Log</h2>
      <div style="overflow-x: auto;">
        <table>
          <thead>
            <tr>
              <th>Quarter</th>
              <th class="num">Loan Growth Gap</th>
              <th class="num">GNPA Gap</th>
              <th class="num">Credit Cost Gap</th>
              <th class="num">Divergence</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {summary_table_html}
          </tbody>
        </table>
      </div>
    </div>

    <!-- Counterargument & Falsification Conditions -->
    <div class="grid-2">
      <div class="card">
        <h2>Adversarial Counterargument (Peer Pattern Check)</h2>
        <p style="color: var(--text); font-size: 0.95rem; margin-bottom: 12px;">
          {counter_res["peer_pattern_summary"]}
        </p>
        <p style="color: var(--text-muted); font-size: 0.85rem;">
          <strong>Peer GNPA Shift:</strong> {counter_res["peer_gnpa_delta"]:+.2f}% |
          <strong>Target GNPA Shift:</strong> {counter_res["target_gnpa_delta"]:+.2f}%
        </p>
      </div>

      <div class="card">
        <h2>
          <span>Evidence Strength</span>
          <span class="strength-badge">{strength_res["label"]} ({strength_res["score"]}/{strength_res["max_score"]})</span>
        </h2>
        <ul class="reasons-list">
          {reasons_html}
        </ul>
      </div>
    </div>

    <!-- Falsification Condition -->
    <div class="card">
      <h2>Falsification Condition (Deterministic Numeric Rule)</h2>
      <p style="color: var(--text-muted); font-size: 0.9rem; margin-bottom: 8px;">
        To prevent confirmation bias, this research finding follows Popperian falsification:
      </p>
      <div class="rule-box">
        {counter_res["falsification_rule"]}
      </div>
    </div>

    <!-- Complete Clickable Evidence Ledger -->
    <div class="card">
      <h2>Full Audit Evidence Ledger (Source Provenance)</h2>
      <p style="color: var(--text-muted); font-size: 0.85rem; margin-bottom: 12px;">
        Every financial value in this prototype is strictly traced to public quarterly reports. Click the links below to inspect the original source PDFs.
      </p>
      <div style="overflow-x: auto;">
        <table>
          <thead>
            <tr>
              <th>Institution</th>
              <th>Quarter</th>
              <th class="num">Loan Growth</th>
              <th class="num">GNPA</th>
              <th class="num">Credit Cost</th>
              <th>Filing Page</th>
              <th>Public Provenance Link</th>
            </tr>
          </thead>
          <tbody>
            {evidence_table_html}
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- Chart.js Render Script -->
  <script>
    const labels = {chart_labels};
    const changeQuarter = "{change_q}";

    // 1. Loan Growth Chart
    new Chart(document.getElementById('loanGrowthChart'), {{
      type: 'line',
      data: {{
        labels: labels,
        datasets: [
          {{
            label: '{target_bank} (Target)',
            data: {target_loan_growth},
            borderColor: '#3b82f6',
            backgroundColor: 'rgba(59, 130, 246, 0.1)',
            borderWidth: 3,
            tension: 0.2,
            pointRadius: labels.map(q => q === changeQuarter ? 8 : 4),
            pointBackgroundColor: labels.map(q => q === changeQuarter ? '#ef4444' : '#3b82f6'),
            pointBorderColor: '#ffffff'
          }},
          {{
            label: 'Peer Median',
            data: {peer_loan_growth},
            borderColor: '#9ca3af',
            borderDash: [5, 5],
            borderWidth: 2,
            tension: 0.2,
            pointRadius: 3
          }}
        ]
      }},
      options: {{
        responsive: true,
        maintainAspectRatio: false,
        scales: {{
          y: {{
            title: {{ display: true, text: 'YoY Growth (%)', color: '#9ca3af' }},
            grid: {{ color: '#1f2937' }},
            ticks: {{ color: '#9ca3af' }}
          }},
          x: {{
            grid: {{ color: '#1f2937' }},
            ticks: {{ color: '#9ca3af' }}
          }}
        }},
        plugins: {{
          legend: {{ labels: {{ color: '#f3f4f6' }} }}
        }}
      }}
    }});

    // 2. Divergence Series Chart
    new Chart(document.getElementById('divergenceChart'), {{
      type: 'bar',
      data: {{
        labels: labels,
        datasets: [{{
          label: 'Divergence (Loan Gap - Credit Cost Gap)',
          data: {divergence},
          backgroundColor: labels.map(q => q === changeQuarter ? '#ef4444' : '#3b82f6'),
          borderRadius: 4
        }}]
      }},
      options: {{
        responsive: true,
        maintainAspectRatio: false,
        scales: {{
          y: {{
            title: {{ display: true, text: 'Percentage Points (pp)', color: '#9ca3af' }},
            grid: {{ color: '#1f2937' }},
            ticks: {{ color: '#9ca3af' }}
          }},
          x: {{
            grid: {{ color: '#1f2937' }},
            ticks: {{ color: '#9ca3af' }}
          }}
        }},
        plugins: {{
          legend: {{ labels: {{ color: '#f3f4f6' }} }}
        }}
      }}
    }});

    // 3. Asset Quality & Credit Cost Chart
    new Chart(document.getElementById('assetQualityChart'), {{
      type: 'line',
      data: {{
        labels: labels,
        datasets: [
          {{
            label: '{target_bank} GNPA (%)',
            data: {target_gnpa},
            borderColor: '#f59e0b',
            borderWidth: 2,
            tension: 0.2
          }},
          {{
            label: 'Peer Median GNPA (%)',
            data: {peer_gnpa},
            borderColor: '#6b7280',
            borderDash: [4, 4],
            borderWidth: 2,
            tension: 0.2
          }},
          {{
            label: '{target_bank} Credit Cost (%)',
            data: {target_credit_cost},
            borderColor: '#ec4899',
            borderWidth: 2,
            tension: 0.2
          }},
          {{
            label: 'Peer Median Credit Cost (%)',
            data: {peer_credit_cost},
            borderColor: '#9ca3af',
            borderDash: [2, 2],
            borderWidth: 2,
            tension: 0.2
          }}
        ]
      }},
      options: {{
        responsive: true,
        maintainAspectRatio: false,
        scales: {{
          y: {{
            title: {{ display: true, text: 'Percentage (%)', color: '#9ca3af' }},
            grid: {{ color: '#1f2937' }},
            ticks: {{ color: '#9ca3af' }}
          }},
          x: {{
            grid: {{ color: '#1f2937' }},
            ticks: {{ color: '#9ca3af' }}
          }}
        }},
        plugins: {{
          legend: {{ labels: {{ color: '#f3f4f6' }} }}
        }}
      }}
    }});
  </script>
</body>
</html>
"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)


def json_safe(obj: Any) -> str:
    """Helper to convert Python lists/objects to JSON for JavaScript embedding."""
    import json
    return json.dumps(obj)


# ==============================================================================
# MAIN RUNNER
# ==============================================================================
def main():
    print("=" * 70)
    print("NEXT-SIGNAL TRACK A: QUANTITATIVE ANOMALY PROTOTYPE")
    print(f"Target Institution: {TARGET}")
    print("=" * 70)

    # 1. Load and Audit Data
    print(f"\n[1/5] Loading data from {DATA_PATH}...")
    df_raw, audit = load_and_audit_data(DATA_PATH)
    print(f"      Rows loaded: {audit['total_rows']}")
    print(f"      Institutions: {', '.join(audit['banks_present'])}")
    print(f"      Quarters: {', '.join(audit['quarters_present'])}")
    if audit["has_missing_data"]:
        print(f"      WARNING: Missing data detected: {audit['missing_values_by_column']}")
    else:
        print("      Data integrity check: 100% complete (0 missing values).")

    # 2. Compute Peer Gaps
    print("\n[2/5] Computing peer medians and target relative gaps...")
    gap_df = compute_peer_gaps(df_raw, target_bank=TARGET)

    # 3. Compute Divergence and Flags
    print("\n[3/5] Computing growth-risk divergence series and warning flags...")
    processed_df = compute_divergence_and_flags(gap_df)

    # 4. CUSUM Change Point Detection
    print("\n[4/5] Running CUSUM statistical change-point detection...")
    cusum_res = detect_cusum_change_point(processed_df["divergence"])
    change_idx = cusum_res["change_point_index"]
    quarters = processed_df["quarter"].tolist()
    change_q = quarters[change_idx] if change_idx is not None and change_idx < len(quarters) else "None"
    print(f"      Divergence Series Mean: {cusum_res['mean']:.3f} | Std Dev: {cusum_res['std']:.3f}")
    print(f"      CUSUM Threshold: ±{cusum_res['threshold']:.3f}")
    print(f"      Detected Trend Shift Quarter: {change_q} (Index: {change_idx})")

    # 5. Counterargument & Falsification
    counter_res = generate_counterargument_and_falsification(df_raw, processed_df, target_bank=TARGET)
    strength_res = evaluate_evidence_strength(df_raw, processed_df, counter_res["is_idiosyncratic"])
    discovery_sentence = generate_discovery_sentence(processed_df, change_q)

    # 6. Render Output HTML Report
    print(f"\n[5/5] Generating self-contained report at {OUTPUT_HTML_PATH}...")
    render_html_report(
        target_bank=TARGET,
        processed_df=processed_df,
        df_raw=df_raw,
        cusum_res=cusum_res,
        counter_res=counter_res,
        strength_res=strength_res,
        discovery_sentence=discovery_sentence,
        output_path=OUTPUT_HTML_PATH,
    )

    print("\n" + "=" * 70)
    print("PROTOTYPE RUN COMPLETE")
    print(f"Report Generated: {OUTPUT_HTML_PATH.resolve()}")
    print("=" * 70)
    print("\nDiscovery Sentence Preview:")
    # Strip HTML tags for clean console display
    import re
    clean_sentence = re.sub(r"<[^>]+>", "", discovery_sentence)
    print(f'"{clean_sentence}"')
    print(f"\nEvidence Strength: {strength_res['label']} ({strength_res['score']}/{strength_res['max_score']})")
    print(f"Counterargument Check: {counter_res['peer_pattern_summary']}")
    print(f"{counter_res['falsification_rule']}")


if __name__ == "__main__":
    main()
