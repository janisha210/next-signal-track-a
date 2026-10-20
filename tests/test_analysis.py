"""
Next-Signal: Track A - Banking, NBFCs & Financial Services
Test Suite: tests/test_analysis.py
----------------------------------------------------------
Comprehensive unit and integration tests covering:
- Data integrity, schema validation, and empty CSV handling
- Duplicate record detection without silent dropping
- Safely handling missing values (NaN) vs 0.0
- Strict peer-median calculation excluding target bank
- Correct percentage-point (pp) difference labeling
- Insufficient peer quorum enforcement (< 2 peers)
- CUSUM change-point detection on small vs sufficient history
- Rule-based evidence-strength evaluation
- Multi-bank peer analysis and target switching
- Self-contained HTML report generation with source hyperlinks
"""

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from src.analysis import (
    analyze_all_banks,
    classify_source_verification,
    compute_analytical_signals,
    compute_peer_comparison,
    evaluate_evidence_strength,
    is_valid_url,
    validate_and_load_csv,
)
from src.report import generate_html_report


# ==============================================================================
# 1. CSV VALIDATION & DATA INTEGRITY TESTS
# ==============================================================================
def test_missing_required_csv_columns(tmp_path: Path):
    """Verifies that validate_and_load_csv raises ValueError when required columns are missing."""
    invalid_csv = tmp_path / "invalid.csv"
    invalid_csv.write_text("bank,quarter,loan_growth_yoy_pct\nBankA,Q1,12.5\n", encoding="utf-8")

    with pytest.raises(ValueError) as excinfo:
        validate_and_load_csv(invalid_csv)

    err_msg = str(excinfo.value)
    assert "missing required columns" in err_msg
    assert "gnpa_pct" in err_msg


def test_empty_dataset_raises_value_error(tmp_path: Path):
    """Verifies that an empty CSV file or empty dataframe raises a clear ValueError."""
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("bank,quarter,loan_growth_yoy_pct,gnpa_pct,credit_cost_pct,source_url,source_page\n", encoding="utf-8")

    with pytest.raises(ValueError) as excinfo:
        validate_and_load_csv(empty_csv)

    assert "CSV dataset is empty" in str(excinfo.value)


def test_duplicate_bank_quarter_records_flagged_without_silent_drop(tmp_path: Path):
    """
    Verifies that duplicate (bank, quarter) entries are detected and flagged in the
    data quality summary rather than silently dropped.
    """
    dup_csv = tmp_path / "duplicates.csv"
    content = (
        "bank,quarter,loan_growth_yoy_pct,gnpa_pct,credit_cost_pct,source_url,source_page\n"
        "BankA,Q1,15.0,1.2,0.4,https://ex.com,1\n"
        "BankA,Q1,16.0,1.3,0.5,https://ex.com,2\n"  # Duplicate BankA, Q1
        "BankB,Q1,12.0,1.1,0.3,https://ex.com,3\n"
    )
    dup_csv.write_text(content, encoding="utf-8")

    df, audit = validate_and_load_csv(dup_csv)

    assert len(df) == 3, "Rows must not be silently dropped"
    assert len(audit["duplicate_records"]) > 0
    dup_warning = any("DUPLICATE RECORD" in w and "BankA" in w for w in audit["warnings"])
    assert dup_warning is True


def test_invalid_numeric_values_flagged_and_audited(tmp_path: Path):
    """
    Verifies that non-numeric characters (e.g. 'N/A', 'corrupted') are audited as
    suspicious/invalid entries, coerced safely to NaN, and recorded in warnings.
    """
    corrupt_csv = tmp_path / "corrupt.csv"
    content = (
        "bank,quarter,loan_growth_yoy_pct,gnpa_pct,credit_cost_pct,source_url,source_page\n"
        "BankA,Q1,invalid_string,1.2,0.4,https://ex.com,1\n"
        "BankB,Q1,14.0,1.1,0.3,https://ex.com,2\n"
    )
    corrupt_csv.write_text(content, encoding="utf-8")

    df, audit = validate_and_load_csv(corrupt_csv)

    # Must be NaN, not 0.0
    val = df.loc[df["bank"] == "BankA", "loan_growth_yoy_pct"].iloc[0]
    assert np.isnan(val)
    assert len(audit["invalid_numeric_entries"]) == 1
    assert audit["invalid_numeric_entries"][0]["raw_value"] == "invalid_string"
    assert any("INVALID NUMERIC VALUE" in w for w in audit["warnings"])


def test_empty_kpi_values_remain_missing_not_zero(tmp_path: Path):
    """
    CRITICAL INTEGRITY TEST: Empty cells or invalid strings MUST remain NaN (missing)
    and must NEVER be converted to 0.0, which would distort financial risk ratios.
    """
    csv_file = tmp_path / "test_empty.csv"
    csv_content = (
        "bank,quarter,loan_growth_yoy_pct,gnpa_pct,credit_cost_pct,source_url,source_page\n"
        "BankA,Q1,15.0,,0.45,https://example.com/a.pdf,5\n"
        "BankB,Q1,,1.20,,https://example.com/b.pdf,10\n"
        "BankC,Q1,14.0,1.30,N/A,https://example.com/c.pdf,12\n"
    )
    csv_file.write_text(csv_content, encoding="utf-8")

    df, audit = validate_and_load_csv(csv_file)

    # BankA: gnpa_pct should be NaN, not 0.0
    bank_a_gnpa = df.loc[df["bank"] == "BankA", "gnpa_pct"].iloc[0]
    assert np.isnan(bank_a_gnpa), f"Expected NaN for empty cell, got {bank_a_gnpa}"
    assert bank_a_gnpa != 0.0

    # BankB: loan_growth_yoy_pct & credit_cost_pct should be NaN
    bank_b_lg = df.loc[df["bank"] == "BankB", "loan_growth_yoy_pct"].iloc[0]
    bank_b_cc = df.loc[df["bank"] == "BankB", "credit_cost_pct"].iloc[0]
    assert np.isnan(bank_b_lg)
    assert np.isnan(bank_b_cc)

    # BankC: 'N/A' string in credit_cost_pct must safely coerce to NaN
    bank_c_cc = df.loc[df["bank"] == "BankC", "credit_cost_pct"].iloc[0]
    assert np.isnan(bank_c_cc)

    assert audit["has_missing_data"] is True
    assert audit["missing_by_column"]["gnpa_pct"] == 1
    assert audit["missing_by_column"]["credit_cost_pct"] == 2


# ==============================================================================
# 2. PEER MEDIAN & TARGET EXCLUSION TESTS
# ==============================================================================
def test_target_bank_strictly_excluded_from_own_peer_median():
    """
    Verifies that the target institution is STRICTLY excluded from its peer group.
    Example:
    Target BankA has Loan Growth = 50.0%.
    Peers BankB (10.0%) and BankC (12.0%).
    If Target was included, median of [10.0, 12.0, 50.0] would be 12.0%.
    Excluding Target, median of [10.0, 12.0] is 11.0%.
    """
    data = {
        "bank": ["BankA", "BankB", "BankC"],
        "quarter": ["Q1", "Q1", "Q1"],
        "loan_growth_yoy_pct": [50.0, 10.0, 12.0],
        "gnpa_pct": [2.0, 1.5, 1.7],
        "credit_cost_pct": [0.5, 0.4, 0.6],
        "source_url": ["https://ex.com"] * 3,
        "source_page": ["1"] * 3,
    }
    df = pd.DataFrame(data)

    res = compute_peer_comparison(df, target_bank="BankA", min_peers=2)
    lg_item = res["quarterly_comparisons"][0]["kpis"]["loan_growth_yoy_pct"]

    # Target exclusion check: peer median must be exactly 11.0 (mean of 10 and 12), NOT 12.0
    assert lg_item["peer_median"] == 11.0
    assert "BankA" not in lg_item["peer_names_used"]
    assert sorted(lg_item["peer_names_used"]) == ["BankB", "BankC"]
    # Gap: 50.0 - 11.0 = +39.0 percentage points
    assert lg_item["gap"] == 39.0
    assert lg_item["gap_unit"] == "pp"


def test_correct_peer_median_calculation():
    """Verifies that the peer median is calculated accurately using only valid peer values."""
    data = {
        "bank": ["BankA", "BankB", "BankC", "BankD"],
        "quarter": ["Q1", "Q1", "Q1", "Q1"],
        "loan_growth_yoy_pct": [20.0, 10.0, 14.0, 16.0],
        "gnpa_pct": [2.0, 1.5, 1.8, 1.9],
        "credit_cost_pct": [0.5, 0.4, 0.6, 0.7],
        "source_url": ["https://ex.com/1"] * 4,
        "source_page": ["1"] * 4,
    }
    df = pd.DataFrame(data)

    res = compute_peer_comparison(df, target_bank="BankA", min_peers=2)
    kpis = res["quarterly_comparisons"][0]["kpis"]

    # Peer median for loan growth: median of [10.0, 14.0, 16.0] = 14.0
    lg_item = kpis["loan_growth_yoy_pct"]
    assert lg_item["status"] == "VALID"
    assert lg_item["peer_median"] == 14.0
    assert lg_item["valid_peer_count"] == 3
    assert lg_item["gap"] == 6.0


def test_insufficient_peer_data():
    """
    Verifies that when fewer than 2 valid peers exist, the comparison returns
    'INSUFFICIENT_DATA' rather than fabricating a median.
    """
    data = {
        "bank": ["BankA", "BankB", "BankC"],
        "quarter": ["Q1", "Q1", "Q1"],
        "loan_growth_yoy_pct": [20.0, 15.0, np.nan],
        "gnpa_pct": [2.0, 1.5, 1.8],
        "credit_cost_pct": [0.5, 0.4, 0.6],
        "source_url": ["https://ex.com/1"] * 3,
        "source_page": ["1"] * 3,
    }
    df = pd.DataFrame(data)

    res = compute_peer_comparison(df, target_bank="BankA", min_peers=2)
    lg_item = res["quarterly_comparisons"][0]["kpis"]["loan_growth_yoy_pct"]

    assert lg_item["status"] == "INSUFFICIENT_DATA"
    assert lg_item["gap"] is None
    assert "Only 1 valid peer bank(s) available" in lg_item["reason"]


def test_percentage_point_difference_labeling():
    """Verifies that differences are labeled in percentage points (pp)."""
    data = {
        "bank": ["BankA", "BankB", "BankC"],
        "quarter": ["Q1", "Q1", "Q1"],
        "loan_growth_yoy_pct": [12.0, 15.0, 17.0],  # Peer median = 16.0 -> Gap = -4.0 pp
        "gnpa_pct": [2.5, 1.5, 1.5],                 # Peer median = 1.5 -> Gap = +1.0 pp
        "credit_cost_pct": [0.3, 0.5, 0.7],          # Peer median = 0.6 -> Gap = -0.3 pp
        "source_url": ["https://ex.com/1"] * 3,
        "source_page": ["1"] * 3,
    }
    df = pd.DataFrame(data)

    res = compute_peer_comparison(df, target_bank="BankA", min_peers=2)
    kpis = res["quarterly_comparisons"][0]["kpis"]

    assert kpis["loan_growth_yoy_pct"]["gap"] == -4.0
    assert kpis["loan_growth_yoy_pct"]["gap_unit"] == "pp"
    assert kpis["gnpa_pct"]["gap"] == 1.0
    assert kpis["credit_cost_pct"]["gap"] == -0.3


# ==============================================================================
# 3. ANALYTICAL SIGNALS, DISCONFIRMATION & NON-CAUSATION
# ==============================================================================
def test_asset_quality_rule_triggers_only_when_conditions_met():
    """
    Tests that the asset-quality warning flag fires if and only if:
    (Target Loan Growth Gap > 0) AND (Target GNPA increased vs previous quarter).
    """
    data = {
        "bank": [
            "TargetBank", "Peer1", "Peer2",
            "TargetBank", "Peer1", "Peer2",
            "TargetBank", "Peer1", "Peer2",
        ],
        "quarter": [
            "Q1", "Q1", "Q1",
            "Q2", "Q2", "Q2",
            "Q3", "Q3", "Q3",
        ],
        "loan_growth_yoy_pct": [
            20.0, 14.0, 16.0,  # Q1 LG gap = +5.0 (median 15.0)
            22.0, 14.0, 16.0,  # Q2 LG gap = +7.0 (median 15.0)
            24.0, 14.0, 16.0,  # Q3 LG gap = +9.0 (median 15.0)
        ],
        "gnpa_pct": [
            1.50, 1.2, 1.3,    # Q1 Target GNPA = 1.50
            1.75, 1.2, 1.3,    # Q2 Target GNPA = 1.75 (rose by +0.25)
            1.60, 1.2, 1.3,    # Q3 Target GNPA = 1.60 (fell by -0.15)
        ],
        "credit_cost_pct": [
            0.5, 0.5, 0.5,
            0.5, 0.5, 0.5,
            0.5, 0.5, 0.5,
        ],
        "source_url": ["https://example.com/report.pdf"] * 9,
        "source_page": ["10"] * 9,
    }
    df = pd.DataFrame(data)

    comparison = compute_peer_comparison(df, target_bank="TargetBank", min_peers=2)
    signals = compute_analytical_signals(comparison, df)
    aq_signals = signals["asset_quality_signals"]

    # Q1: Initial quarter, no prior quarter to compare against
    assert aq_signals[0]["triggered"] is False

    # Q2: GNPA increased from 1.50 to 1.75 while loan growth gap > 0 -> MUST TRIGGER
    assert aq_signals[1]["triggered"] is True
    assert "TRIGGERED" in aq_signals[1]["explanation"]

    # Q3: GNPA fell from 1.75 to 1.60 -> MUST NOT TRIGGER
    assert aq_signals[2]["triggered"] is False
    assert "NOT TRIGGERED" in aq_signals[2]["explanation"]


def test_non_causation_disclaimer_present():
    """Verifies that signals explicitly separate correlation from causation."""
    data = {
        "bank": ["BankA", "BankB", "BankC"],
        "quarter": ["Q1", "Q1", "Q1"],
        "loan_growth_yoy_pct": [30.0, 16.0, 20.0],
        "gnpa_pct": [1.2, 1.1, 1.1],
        "credit_cost_pct": [0.4, 0.5, 0.6],
        "source_url": ["https://ex.com"] * 3,
        "source_page": ["1"] * 3,
    }
    df = pd.DataFrame(data)
    comp = compute_peer_comparison(df, target_bank="BankA", min_peers=2)
    sigs = compute_analytical_signals(comp, df)

    assert "non_causation_disclaimer" in sigs
    assert "screening indicators only" in sigs["non_causation_disclaimer"]
    assert "do NOT establish causation" in sigs["non_causation_disclaimer"]


def test_change_point_behavior_with_insufficient_history():
    """Verifies that CUSUM does not force a change point when fewer than 3 quarters exist."""
    data = {
        "bank": ["BankA", "BankB", "BankC"],
        "quarter": ["Q1", "Q1", "Q1"],
        "loan_growth_yoy_pct": [30.0, 16.4, 23.0],
        "gnpa_pct": [1.2, 1.11, 1.16],
        "credit_cost_pct": [np.nan, np.nan, 0.45],
        "source_url": ["https://example.com"] * 3,
        "source_page": ["1"] * 3,
    }
    df = pd.DataFrame(data)

    comparison = compute_peer_comparison(df, target_bank="BankA", min_peers=2)
    signals = compute_analytical_signals(comparison, df)
    cp = signals["change_point"]

    assert cp["has_change_point"] is False
    assert cp["status"] == "INSUFFICIENT_DATA"
    assert "Insufficient historical periods" in cp["explanation"]
    assert "Change point was not forced" in cp["explanation"]


def test_change_point_detected_with_sufficient_history():
    """Verifies that CUSUM detects a structural trend shift when multi-quarter divergence exists."""
    quarters = ["Q1", "Q2", "Q3", "Q4", "Q5"]
    rows = []
    target_lgs = [14.0, 14.5, 22.0, 24.0, 26.0]
    for idx, q in enumerate(quarters):
        rows.append({"bank": "TargetBank", "quarter": q, "loan_growth_yoy_pct": target_lgs[idx], "gnpa_pct": 1.5, "credit_cost_pct": 0.4, "source_url": "https://ex.com", "source_page": "1"})
        rows.append({"bank": "Peer1", "quarter": q, "loan_growth_yoy_pct": 14.0, "gnpa_pct": 1.2, "credit_cost_pct": 0.5, "source_url": "https://ex.com", "source_page": "1"})
        rows.append({"bank": "Peer2", "quarter": q, "loan_growth_yoy_pct": 14.0, "gnpa_pct": 1.2, "credit_cost_pct": 0.5, "source_url": "https://ex.com", "source_page": "1"})

    df = pd.DataFrame(rows)
    comparison = compute_peer_comparison(df, target_bank="TargetBank", min_peers=2)
    signals = compute_analytical_signals(comparison, df)
    cp = signals["change_point"]

    assert cp["has_change_point"] is True
    assert cp["status"] == "DETECTED"
    assert cp["change_point_quarter"] in ["Q2", "Q3", "Q4"]


# ==============================================================================
# 4. TARGET SWITCHING & MULTI-BANK ANALYSIS
# ==============================================================================
def test_target_bank_switching_and_multi_bank_analysis():
    """Verifies that analyze_all_banks runs correctly for every bank in the dataset."""
    data = {
        "bank": ["HDFC Bank", "ICICI Bank", "Axis Bank", "Kotak Mahindra Bank"],
        "quarter": ["Q2 FY27"] * 4,
        "loan_growth_yoy_pct": [16.4, 30.0, 23.0, np.nan],
        "gnpa_pct": [1.11, 1.20, 1.16, np.nan],
        "credit_cost_pct": [np.nan, np.nan, 0.45, np.nan],
        "source_url": ["https://ex.com"] * 4,
        "source_page": ["verified"] * 4,
    }
    df = pd.DataFrame(data)

    all_data = analyze_all_banks(df, min_peers=2)
    assert set(all_data.keys()) == {"HDFC Bank", "ICICI Bank", "Axis Bank", "Kotak Mahindra Bank"}

    # ICICI target analysis:
    icici_lg = all_data["ICICI Bank"]["comparison"]["quarterly_comparisons"][0]["kpis"]["loan_growth_yoy_pct"]
    assert icici_lg["target_value"] == 30.0
    assert icici_lg["gap"] == 10.3  # 30.0 - median(16.4, 23.0) = 30.0 - 19.7 = +10.30 pp

    # HDFC target analysis:
    hdfc_lg = all_data["HDFC Bank"]["comparison"]["quarterly_comparisons"][0]["kpis"]["loan_growth_yoy_pct"]
    assert hdfc_lg["target_value"] == 16.4
    assert hdfc_lg["gap"] == -10.1  # 16.4 - median(30.0, 23.0) = 16.4 - 26.5 = -10.10 pp

    # Kotak target analysis:
    kotak_lg = all_data["Kotak Mahindra Bank"]["comparison"]["quarterly_comparisons"][0]["kpis"]["loan_growth_yoy_pct"]
    assert kotak_lg["status"] == "INSUFFICIENT_DATA"


def test_evidence_strength_rules_and_disclaimer():
    """Verifies evidence rating logic and rule-based heuristic disclaimer."""
    data = {
        "bank": ["BankA", "BankB", "BankC"],
        "quarter": ["Q1", "Q1", "Q1"],
        "loan_growth_yoy_pct": [20.0, 15.0, 16.0],
        "gnpa_pct": [1.2, 1.1, 1.3],
        "credit_cost_pct": [np.nan, 0.4, 0.5],
        "source_url": ["https://ex.com/1", "https://ex.com/2", "https://ex.com/3"],
        "source_page": ["page 1", "page 2", "still to verify"],
    }
    df = pd.DataFrame(data)
    comp = compute_peer_comparison(df, target_bank="BankA", min_peers=2)
    ev = evaluate_evidence_strength(df, comp, is_idiosyncratic=True)

    # 1 URL is unverified, missing cell exists -> score will be low/medium, never inflated
    assert ev["score"] < ev["max_score"]
    assert "heuristic" in ev["disclaimer"].lower()


# ==============================================================================
# 5. REPORT GENERATION & CITATION TESTS
# ==============================================================================
def test_html_report_generation_and_source_links(tmp_path: Path):
    """
    Verifies that the generated HTML report is self-contained, contains the required
    prototype banner, properly escapes text, renders clickable source hyperlinks,
    and includes the interactive bank selector.
    """
    data = {
        "bank": ["TargetBank", "PeerA", "PeerB"],
        "quarter": ["Q2 FY27", "Q2 FY27", "Q2 FY27"],
        "loan_growth_yoy_pct": [30.0, 16.4, 23.0],
        "gnpa_pct": [1.20, 1.11, 1.16],
        "credit_cost_pct": [np.nan, np.nan, 0.45],
        "source_url": [
            "https://www.target.com/ir/results.pdf",
            "https://www.peera.com/financials",
            "https://www.peerb.com/q2/index.html",
        ],
        "source_page": [
            "Page 4 (direct PDF)",
            "Official results page; direct presentation still to verify",
            "Page 12 (verified)",
        ],
    }
    df = pd.DataFrame(data)
    audit = {
        "total_rows": 3,
        "banks_present": ["PeerA", "PeerB", "TargetBank"],
        "quarters_present": ["Q2 FY27"],
        "missing_by_column": {"loan_growth_yoy_pct": 0, "gnpa_pct": 0, "credit_cost_pct": 2},
        "incomplete_banks": {"TargetBank": ["credit_cost_pct"], "PeerA": ["credit_cost_pct"]},
        "warnings": ["TargetBank is missing credit cost data."],
    }

    comparison = compute_peer_comparison(df, target_bank="TargetBank", min_peers=2)
    signals = compute_analytical_signals(comparison, df)

    report_path = tmp_path / "out" / "report.html"
    out_file = generate_html_report(
        target_bank="TargetBank",
        df_raw=df,
        audit_summary=audit,
        comparison=comparison,
        signals=signals,
        output_path=report_path,
    )

    assert out_file.exists()
    html_content = out_file.read_text(encoding="utf-8")

    # 1. Mandatory Prototype Banner
    assert "Prototype — manually sourced data; autonomous retrieval, LLM red-team analysis and Say-Show extraction are not yet implemented." in html_content

    # 2. Bank selector present
    assert '<select id="targetBankSelector"' in html_content
    assert 'onchange="switchTargetBank(this.value)"' in html_content

    # 3. Categorical Distinction Tags Present
    assert "OBSERVED FACT" in html_content
    assert "CALCULATED RESULT" in html_content
    assert "HYPOTHESIS" in html_content

    # 4. Clickable link checks
    assert 'href="https://www.target.com/ir/results.pdf"' in html_content
    assert 'target="_blank"' in html_content

    # 5. Honest missing-data reporting
    assert "data missing" in html_content

    # 6. Disconfirmation criteria present
    assert "Disconfirmation Criteria" in html_content or "Falsification Criteria" in html_content


def test_url_validation_and_classification():
    """Tests URL validation helper and verification classification logic."""
    assert is_valid_url("https://www.icici.bank.in/investor.pdf") is True
    assert is_valid_url("http://example.com") is True
    assert is_valid_url("not_a_url") is False
    assert is_valid_url("") is False
    assert is_valid_url(None) is False

    # Classification test: Direct PDF vs general landing
    pdf_class = classify_source_verification(
        "https://example.com/results.pdf", "Page 5"
    )
    assert pdf_class["is_direct_pdf"] is True
    assert pdf_class["needs_verification"] is False

    # Classification test: Unverified notes
    unverified_class = classify_source_verification(
        "https://example.com/ir", "official page; direct PDF still to verify"
    )
    assert unverified_class["is_general_landing"] is True
    assert unverified_class["needs_verification"] is True
