"""
Next-Signal: Track A - Banking, NBFCs & Financial Services
Module: src/analysis.py
---------------------------------------------------------
Core quantitative and data-quality analysis module.
Performs deterministic peer comparisons, missing-data audits,
growth-risk divergence calculations, asset-quality signal evaluations,
and change-point detection with strict data integrity.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
import numpy as np
import pandas as pd

# Expected columns in the public financial CSV
EXPECTED_COLUMNS = [
    "bank",
    "quarter",
    "loan_growth_yoy_pct",
    "gnpa_pct",
    "credit_cost_pct",
    "source_url",
    "source_page",
]

# The three primary banking financial KPIs analyzed
KPIS = ["loan_growth_yoy_pct", "gnpa_pct", "credit_cost_pct"]

KPI_DISPLAY_NAMES = {
    "loan_growth_yoy_pct": "Loan Growth (YoY %)",
    "gnpa_pct": "Gross NPA (%)",
    "credit_cost_pct": "Credit Cost (%)",
}

# Configurable movement and quorum thresholds
DEFAULT_MIN_PEERS = 2
DEFAULT_GNPA_CHANGE_THRESHOLD_PP = 0.05  # 5 basis points / 0.05 percentage points
DEFAULT_DIVERGENCE_ALERT_THRESHOLD_PP = 3.0  # 3.00 percentage points


def is_valid_url(url: Any) -> bool:
    """Checks if a string is a non-empty, syntactically valid HTTP/HTTPS URL."""
    if not isinstance(url, str) or not url.strip():
        return False
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def classify_source_verification(url: str, page_note: str) -> Dict[str, Any]:
    """
    Inspects source metadata to flag whether a source points to a general
    investor-relations landing page versus a direct document, and whether
    the figures are verified or still pending direct PDF/page verification.
    """
    url_clean = (url or "").strip().lower()
    note_clean = (page_note or "").strip().lower()

    # Determine document type from URL extension / path
    is_direct_pdf = url_clean.endswith(".pdf")
    is_general_landing = not is_direct_pdf

    # Check verification status notes in source_page field
    needs_verification = any(
        term in note_clean
        for term in [
            "still to verify",
            "not yet verified",
            "to verify",
            "unverified",
            "pending",
        ]
    )

    return {
        "is_direct_pdf": is_direct_pdf,
        "is_general_landing": is_general_landing,
        "needs_verification": needs_verification,
        "verification_status": (
            "Source Needs Verification" if needs_verification else "Direct Document Cited"
        ),
    }


def validate_and_load_csv(filepath: str | Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Loads and validates the financial dataset with strict data integrity rules:
    - Validates required schema and ensures non-empty dataset.
    - Flags malformed or duplicate bank-quarter pairs.
    - Safely audits invalid numeric values without silently dropping rows.
    - Treats empty cells strictly as missing (np.nan), NEVER as zero.
    - Generates detailed data-quality warnings.
    - Preserves source URLs and page notes without fabrication.
    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(f"Input dataset not found at expected path: {path.resolve()}")

    try:
        df = pd.read_csv(
            path,
            dtype={"bank": str, "quarter": str, "source_url": str, "source_page": str},
        )
    except Exception as e:
        raise ValueError(f"Malformed CSV: Failed to parse file '{path.name}': {e}") from e

    # 1. Validate non-empty dataset
    if df.empty or len(df.index) == 0:
        raise ValueError(f"CSV dataset is empty (0 records found in '{path.name}').")

    # 2. Validate required columns
    missing_cols = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"CSV is missing required columns: {missing_cols}")

    # 3. Clean string columns
    for str_col in ["bank", "quarter", "source_url", "source_page"]:
        df[str_col] = df[str_col].fillna("").astype(str).str.strip()

    warnings: List[str] = []

    # 4. Detect duplicate (bank, quarter) records without silently dropping
    dup_mask = df.duplicated(subset=["bank", "quarter"], keep=False)
    duplicate_records: List[Dict[str, str]] = []
    if dup_mask.any():
        dups = df[dup_mask][["bank", "quarter"]].drop_duplicates().to_dict(orient="records")
        for d in dups:
            dup_msg = f"DUPLICATE RECORD: Institution '{d['bank']}' has multiple entries for quarter '{d['quarter']}'."
            warnings.append(dup_msg)
            duplicate_records.append(d)

    # 5. Check for invalid non-numeric entries prior to numeric conversion
    invalid_numeric_entries: List[Dict[str, Any]] = []
    for kpi in KPIS:
        for idx, val in df[kpi].items():
            if pd.notnull(val) and str(val).strip() != "":
                try:
                    float(val)
                except ValueError:
                    b = df.loc[idx, "bank"]
                    q = df.loc[idx, "quarter"]
                    raw_str = str(val).strip()
                    invalid_numeric_entries.append(
                        {
                            "row_index": int(idx) + 1,
                            "bank": b,
                            "quarter": q,
                            "kpi": kpi,
                            "raw_value": raw_str,
                        }
                    )
                    warnings.append(
                        f"INVALID NUMERIC VALUE: Non-numeric value '{raw_str}' for {kpi} in row {idx+1} ({b}, {q}). Treated as missing (NaN)."
                    )

    # Safely convert KPI columns to numeric (empty / invalid become np.nan, never 0)
    for kpi in KPIS:
        df[kpi] = pd.to_numeric(df[kpi], errors="coerce")

    # 6. Audit missing values and incomplete records
    total_rows = len(df)
    missing_by_col = {kpi: int(df[kpi].isna().sum()) for kpi in KPIS}

    # Identify banks with any missing KPI values
    incomplete_banks: Dict[str, List[str]] = {}
    for _, row in df.iterrows():
        b = row["bank"]
        missing_kpis = [kpi for kpi in KPIS if pd.isna(row[kpi])]
        if missing_kpis:
            incomplete_banks.setdefault(b, []).extend(missing_kpis)
            incomplete_banks[b] = sorted(list(set(incomplete_banks[b])))

    # Identify quarters present
    quarters_present = list(dict.fromkeys(df["quarter"].tolist()))
    banks_present = sorted(list(dict.fromkeys(df["bank"].tolist())))

    # Generate explicit warnings for missing data
    if missing_by_col["credit_cost_pct"] > 0:
        warnings.append(
            f"Credit Cost is missing for {missing_by_col['credit_cost_pct']} of {total_rows} bank records."
        )
    if missing_by_col["loan_growth_yoy_pct"] > 0:
        warnings.append(
            f"Loan Growth is missing for {missing_by_col['loan_growth_yoy_pct']} of {total_rows} bank records."
        )
    if missing_by_col["gnpa_pct"] > 0:
        warnings.append(
            f"Gross NPA is missing for {missing_by_col['gnpa_pct']} of {total_rows} bank records."
        )

    for b, m_list in incomplete_banks.items():
        warnings.append(f"Institution '{b}' has incomplete data for: {', '.join(m_list)}.")

    # 7. URL and Citation Source Audits
    url_audit: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        url = row["source_url"]
        page = row["source_page"]
        b = row["bank"]
        q = row["quarter"]
        valid_url = is_valid_url(url)
        classification = classify_source_verification(url, page)

        if not valid_url:
            warnings.append(f"Invalid or missing URL for {b} ({q}): '{url}'")

        if classification["is_general_landing"]:
            warnings.append(
                f"Source URL for {b} ({q}) points to a general landing page rather than a direct filing PDF."
            )

        if classification["needs_verification"]:
            warnings.append(f"Citation for {b} ({q}) is unverified: '{page}'.")

        url_audit.append(
            {
                "bank": b,
                "quarter": q,
                "url": url,
                "is_valid_url": valid_url,
                "page_note": page,
                **classification,
            }
        )

    audit_summary = {
        "total_rows": total_rows,
        "banks_present": banks_present,
        "quarters_present": quarters_present,
        "missing_by_column": missing_by_col,
        "incomplete_banks": incomplete_banks,
        "duplicate_records": duplicate_records,
        "invalid_numeric_entries": invalid_numeric_entries,
        "warnings": warnings,
        "url_audit": url_audit,
        "has_missing_data": any(v > 0 for v in missing_by_col.values()),
    }

    return df, audit_summary


def compute_peer_comparison(
    df: pd.DataFrame, target_bank: str, min_peers: int = DEFAULT_MIN_PEERS
) -> Dict[str, Any]:
    """
    Compares the target bank against its peer group on a quarterly basis:
    - Target bank is strictly excluded from its own peer median.
    - Dynamically selects all other institutions as peers for that quarter.
    - Computes peer median using only valid, non-null numeric values.
    - Enforces a minimum quorum of valid peer banks; if fewer than min_peers exist,
      flags the result as 'Insufficient data' rather than fabricating a median.
    - Computes target-minus-peer-median gap (target - peer_median) in percentage points (pp).
    """
    target_clean = target_bank.strip()
    available_banks = sorted(df["bank"].unique().tolist())

    # Case-insensitive matching fallback for target_bank
    matched_bank = next((b for b in available_banks if b.lower() == target_clean.lower()), None)
    if not matched_bank:
        raise ValueError(
            f"Configured TARGET bank '{target_bank}' was not found in dataset. Available banks: {available_banks}"
        )
    target_bank = matched_bank

    quarters = list(dict.fromkeys(df["quarter"].tolist()))
    quarterly_results: List[Dict[str, Any]] = []

    for q in quarters:
        q_df = df[df["quarter"] == q]
        target_rows = q_df[q_df["bank"] == target_bank]
        peer_rows = q_df[q_df["bank"] != target_bank]

        if target_rows.empty:
            continue

        target_row = target_rows.iloc[0]
        q_res: Dict[str, Any] = {
            "quarter": q,
            "target_bank": target_bank,
            "target_source_url": target_row["source_url"],
            "target_source_page": target_row["source_page"],
            "total_peers_in_quarter": len(peer_rows),
            "kpis": {},
        }

        for kpi in KPIS:
            target_val = target_row[kpi]
            target_is_valid = pd.notnull(target_val)

            # Filter valid numeric peer values strictly excluding target bank
            valid_peer_series = peer_rows[kpi].dropna()
            valid_peer_count = len(valid_peer_series)
            peer_names_used = peer_rows.loc[valid_peer_series.index, "bank"].tolist()

            if not target_is_valid:
                status = "INSUFFICIENT_DATA"
                reason = f"Target value for {KPI_DISPLAY_NAMES[kpi]} is missing."
                peer_median = (
                    float(np.median(valid_peer_series))
                    if valid_peer_count >= min_peers
                    else None
                )
                gap = None
            elif valid_peer_count < min_peers:
                status = "INSUFFICIENT_DATA"
                reason = (
                    f"Only {valid_peer_count} valid peer bank(s) available with reported {KPI_DISPLAY_NAMES[kpi]}; "
                    f"requires at least {min_peers} peers for a valid median."
                )
                peer_median = None
                gap = None
            else:
                status = "VALID"
                reason = None
                peer_median = float(np.median(valid_peer_series))
                gap = round(float(target_val) - peer_median, 4)

            q_res["kpis"][kpi] = {
                "target_value": float(target_val) if target_is_valid else None,
                "peer_median": peer_median,
                "gap": gap,
                "gap_unit": "pp",  # Explicitly percentage points
                "valid_peer_count": valid_peer_count,
                "peer_names_used": peer_names_used,
                "status": status,
                "reason": reason,
            }

        quarterly_results.append(q_res)

    return {
        "target_bank": target_bank,
        "quarters": quarters,
        "quarterly_comparisons": quarterly_results,
    }


def compute_analytical_signals(
    comparison: Dict[str, Any],
    df_raw: pd.DataFrame,
    gnpa_change_threshold_pp: float = DEFAULT_GNPA_CHANGE_THRESHOLD_PP,
) -> Dict[str, Any]:
    """
    Computes transparent, explainable analytical signals:
    1. Loan-growth divergence: (loan growth gap) - (credit cost gap) in percentage points.
       Computed ONLY when both values are available.
    2. Asset-quality signal: Flags quarters where target loan growth is above peer median
       AND target GNPA has increased versus previous comparable quarter.
    3. Change-point detection: CUSUM-style change-point detection; handles small datasets honestly.
    4. Peer counterargument: Checks whether peers show a similar direction of change.
    5. Falsification condition: Formulates a measurable numeric rule to falsify the hypothesis.
    6. Non-Causation Disclaimer: Explicitly separates observed correlation from causal proof.
    """
    target_bank = comparison["target_bank"]
    q_comparisons = comparison["quarterly_comparisons"]

    divergence_series: List[Dict[str, Any]] = []
    asset_quality_signals: List[Dict[str, Any]] = []

    prev_target_gnpa: Optional[float] = None
    prev_quarter_name: Optional[str] = None

    for q_item in q_comparisons:
        q = q_item["quarter"]
        kpis = q_item["kpis"]

        # 1. Loan-growth divergence
        lg_info = kpis["loan_growth_yoy_pct"]
        cc_info = kpis["credit_cost_pct"]

        if lg_info["status"] == "VALID" and cc_info["status"] == "VALID":
            lg_gap = lg_info["gap"]
            cc_gap = cc_info["gap"]
            divergence_val = round(lg_gap - cc_gap, 4)
            div_status = "VALID"
            div_reason = None
        else:
            divergence_val = None
            div_status = "INSUFFICIENT_DATA"
            reasons = []
            if lg_info["status"] != "VALID":
                reasons.append(f"Loan Growth Gap: {lg_info['reason']}")
            if cc_info["status"] != "VALID":
                reasons.append(f"Credit Cost Gap: {cc_info['reason']}")
            div_reason = "; ".join(reasons)

        divergence_series.append(
            {
                "quarter": q,
                "divergence": divergence_val,
                "loan_growth_gap": lg_info["gap"],
                "credit_cost_gap": cc_info["gap"],
                "status": div_status,
                "reason": div_reason,
            }
        )

        # 2. Asset-quality signal
        gnpa_info = kpis["gnpa_pct"]
        curr_target_gnpa = gnpa_info["target_value"]
        lg_gap = lg_info["gap"]

        aq_flag = False
        aq_explanation = ""

        if lg_info["status"] != "VALID":
            aq_explanation = "Loan growth gap is unavailable or has insufficient peer data."
        elif lg_gap is None or lg_gap <= 0:
            aq_explanation = f"Loan growth gap ({lg_gap} pp) is not above peer median."
        elif curr_target_gnpa is None:
            aq_explanation = "Target GNPA value is missing."
        elif prev_target_gnpa is None:
            # First or solitary quarter
            gnpa_gap = gnpa_info.get("gap")
            aq_flag = False
            gap_str = f"{gnpa_gap:+.2f} pp" if gnpa_gap is not None else "unavailable"
            aq_explanation = (
                f"Initial/solitary reporting period ({q}). Target loan growth gap is elevated (+{lg_gap:.2f} pp), "
                f"and GNPA gap is {gap_str} vs peers, but prior-quarter comparison is not available "
                "to confirm a rising trend."
            )
        else:
            gnpa_diff = curr_target_gnpa - prev_target_gnpa
            if gnpa_diff > gnpa_change_threshold_pp:
                aq_flag = True
                aq_explanation = (
                    f"TRIGGERED: Loan growth is above peer median (gap = +{lg_gap:.2f} pp) and GNPA increased "
                    f"by +{gnpa_diff:.2f} percentage points (from {prev_target_gnpa:.2f}% in {prev_quarter_name} to {curr_target_gnpa:.2f}% in {q}, "
                    f"exceeding the {gnpa_change_threshold_pp:.2f} pp threshold)."
                )
            else:
                aq_explanation = (
                    f"NOT TRIGGERED: Loan growth is above peer median (gap = +{lg_gap:.2f} pp), but GNPA did not increase "
                    f"beyond threshold (changed by {gnpa_diff:+.2f} pp vs prior quarter)."
                )

        asset_quality_signals.append(
            {
                "quarter": q,
                "triggered": aq_flag,
                "explanation": aq_explanation,
                "current_target_gnpa": curr_target_gnpa,
                "prev_target_gnpa": prev_target_gnpa,
                "loan_growth_gap": lg_gap,
            }
        )

        if curr_target_gnpa is not None:
            prev_target_gnpa = curr_target_gnpa
            prev_quarter_name = q

    # 3. Change-point detection (CUSUM style)
    # A valid CUSUM detector requires a meaningful historical sequence (>= 3 sequential points)
    valid_divergence_vals = [
        item["divergence"]
        for item in divergence_series
        if item["divergence"] is not None
    ]

    if len(valid_divergence_vals) < 3:
        change_point_res = {
            "has_change_point": False,
            "change_point_quarter": None,
            "change_point_index": None,
            "status": "INSUFFICIENT_DATA",
            "explanation": (
                f"Insufficient historical periods ({len(valid_divergence_vals)} valid divergence observation(s) available; "
                "minimum 3 sequential observations required for CUSUM change-point detection). "
                "Change point was not forced."
            ),
        }
    else:
        # Standard CUSUM detection
        mu = float(np.mean(valid_divergence_vals))
        sigma = float(np.std(valid_divergence_vals, ddof=1)) if len(valid_divergence_vals) > 1 else 0.0
        threshold = sigma if sigma > 0 else 1.0

        cusum = []
        running_s = 0.0
        change_idx: Optional[int] = None

        for idx, val in enumerate(valid_divergence_vals):
            running_s += (val - mu)
            cusum.append(round(running_s, 4))
            if change_idx is None and abs(running_s) >= threshold and idx > 0:
                change_idx = idx

        if change_idx is not None:
            valid_quarters = [
                item["quarter"]
                for item in divergence_series
                if item["divergence"] is not None
            ]
            change_point_res = {
                "has_change_point": True,
                "change_point_quarter": valid_quarters[change_idx],
                "change_point_index": change_idx,
                "status": "DETECTED",
                "explanation": (
                    f"Structural divergence shift detected at {valid_quarters[change_idx]} "
                    f"(cumulative deviation exceeded threshold of ±{threshold:.3f})."
                ),
            }
        else:
            change_point_res = {
                "has_change_point": False,
                "change_point_quarter": None,
                "change_point_index": None,
                "status": "NO_CHANGE_POINT",
                "explanation": "CUSUM deviations remained within standard statistical bounds (no structural shift detected).",
            }

    # 4. Peer counterargument & sectoral movement analysis
    all_quarters = comparison["quarters"]
    peers_df = df_raw[df_raw["bank"] != target_bank]

    if len(all_quarters) > 1:
        first_q = all_quarters[0]
        last_q = all_quarters[-1]
        first_peer_gnpa = peers_df[peers_df["quarter"] == first_q]["gnpa_pct"].median()
        last_peer_gnpa = peers_df[peers_df["quarter"] == last_q]["gnpa_pct"].median()

        if pd.notnull(first_peer_gnpa) and pd.notnull(last_peer_gnpa):
            peer_gnpa_change = round(last_peer_gnpa - first_peer_gnpa, 3)
            if peer_gnpa_change > 0.05:
                counterargument = (
                    f"Sectoral Counterargument: Peer median GNPA also increased by +{peer_gnpa_change:.2f} pp "
                    f"between {first_q} and {last_q}. This suggests broader macroeconomic or regulatory headwinds "
                    "rather than purely bank-specific underwriting degradation."
                )
                is_idiosyncratic = False
            else:
                counterargument = (
                    f"Idiosyncratic Signal: Peer median GNPA remained stable or decreased (Δ = {peer_gnpa_change:+.2f} pp), "
                    "suggesting that relative asset-quality variances are institution-specific."
                )
                is_idiosyncratic = True
        else:
            counterargument = "Insufficient historical peer coverage to determine direction of sectoral change."
            is_idiosyncratic = None
    else:
        counterargument = (
            f"Cross-Sectional Observation Only: The current dataset contains a single reporting period ({all_quarters[0]}). "
            "Direction of historical change across time cannot be evaluated for peers or the target bank without multi-quarter data. "
            "Observed peer gaps represent a point-in-time cross-sectional snapshot, not a confirmed trend."
        )
        is_idiosyncratic = None

    # 5. Falsification condition
    falsification_condition = (
        f"Hypothesis Falsification Rule (Measurable Popperian Criteria): "
        f"The relative loan-growth risk hypothesis for {target_bank} would be falsified or rejected if: "
        f"(1) {target_bank}'s loan-growth gap returns to <= 0.00 pp (at or below peer median) for two consecutive comparable quarters, "
        f"OR (2) its reported credit cost gap rises to eliminate the growth-risk spread (credit cost gap >= loan growth gap), "
        f"OR (3) verified peer data demonstrates that peer institutions expanded in the same asset classes with comparable GNPA trajectories, "
        f"OR (4) the outperformance is fully accounted for by low-risk overseas FCNR(B) lending rather than uncollateralized domestic credit."
    )

    # 6. Strongest valid signal determination
    strongest_signal = identify_strongest_signal(comparison, divergence_series, asset_quality_signals)

    # 7. Evidence strength rating
    evidence_strength = evaluate_evidence_strength(df_raw, comparison, is_idiosyncratic)

    return {
        "divergence_series": divergence_series,
        "asset_quality_signals": asset_quality_signals,
        "change_point": change_point_res,
        "counterargument": counterargument,
        "falsification_condition": falsification_condition,
        "strongest_signal": strongest_signal,
        "evidence_strength": evidence_strength,
        "non_causation_disclaimer": (
            "IMPORTANT: Observed statistical anomalies and peer-relative gaps are screening indicators only. "
            "They do NOT establish causation, prove aggressive underwriting, or demonstrate financial distress."
        ),
    }


def identify_strongest_signal(
    comparison: Dict[str, Any],
    divergence_series: List[Dict[str, Any]],
    asset_quality_signals: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Synthesizes the single strongest valid candidate discovery statement, or states clearly that data is insufficient.
    Never hallucinates or presents unverified figures as confirmed facts.
    """
    target_bank = comparison["target_bank"]
    q_items = comparison["quarterly_comparisons"]

    if not q_items:
        return {
            "title": "No Reporting Periods Found",
            "summary": "The input dataset contains no valid quarters for analysis.",
            "is_valid": False,
        }

    latest_q = q_items[-1]
    q_name = latest_q["quarter"]
    kpis = latest_q["kpis"]

    lg_info = kpis["loan_growth_yoy_pct"]
    gnpa_info = kpis["gnpa_pct"]
    cc_info = kpis["credit_cost_pct"]

    # Check if target itself has missing data
    if lg_info["target_value"] is None and gnpa_info["target_value"] is None:
        return {
            "title": f"Incomplete Reporting for {target_bank}",
            "summary": f"All evaluated KPIs for {target_bank} are missing or unreleased for {q_name}. Peer gap analysis cannot be calculated.",
            "is_valid": False,
            "metric": None,
            "gap": None,
        }

    # Check loan growth outperformance
    if lg_info["status"] == "VALID" and lg_info["gap"] is not None and lg_info["gap"] > 0:
        gap_val = lg_info["gap"]
        target_val = lg_info["target_value"]
        peer_med = lg_info["peer_median"]
        peer_count = lg_info["valid_peer_count"]

        cc_note = (
            "Credit Cost gap cannot be evaluated because target credit cost is missing from the source dataset."
            if cc_info["status"] != "VALID"
            else f"Credit Cost gap is {cc_info['gap']:+.2f} pp."
        )

        gnpa_note = (
            f"Gross NPA gap is {gnpa_info['gap']:+.2f} pp vs peer median ({gnpa_info['target_value']:.2f}% vs {gnpa_info['peer_median']:.2f}%)."
            if gnpa_info["status"] == "VALID"
            else "Gross NPA gap has insufficient data."
        )

        return {
            "title": f"Elevated Loan Growth (+{gap_val:.2f} pp vs Peer Median)",
            "summary": (
                f"In {q_name}, {target_bank} reported year-on-year loan growth of {target_val:.1f}%, "
                f"outpacing the peer median of {peer_med:.1f}% by +{gap_val:.2f} percentage points across {peer_count} valid peer institutions. "
                f"{gnpa_note} {cc_note}"
            ),
            "is_valid": True,
            "metric": "loan_growth_yoy_pct",
            "gap": gap_val,
        }

    # Check if loan growth is below peer median
    if lg_info["status"] == "VALID" and lg_info["gap"] is not None and lg_info["gap"] <= 0:
        gap_val = lg_info["gap"]
        target_val = lg_info["target_value"]
        peer_med = lg_info["peer_median"]
        peer_count = lg_info["valid_peer_count"]

        return {
            "title": f"Conservative / Slower Loan Growth ({gap_val:+.2f} pp vs Peer Median)",
            "summary": (
                f"In {q_name}, {target_bank} reported year-on-year loan growth of {target_val:.1f}%, "
                f"which trails the peer median of {peer_med:.1f}% by {abs(gap_val):.2f} percentage points across {peer_count} valid peer institutions."
            ),
            "is_valid": True,
            "metric": "loan_growth_yoy_pct",
            "gap": gap_val,
        }

    return {
        "title": "Insufficient Valid Peer Signals",
        "summary": "Data coverage across target and peers is insufficient to confirm a statistically robust relative anomaly.",
        "is_valid": False,
        "metric": None,
        "gap": None,
    }


def evaluate_evidence_strength(
    df_raw: pd.DataFrame, comparison: Dict[str, Any], is_idiosyncratic: Optional[bool]
) -> Dict[str, Any]:
    """
    Evaluates evidence strength based on simple, objective rules:
    - Data completeness (absence of missing KPI values).
    - Number of independent source URLs cited.
    - Number of quarters analyzed (time-series depth).
    - Citation verification status.

    States clearly that this is an empirical tracking heuristic, NOT a statistically
    validated confidence score.
    """
    total_docs = df_raw["source_url"].nunique()
    total_rows = len(df_raw)
    missing_cells = int(df_raw[KPIS].isna().sum().sum())
    total_quarters = len(comparison["quarters"])

    # Check if any citation is flagged as unverified
    has_unverified_sources = any(
        "still to verify" in str(page).lower() or "not yet verified" in str(page).lower()
        for page in df_raw["source_page"]
    )

    score = 0
    reasons: List[str] = []

    # Criterion 1: Source document depth
    if total_docs >= 3:
        score += 1
        reasons.append(f"Referenced across {total_docs} distinct source URLs.")
    else:
        reasons.append(f"Limited source document depth ({total_docs} distinct URLs).")

    # Criterion 2: Completeness and time-series depth
    if total_quarters >= 4 and missing_cells == 0:
        score += 1
        reasons.append(f"Robust {total_quarters}-quarter unbroken time series with 0 missing cells.")
    else:
        reasons.append(
            f"Dataset spans {total_quarters} quarter(s) with {missing_cells} missing KPI value(s) across {total_rows} rows."
        )

    # Criterion 3: Citation verification status
    if not has_unverified_sources:
        score += 1
        reasons.append("All cited source documents point to verified primary filings.")
    else:
        reasons.append(
            "One or more citations point to general landing pages or note that direct page numbers are still to verify."
        )

    # Classification
    if score == 3:
        label = "HIGH"
        color = "#10b981"
    elif score == 2:
        label = "MEDIUM"
        color = "#f59e0b"
    else:
        label = "LOW"
        color = "#ef4444"

    return {
        "score": score,
        "max_score": 3,
        "label": label,
        "color": color,
        "reasons": reasons,
        "disclaimer": (
            "Evidence strength is a rule-based data completeness heuristic based on source diversity, "
            "time-series depth, and missing cell penalties. It is not a statistical probability or formal confidence interval."
        ),
    }


def analyze_all_banks(
    df: pd.DataFrame, min_peers: int = DEFAULT_MIN_PEERS
) -> Dict[str, Dict[str, Any]]:
    """
    Runs complete peer comparison and analytical signals for every bank present in the dataset.
    Used for multi-target analysis and client-side bank switching in reports.
    """
    banks = sorted(df["bank"].unique().tolist())
    all_results: Dict[str, Dict[str, Any]] = {}

    for b in banks:
        comp = compute_peer_comparison(df, target_bank=b, min_peers=min_peers)
        sigs = compute_analytical_signals(comp, df)
        all_results[b] = {
            "comparison": comp,
            "signals": sigs,
        }

    return all_results
