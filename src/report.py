"""
Next-Signal: Track A - Banking, NBFCs & Financial Services
Module: src/report.py
-------------------------------------------------------
Generates the self-contained HTML research dossier (out/report.html).
Features inline CSS, Chart.js visualizations, interactive Target Bank selector,
clickable evidence tables, transparent missing-data reporting, and strict
separation of observed facts, calculated results, and candidate hypotheses.
"""

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd

from src.analysis import (
    KPI_DISPLAY_NAMES,
    KPIS,
    analyze_all_banks,
)


def safe_json_dumps(obj: Any) -> str:
    """Serializes Python structures to JSON for JavaScript embedding, converting NaN/inf to null."""
    import numpy as np

    def sanitize(item):
        if isinstance(item, list):
            return [sanitize(x) for x in item]
        if isinstance(item, dict):
            return {k: sanitize(v) for k, v in item.items()}
        if isinstance(item, float) and (np.isnan(item) or np.isinf(item)):
            return None
        return item

    return json.dumps(sanitize(obj))


def format_kpi_value(val: Any, unit: str = "%") -> str:
    """Formats numeric values safely; outputs 'data missing' for NaN or None."""
    if val is None or pd.isna(val):
        return '<span class="missing-text">data missing</span>'
    try:
        f_val = float(val)
        return f"{f_val:.2f}{unit}"
    except (ValueError, TypeError):
        return '<span class="missing-text">data missing</span>'


def format_gap_value(gap: Any, unit: str = " pp") -> str:
    """Formats peer-relative gap safely with explicit sign; outputs 'Insufficient data' if missing."""
    if gap is None or pd.isna(gap):
        return '<span class="missing-text">Insufficient data</span>'
    try:
        f_gap = float(gap)
        return f"{f_gap:+.2f}{unit}"
    except (ValueError, TypeError):
        return '<span class="missing-text">Insufficient data</span>'


def generate_html_report(
    target_bank: str,
    df_raw: pd.DataFrame,
    audit_summary: Dict[str, Any],
    comparison: Dict[str, Any],
    signals: Dict[str, Any],
    output_path: str | Path,
    all_banks_data: Optional[Dict[str, Any]] = None,
) -> Path:
    """
    Renders a self-contained, publication-grade research dossier at out/report.html.
    Strictly follows truth-in-data principles:
    - Never fabricates numbers.
    - Accurately renders missing data as 'data missing' or 'Insufficient data'.
    - Explicitly labels percentage-point differences (pp).
    - Features a client-side target bank selector for instant comparison switching.
    - Clearly delineates Observed Facts, Calculated Peer Results, and Hypotheses.
    - Fully hyperlinks all source documents with verification status badges.
    """
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    gen_time = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    quarters = comparison["quarters"]
    all_banks_present = sorted(df_raw["bank"].unique().tolist())

    # Precompute all banks data for client-side instant bank switching
    if all_banks_data is None:
        all_banks_data = analyze_all_banks(df_raw)

    # --- Evidence Ledger Table Rows ---
    evidence_table_rows = []
    for _, row in df_raw.iterrows():
        b = html.escape(str(row["bank"]))
        q = html.escape(str(row["quarter"]))
        lg = format_kpi_value(row["loan_growth_yoy_pct"])
        gnpa = format_kpi_value(row["gnpa_pct"])
        cc = format_kpi_value(row["credit_cost_pct"])
        url = str(row["source_url"]).strip()
        page_raw = str(row["source_page"]).strip()
        page = html.escape(page_raw)

        is_target = (b == target_bank)
        bank_badge = (
            f'<span class="badge badge-target" id="row-badge-{html.escape(str(row["bank"])).replace(" ", "-")}">'
            f'{"TARGET" if is_target else "PEER"}</span> <strong>{b}</strong>'
        )

        # Classify verification status
        is_direct_pdf = url.lower().endswith(".pdf")
        needs_verify = any(
            t in page_raw.lower()
            for t in ["still to verify", "not yet verified", "to verify", "unverified"]
        )

        if needs_verify:
            verify_badge = '<span class="status-tag tag-unverified">Page Unverified</span>'
        elif is_direct_pdf:
            verify_badge = '<span class="status-tag tag-verified">Direct PDF</span>'
        else:
            verify_badge = '<span class="status-tag tag-landing">General Landing Page</span>'

        if url.startswith("http://") or url.startswith("https://"):
            safe_url = html.escape(url)
            link_html = f'<a href="{safe_url}" target="_blank" rel="noopener noreferrer" class="evidence-link">Open Source ↗</a>'
        else:
            link_html = '<span class="missing-text">No usable URL</span>'

        evidence_table_rows.append(
            f'<tr data-bank="{html.escape(str(row["bank"]))}">'
            f"<td>{bank_badge}</td>"
            f"<td>{q}</td>"
            f"<td class='text-right'>{lg}</td>"
            f"<td class='text-right'>{gnpa}</td>"
            f"<td class='text-right'>{cc}</td>"
            f"<td>{page}</td>"
            f"<td>{verify_badge}</td>"
            f"<td>{link_html}</td>"
            f"</tr>"
        )
    evidence_rows_html = "\n".join(evidence_table_rows)

    # Missing data warnings markup
    warnings_list_items = "".join(
        f"<li>{html.escape(w)}</li>" for w in audit_summary["warnings"]
    )

    incomplete_banks_items = "".join(
        f"<li style='margin-bottom: 4px;'><strong>{html.escape(b)}</strong>: missing {', '.join([KPI_DISPLAY_NAMES.get(k, k) for k in m_list])}</li>"
        for b, m_list in audit_summary["incomplete_banks"].items()
    )
    if not incomplete_banks_items:
        incomplete_banks_items = "<li>None. All institutions have complete KPI coverage.</li>"

    # Build options for Bank Selector
    bank_options = "".join(
        f'<option value="{html.escape(b)}"{ " selected" if b == target_bank else ""}>{html.escape(b)}</option>'
        for b in all_banks_present
    )

    # Serialize complete bank data payload for client-side JS switching
    serialized_all_banks = safe_json_dumps(all_banks_data)

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Next-Signal Research Dossier | Financial Anomaly Engine</title>
  <!-- Chart.js via cdnjs -->
  <script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
  <style>
    :root {{
      --bg: #0b0f19;
      --card-bg: #111827;
      --border: #1f2937;
      --text: #f3f4f6;
      --text-muted: #9ca3af;
      --accent: #3b82f6;
      --accent-soft: rgba(59, 130, 246, 0.12);
      --warning: #f59e0b;
      --danger: #ef4444;
      --success: #10b981;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      background-color: var(--bg);
      color: var(--text);
      line-height: 1.6;
      padding: 24px;
    }}
    .container {{
      max-width: 1200px;
      margin: 0 auto;
    }}
    /* Prototype Disclaimer Banner */
    .banner {{
      background: linear-gradient(90deg, #92400e, #d97706);
      color: #ffffff;
      padding: 16px 20px;
      border-radius: 8px;
      font-weight: 600;
      font-size: 0.95rem;
      margin-bottom: 24px;
      display: flex;
      align-items: center;
      gap: 12px;
      box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
    }}
    .banner-icon {{
      font-size: 1.3rem;
      flex-shrink: 0;
    }}
    /* Header & Interactive Selector */
    header {{
      margin-bottom: 28px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 20px;
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      flex-wrap: wrap;
      gap: 16px;
    }}
    header .title-area {{
      flex: 1;
      min-width: 300px;
    }}
    header h1 {{
      font-size: 1.9rem;
      font-weight: 700;
      color: #ffffff;
      letter-spacing: -0.5px;
    }}
    header .subtitle {{
      color: var(--text-muted);
      font-size: 0.92rem;
      margin-top: 4px;
    }}
    .selector-box {{
      background: var(--card-bg);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 16px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
    .selector-box label {{
      font-size: 0.75rem;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      color: var(--text-muted);
      font-weight: 600;
    }}
    .selector-box select {{
      background: #1f2937;
      color: #ffffff;
      border: 1px solid #374151;
      border-radius: 6px;
      padding: 8px 12px;
      font-size: 0.95rem;
      font-weight: 600;
      cursor: pointer;
      outline: none;
    }}
    .selector-box select:focus {{
      border-color: var(--accent);
    }}
    /* Category Tags */
    .cat-tag {{
      display: inline-block;
      font-size: 0.68rem;
      font-weight: 700;
      padding: 2px 7px;
      border-radius: 4px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      margin-right: 6px;
      vertical-align: middle;
    }}
    .cat-fact {{ background: #065f46; color: #a7f3d0; border: 1px solid #059669; }}
    .cat-calc {{ background: #1e3a8a; color: #bfdbfe; border: 1px solid #2563eb; }}
    .cat-hypo {{ background: #78350f; color: #fde68a; border: 1px solid #d97706; }}
    .cat-planned {{ background: #374151; color: #9ca3af; border: 1px dashed #6b7280; }}

    .grid-2 {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
      margin-bottom: 24px;
    }}
    @media (max-width: 900px) {{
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
      font-size: 1.15rem;
      font-weight: 600;
      color: #ffffff;
      margin-bottom: 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    .signal-alert {{
      padding: 18px 20px;
      border-radius: 8px;
      margin-bottom: 24px;
      border-left: 5px solid var(--accent);
      background: var(--accent-soft);
      transition: all 0.3s ease;
    }}
    .signal-alert-active {{
      border-left-color: var(--warning);
      background: rgba(245, 158, 11, 0.08);
    }}
    .signal-alert-insufficient {{
      border-left-color: var(--text-muted);
      background: rgba(156, 163, 175, 0.08);
    }}
    .signal-alert h3 {{
      font-size: 1.1rem;
      margin-bottom: 6px;
      color: #ffffff;
    }}
    .signal-alert p {{
      font-size: 0.95rem;
      color: var(--text);
    }}
    .warning-box {{
      background: rgba(239, 68, 68, 0.08);
      border: 1px solid rgba(239, 68, 68, 0.3);
      border-radius: 8px;
      padding: 16px;
      margin-bottom: 20px;
    }}
    .warning-box h4 {{
      color: #f87171;
      font-size: 0.9rem;
      margin-bottom: 8px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }}
    .warning-box ul {{
      margin-left: 20px;
      font-size: 0.85rem;
      color: #fca5a5;
    }}
    .warning-box li {{
      margin-bottom: 4px;
    }}
    .badge {{
      display: inline-block;
      font-size: 0.7rem;
      font-weight: 700;
      padding: 2px 7px;
      border-radius: 4px;
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }}
    .badge-target {{ background: #2563eb; color: #ffffff; }}
    .badge-peer {{ background: #374151; color: #d1d5db; }}
    .badge-warning {{ background: #b45309; color: #fef3c7; }}
    .badge-neutral {{ background: #1f2937; color: #9ca3af; }}
    .status-tag {{
      display: inline-block;
      font-size: 0.7rem;
      font-weight: 600;
      padding: 2px 8px;
      border-radius: 12px;
    }}
    .tag-verified {{ background: rgba(16, 185, 129, 0.15); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.3); }}
    .tag-unverified {{ background: rgba(245, 158, 11, 0.15); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.3); }}
    .tag-landing {{ background: rgba(156, 163, 175, 0.15); color: #9ca3af; border: 1px solid rgba(156, 163, 175, 0.3); }}
    .strength-badge {{
      padding: 4px 12px;
      border-radius: 20px;
      font-size: 0.85rem;
      font-weight: 700;
      border: 1px solid;
    }}
    .missing-text {{
      color: #9ca3af;
      font-style: italic;
    }}
    .rule-box {{
      background: rgba(245, 158, 11, 0.05);
      border: 1px dashed var(--warning);
      border-radius: 8px;
      padding: 14px 16px;
      margin-top: 10px;
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 0.88rem;
      color: #fde68a;
      line-height: 1.5;
    }}
    .chart-box {{
      position: relative;
      height: 260px;
      width: 100%;
    }}
    .chart-box-empty {{
      display: flex;
      align-items: center;
      justify-content: center;
      height: 260px;
      border: 1px dashed var(--border);
      border-radius: 6px;
      color: var(--text-muted);
      font-size: 0.9rem;
      text-align: center;
      padding: 20px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.88rem;
      margin-top: 10px;
    }}
    th, td {{
      padding: 10px 12px;
      text-align: left;
      border-bottom: 1px solid var(--border);
    }}
    th {{
      background: rgba(31, 41, 55, 0.6);
      color: var(--text-muted);
      font-weight: 600;
      text-transform: uppercase;
      font-size: 0.72rem;
      letter-spacing: 0.5px;
    }}
    tr:hover td {{
      background: rgba(31, 41, 55, 0.25);
    }}
    .text-right {{
      text-align: right;
      font-variant-numeric: tabular-nums;
    }}
    .evidence-link {{
      color: var(--accent);
      text-decoration: none;
      font-weight: 600;
      font-size: 0.85rem;
    }}
    .evidence-link:hover {{
      text-decoration: underline;
    }}
    ul.bullet-list {{
      margin-left: 20px;
      margin-top: 8px;
      color: var(--text-muted);
      font-size: 0.9rem;
    }}
    ul.bullet-list li {{
      margin-bottom: 6px;
    }}
  </style>
</head>
<body>
  <div class="container">
    <!-- Mandatory Prototype Banner -->
    <div class="banner">
      <span class="banner-icon">⚠️</span>
      <div>
        <strong>Prototype — manually sourced data; autonomous retrieval, LLM red-team analysis and Say-Show extraction are not yet implemented.</strong>
      </div>
    </div>

    <!-- Header Section with Interactive Target Bank Selector -->
    <header>
      <div class="title-area">
        <h1>Next-Signal Research Dossier: <span id="headerTargetBank">{html.escape(target_bank)}</span></h1>
        <div class="subtitle">
          Track A: Banking, NBFCs &amp; Financial Services &bull;
          Generated at: <strong>{gen_time}</strong> &bull;
          Dataset: <code>data/sample.csv</code> ({audit_summary["total_rows"]} records across {len(quarters)} quarter(s))
        </div>
      </div>
      <div class="selector-box">
        <label for="targetBankSelector">Select Benchmark Target Bank:</label>
        <select id="targetBankSelector" onchange="switchTargetBank(this.value)">
          {bank_options}
        </select>
      </div>
    </header>

    <!-- Candidate Discovery Statement Card -->
    <div id="signalCard" class="signal-alert">
      <h3><span class="cat-tag cat-hypo">HYPOTHESIS</span> <span id="signalTitle">Evaluating...</span></h3>
      <p id="signalSummary">Loading candidate statement...</p>
    </div>

    <!-- Methodological Distinction Bar -->
    <div class="card" style="padding: 14px 20px; margin-bottom: 20px; background: rgba(31, 41, 55, 0.4);">
      <div style="display: flex; gap: 20px; flex-wrap: wrap; font-size: 0.82rem; color: var(--text-muted);">
        <div><span class="cat-tag cat-fact">OBSERVED FACT</span> Official bank disclosures and audited numbers.</div>
        <div><span class="cat-tag cat-calc">CALCULATED RESULT</span> Deterministic peer medians and percentage-point (pp) gaps.</div>
        <div><span class="cat-tag cat-hypo">HYPOTHESIS</span> Screened divergence candidates requiring qualitative disconfirmation.</div>
        <div><span class="cat-tag cat-planned">PLANNED</span> Autonomous AI research &amp; live scraping pipelines.</div>
      </div>
    </div>

    <!-- Peer Comparison Methodology Card -->
    <div class="card">
      <h2><span class="cat-tag cat-calc">CALCULATED RESULT</span> Peer-Comparison Methodology</h2>
      <p style="color: var(--text); font-size: 0.92rem; margin-bottom: 8px;">
        In each reporting quarter, the target institution is dynamically benchmarked against all other peer banks in the dataset:
      </p>
      <ul class="bullet-list">
        <li><strong>Strict Target Exclusion:</strong> The target bank is strictly excluded from its own peer median calculation to prevent self-referential bias.</li>
        <li><strong>Peer Quorum Enforcement:</strong> At least <strong>2 valid peer institutions</strong> are strictly required to establish a peer median. If fewer than 2 peers report a metric, the engine outputs <em>"Insufficient data"</em> instead of a fabricated median.</li>
        <li><strong>Percentage-Point (pp) Notation:</strong> Relative gaps are computed as <code>Target Value − Peer Median</code> in percentage points (pp).</li>
        <li><strong>Discrepancy Sensitivity:</strong> Headline loan growth (e.g., ICICI's 30.0% total advances vs. 22.8% domestic advances) is explicitly noted to prevent definition mismatch.</li>
      </ul>
    </div>

    <!-- Comparative KPI Charts -->
    <div class="grid-2">
      <!-- Chart 1: Loan Growth -->
      <div class="card">
        <h2>
          <span><span class="cat-tag cat-calc">CALCULATED</span> Loan Growth (YoY %) vs. Peer Median</span>
          <span style="font-size: 0.8rem; color: var(--text-muted);" id="chart1TargetLabel">{html.escape(target_bank)}</span>
        </h2>
        <div class="chart-box">
          <canvas id="loanGrowthChart"></canvas>
        </div>
      </div>

      <!-- Chart 2: Gross NPA -->
      <div class="card">
        <h2>
          <span><span class="cat-tag cat-calc">CALCULATED</span> Gross NPA (%) vs. Peer Median</span>
          <span style="font-size: 0.8rem; color: var(--text-muted);" id="chart2TargetLabel">{html.escape(target_bank)}</span>
        </h2>
        <div class="chart-box">
          <canvas id="gnpaChart"></canvas>
        </div>
      </div>
    </div>

    <!-- Chart 3: Credit Cost & Divergence -->
    <div class="grid-2">
      <div class="card">
        <h2>
          <span><span class="cat-tag cat-calc">CALCULATED</span> Credit Cost (%) vs. Peer Median</span>
          <span style="font-size: 0.8rem; color: var(--text-muted);">Annualised Provisioning Rate</span>
        </h2>
        <div class="chart-box" id="creditCostContainer">
          <canvas id="creditCostChart"></canvas>
        </div>
      </div>

      <div class="card">
        <h2>
          <span><span class="cat-tag cat-hypo">HYPOTHESIS</span> Growth-Risk Divergence Series</span>
          <span style="font-size: 0.8rem; color: var(--text-muted);">(Loan Gap − Credit Cost Gap in pp)</span>
        </h2>
        <div class="chart-box" id="divergenceContainer">
          <canvas id="divergenceChart"></canvas>
        </div>
      </div>
    </div>

    <!-- Quarterly Gap Summary Table -->
    <div class="card">
      <h2><span class="cat-tag cat-calc">CALCULATED RESULT</span> Quarterly Peer-Relative Performance Summary</h2>
      <div style="overflow-x: auto;">
        <table id="summaryTable">
          <thead>
            <tr>
              <th>Quarter</th>
              <th class="text-right">Target Loan Growth</th>
              <th class="text-right">Peer Med (Peers N)</th>
              <th class="text-right">Loan Growth Gap</th>
              <th class="text-right">Gross NPA Gap</th>
              <th class="text-right">Credit Cost Gap</th>
              <th class="text-right">Divergence</th>
              <th>Signal Status</th>
            </tr>
          </thead>
          <tbody id="summaryTableBody">
            <!-- Dynamically populated by JS switchTargetBank() -->
          </tbody>
        </table>
      </div>
    </div>

    <!-- Change Point Detection Status Card -->
    <div class="card">
      <h2><span class="cat-tag cat-calc">CALCULATED RESULT</span> Change-Point Detection Status (CUSUM)</h2>
      <p style="color: var(--text); font-size: 0.92rem; margin-bottom: 6px;">
        <strong>Statistical Status:</strong> <code id="cpStatus">Evaluating...</code>
      </p>
      <p style="color: var(--text-muted); font-size: 0.88rem;" id="cpExplanation">
        Loading change point evaluation...
      </p>
    </div>

    <!-- Counterargument & Falsification Conditions -->
    <div class="grid-2">
      <div class="card">
        <h2><span class="cat-tag cat-hypo">ALTERNATIVE EXPLANATION</span> Peer Sectoral Counterargument</h2>
        <p style="color: var(--text); font-size: 0.92rem; margin-bottom: 10px;" id="counterargumentText">
          Loading counterargument...
        </p>
        <p style="color: var(--text-muted); font-size: 0.82rem;">
          <em>Note: Rule-based heuristic comparison. Point-in-time gaps cannot differentiate between underwriting discipline, risk appetite shifts, or delayed asset reclassification.</em>
        </p>
      </div>

      <div class="card">
        <h2>
          <span><span class="cat-tag cat-calc">CALCULATED</span> Evidence Strength Rating</span>
          <span class="strength-badge" id="evidenceStrengthBadge">
            Evaluating...
          </span>
        </h2>
        <ul class="bullet-list" id="evidenceStrengthReasons">
          <!-- Populated by JS -->
        </ul>
        <p style="color: var(--text-muted); font-size: 0.8rem; margin-top: 10px; font-style: italic;" id="evidenceDisclaimer">
          <!-- Populated by JS -->
        </p>
      </div>
    </div>

    <!-- Falsification Condition Box -->
    <div class="card">
      <h2><span class="cat-tag cat-hypo">FALSIFICATION</span> Measurable Popperian Disconfirmation Criteria</h2>
      <p style="color: var(--text-muted); font-size: 0.88rem; margin-bottom: 8px;">
        To prevent confirmation bias, Next-Signal declares explicit falsification conditions for the screening hypothesis:
      </p>
      <div class="rule-box" id="falsificationText">
        Loading falsification conditions...
      </div>
    </div>

    <!-- Dataset Coverage and Missing Data Audit Card -->
    <div class="card">
      <h2><span class="cat-tag cat-fact">OBSERVED FACT</span> Dataset Coverage &amp; Missing-Data Warnings</h2>
      <p style="color: var(--text-muted); font-size: 0.9rem; margin-bottom: 14px;">
        To prevent silent estimation, missing cells are audited explicitly. Empty values remain unpopulated (NaN) rather than imputed with zero.
      </p>

      {f'''<div class="warning-box">
        <h4>Data Quality Alerts ({len(audit_summary["warnings"])} Notice(s))</h4>
        <ul>{warnings_list_items}</ul>
      </div>''' if audit_summary["warnings"] else '<p style="color: var(--success); font-size: 0.9rem;">✓ No missing values detected in dataset.</p>'}

      <div class="grid-2" style="margin-top: 14px; margin-bottom: 0;">
        <div>
          <h4 style="font-size: 0.85rem; color: var(--text-muted); text-transform: uppercase;">Institutions Analyzed ({len(audit_summary["banks_present"])})</h4>
          <ul class="bullet-list" style="margin-top: 6px;">
            {incomplete_banks_items}
          </ul>
        </div>
        <div>
          <h4 style="font-size: 0.85rem; color: var(--text-muted); text-transform: uppercase;">Reporting Periods ({len(quarters)})</h4>
          <ul class="bullet-list" style="margin-top: 6px;">
            {''.join(f'<li>{html.escape(q)}</li>' for q in quarters)}
          </ul>
        </div>
      </div>
    </div>

    <!-- Full Evidence Table (Traceable Provenance Ledger) -->
    <div class="card">
      <h2><span class="cat-tag cat-fact">OBSERVED FACT</span> Full Audit Evidence Ledger</h2>
      <p style="color: var(--text-muted); font-size: 0.88rem; margin-bottom: 12px;">
        Every financial figure is linked to its public primary source document. Sources are explicitly classified by document type and verification status.
      </p>
      <div style="overflow-x: auto;">
        <table id="evidenceTable">
          <thead>
            <tr>
              <th>Institution</th>
              <th>Quarter</th>
              <th class="text-right">Loan Growth YoY</th>
              <th class="text-right">Gross NPA</th>
              <th class="text-right">Credit Cost</th>
              <th>Filing Page / Note</th>
              <th>Source Classification</th>
              <th>Public Provenance Link</th>
            </tr>
          </thead>
          <tbody>
            {evidence_rows_html}
          </tbody>
        </table>
      </div>
    </div>

    <!-- Limitations Section -->
    <div class="card" style="border-left: 4px solid var(--text-muted);">
      <h2>Research Disclaimers &amp; Methodological Limitations</h2>
      <ul class="bullet-list" style="margin-top: 6px;">
        <li><strong>No Causal Claim:</strong> Statistical correlation or relative gap divergence does not prove intentional under-provisioning, financial mismanagement, or institutional insolvency.</li>
        <li><strong>No Autonomous Research Claim:</strong> Counterarguments, falsification rules, and signals in this report were generated by deterministic rule-based algorithms. Autonomous LLM red-teaming and automated web retrieval are scheduled for future architectural releases.</li>
        <li><strong>No Investment Recommendation:</strong> This prototype is an analytical demonstration engine for competitive benchmarking. It does not constitute investment, credit rating, legal, or financial advice.</li>
      </ul>
    </div>
  </div>

  <!-- Client-side Bank Switching & Chart.js Controller -->
  <script>
    const ALL_BANKS_DATA = {serialized_all_banks};
    const QUARTERS = {safe_json_dumps(quarters)};

    let loanChart = null;
    let gnpaChart = null;
    let ccChart = null;
    let divChart = null;

    const chartScales = {{
      y: {{
        grid: {{ color: '#1f2937' }},
        ticks: {{ color: '#9ca3af' }}
      }},
      x: {{
        grid: {{ color: '#1f2937' }},
        ticks: {{ color: '#9ca3af' }}
      }}
    }};

    function formatNum(val, unit = '%') {{
      if (val === null || val === undefined || isNaN(val)) return '<span class="missing-text">data missing</span>';
      return Number(val).toFixed(2) + unit;
    }}

    function formatGap(val, unit = ' pp') {{
      if (val === null || val === undefined || isNaN(val)) return '<span class="missing-text">Insufficient data</span>';
      const num = Number(val);
      return (num >= 0 ? '+' : '') + num.toFixed(2) + unit;
    }}

    function switchTargetBank(selectedBank) {{
      const bankData = ALL_BANKS_DATA[selectedBank];
      if (!bankData) return;

      const comp = bankData.comparison;
      const sigs = bankData.signals;

      // 1. Update Title and Headers
      document.getElementById('headerTargetBank').textContent = selectedBank;
      document.getElementById('chart1TargetLabel').textContent = selectedBank;
      document.getElementById('chart2TargetLabel').textContent = selectedBank;

      // 2. Update Candidate Signal Banner
      const strongest = sigs.strongest_signal;
      const signalCard = document.getElementById('signalCard');
      document.getElementById('signalTitle').textContent = strongest.title;
      document.getElementById('signalSummary').textContent = strongest.summary;

      signalCard.className = 'signal-alert ' + (strongest.is_valid ? 'signal-alert-active' : 'signal-alert-insufficient');

      // 3. Update Summary Table
      const tbody = document.getElementById('summaryTableBody');
      tbody.innerHTML = '';

      comp.quarterly_comparisons.forEach(qItem => {{
        const k = qItem.kpis;
        const lg = k.loan_growth_yoy_pct;
        const gnpa = k.gnpa_pct;
        const cc = k.credit_cost_pct;

        const divEntry = sigs.divergence_series.find(d => d.quarter === qItem.quarter);
        const divStr = divEntry && divEntry.status === 'VALID' ? formatGap(divEntry.divergence, ' pp') : '<span class="missing-text">Insufficient data</span>';

        let tag = '<span class="badge badge-neutral">Baseline</span>';
        if (divEntry && divEntry.status === 'VALID' && divEntry.divergence > 3.0) {{
          tag = '<span class="badge badge-warning">Elevated Divergence</span>';
        }} else if (lg.gap && lg.gap > 0) {{
          tag = '<span class="badge badge-warning">Growth Outperformer</span>';
        }}

        const row = document.createElement('tr');
        row.innerHTML = `
          <td><strong>${{qItem.quarter}}</strong></td>
          <td class="text-right">${{formatNum(lg.target_value)}}</td>
          <td class="text-right">${{formatNum(lg.peer_median)}} (${{lg.valid_peer_count}} peers)</td>
          <td class="text-right">${{formatGap(lg.gap, ' pp')}}</td>
          <td class="text-right">${{formatGap(gnpa.gap, ' pp')}}</td>
          <td class="text-right">${{formatGap(cc.gap, ' pp')}}</td>
          <td class="text-right"><strong>${{divStr}}</strong></td>
          <td>${{tag}}</td>
        `;
        tbody.appendChild(row);
      }});

      // 4. Update Change Point Status
      document.getElementById('cpStatus').textContent = sigs.change_point.status;
      document.getElementById('cpExplanation').textContent = sigs.change_point.explanation;

      // 5. Update Counterargument & Falsification
      document.getElementById('counterargumentText').textContent = sigs.counterargument;
      document.getElementById('falsificationText').textContent = sigs.falsification_condition;

      // 6. Update Evidence Strength
      const ev = sigs.evidence_strength;
      const evBadge = document.getElementById('evidenceStrengthBadge');
      evBadge.textContent = `${{ev.label}} (${{ev.score}}/${{ev.max_score}})`;
      evBadge.style.background = ev.color + '22';
      evBadge.style.color = ev.color;
      evBadge.style.borderColor = ev.color;

      const evReasons = document.getElementById('evidenceStrengthReasons');
      evReasons.innerHTML = ev.reasons.map(r => `<li>${{r}}</li>`).join('');
      document.getElementById('evidenceDisclaimer').textContent = ev.disclaimer;

      // 7. Update Evidence Ledger Badges
      const tableRows = document.querySelectorAll('#evidenceTable tbody tr');
      tableRows.forEach(tr => {{
        const b = tr.getAttribute('data-bank');
        const badgeSpan = tr.querySelector('.badge');
        if (badgeSpan) {{
          if (b === selectedBank) {{
            badgeSpan.className = 'badge badge-target';
            badgeSpan.textContent = 'TARGET';
          }} else {{
            badgeSpan.className = 'badge badge-peer';
            badgeSpan.textContent = 'PEER';
          }}
        }}
      }});

      // 8. Re-render Charts
      renderCharts(comp, sigs, selectedBank);
    }}

    function renderCharts(comp, sigs, targetName) {{
      if (loanChart) loanChart.destroy();
      if (gnpaChart) gnpaChart.destroy();
      if (ccChart) ccChart.destroy();
      if (divChart) divChart.destroy();

      const labels = comp.quarters;

      // Loan Growth Data
      const lgTarget = comp.quarterly_comparisons.map(q => q.kpis.loan_growth_yoy_pct.target_value);
      const lgPeer = comp.quarterly_comparisons.map(q => q.kpis.loan_growth_yoy_pct.peer_median);

      const ctxLg = document.getElementById('loanGrowthChart').getContext('2d');
      loanChart = new Chart(ctxLg, {{
        type: 'bar',
        data: {{
          labels: labels,
          datasets: [
            {{ label: targetName + ' (%)', data: lgTarget, backgroundColor: '#3b82f6', borderRadius: 4 }},
            {{ label: 'Peer Median (%)', data: lgPeer, backgroundColor: '#6b7280', borderRadius: 4 }}
          ]
        }},
        options: {{ responsive: true, maintainAspectRatio: false, scales: chartScales }}
      }});

      // Gross NPA Data
      const gnpaTarget = comp.quarterly_comparisons.map(q => q.kpis.gnpa_pct.target_value);
      const gnpaPeer = comp.quarterly_comparisons.map(q => q.kpis.gnpa_pct.peer_median);

      const ctxGnpa = document.getElementById('gnpaChart').getContext('2d');
      gnpaChart = new Chart(ctxGnpa, {{
        type: 'bar',
        data: {{
          labels: labels,
          datasets: [
            {{ label: targetName + ' (%)', data: gnpaTarget, backgroundColor: '#f59e0b', borderRadius: 4 }},
            {{ label: 'Peer Median (%)', data: gnpaPeer, backgroundColor: '#4b5563', borderRadius: 4 }}
          ]
        }},
        options: {{ responsive: true, maintainAspectRatio: false, scales: chartScales }}
      }});

      // Credit Cost Data
      const ccTarget = comp.quarterly_comparisons.map(q => q.kpis.credit_cost_pct.target_value);
      const ccPeer = comp.quarterly_comparisons.map(q => q.kpis.credit_cost_pct.peer_median);
      const hasCcTarget = ccTarget.some(v => v !== null && !isNaN(v));

      const ccContainer = document.getElementById('creditCostContainer');
      if (hasCcTarget) {{
        ccContainer.innerHTML = '<canvas id="creditCostChart"></canvas>';
        const ctxCc = document.getElementById('creditCostChart').getContext('2d');
        ccChart = new Chart(ctxCc, {{
          type: 'bar',
          data: {{
            labels: labels,
            datasets: [
              {{ label: targetName + ' (%)', data: ccTarget, backgroundColor: '#10b981', borderRadius: 4 }},
              {{ label: 'Peer Median (%)', data: ccPeer, backgroundColor: '#4b5563', borderRadius: 4 }}
            ]
          }},
          options: {{ responsive: true, maintainAspectRatio: false, scales: chartScales }}
        }});
      }} else {{
        ccContainer.innerHTML = '<div class="chart-box-empty">Target Credit Cost is unreleased / missing in source data.<br>Chart omitted to avoid data fabrication.</div>';
      }}

      // Divergence Data
      const divVals = sigs.divergence_series.map(d => d.divergence);
      const hasDiv = divVals.some(v => v !== null && !isNaN(v));

      const divContainer = document.getElementById('divergenceContainer');
      if (hasDiv) {{
        divContainer.innerHTML = '<canvas id="divergenceChart"></canvas>';
        const ctxDiv = document.getElementById('divergenceChart').getContext('2d');
        divChart = new Chart(ctxDiv, {{
          type: 'line',
          data: {{
            labels: labels,
            datasets: [
              {{ label: 'Divergence (pp)', data: divVals, borderColor: '#ec4899', backgroundColor: 'rgba(236, 72, 153, 0.2)', borderWidth: 3, tension: 0.1, fill: true }}
            ]
          }},
          options: {{ responsive: true, maintainAspectRatio: false, scales: chartScales }}
        }});
      }} else {{
        divContainer.innerHTML = '<div class="chart-box-empty">Insufficient paired observations:<br>Both Loan Growth Gap and Credit Cost Gap are required to calculate divergence.</div>';
      }}
    }}

    // Initialize with default target
    window.addEventListener('DOMContentLoaded', () => {{
      const initialBank = document.getElementById('targetBankSelector').value;
      switchTargetBank(initialBank);
    }});
  </script>
</body>
</html>
"""

    out_file.write_text(html_doc, encoding="utf-8")
    return out_file
