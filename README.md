# Next Signal — The Say-Show Gap Engine
### Track A: Banking, Non-Banking Financial Companies (NBFCs) & Financial Services
**Hackathon:** Finding the Next Signal  
**Participant:** Janisha Sonigara  
**Prototype Standard:** Production-grade, deterministic quantitative screening engine with traceable public provenance.

---

## 1. Project Overview & Problem Statement

Financial institutions routinely present confident growth narratives in management discussions, earnings calls, and investor presentations. However, in credit-sensitive businesses, rapid balance-sheet expansion without corresponding provisioning or margin buffer creates an asymmetric tail risk known as the **Say-Show Gap**:
- **What Management Says:** "Prudent growth, rigorous underwriting standards, high-quality collateralized portfolio."
- **What the Financials Show:** Loan growth significantly outpacing peers, divergence between loan growth and credit provisioning, or subtle asset-quality deterioration.

**Next Signal** is a quantitative financial research prototype designed to systematically detect these peer-relative divergences using transparent, deterministic algorithms and traceable public evidence.

---

## 2. What the Current Prototype Actually Does

The current prototype is an operational **rule-based financial screening engine** that:
1. **Loads and audits manually curated public financial data** from bank quarterly results and investor presentations (`data/sample.csv`).
2. **Audits data integrity strictly:** Empty cells remain missing (`NaN`) and are **never** replaced with `0.0`. Suspicious or malformed inputs (duplicate bank-quarter records, non-numeric values) are surfaced in a structured audit log rather than silently dropped.
3. **Benchmarks any selected Target Bank** against its peer cluster on a quarterly basis:
   - The target bank is **strictly excluded** from its own peer median calculation.
   - Requires a strict quorum of at least **2 valid peer institutions** reporting numeric figures; otherwise flags the comparison as `Insufficient data` rather than fabricating a median.
   - Computes relative gaps as `Target Value − Peer Median` in explicit **percentage points (pp)**.
4. **Calculates growth-risk divergence and warning signals:**
   - **Loan Growth Divergence:** `(Loan Growth Gap) − (Credit Cost Gap)` in percentage points.
   - **Asset-Quality Signal:** Flags periods where loan growth outpaces peers while Gross NPA increases beyond configurable thresholds.
   - **CUSUM Change-Point Detection:** Evaluates structural shifts over time. Honestly refuses to declare change-points when sequential observations are insufficient ($\ge 3$ required).
5. **Generates an interactive, publication-grade HTML research dossier (`out/report.html`)**:
   - Includes a client-side **Target Bank Selector** allowing instant switching between **ICICI Bank**, **HDFC Bank**, **Axis Bank**, and **Kotak Mahindra Bank** without code edits or server reloads.
   - Categorizes information into **Observed Facts**, **Calculated Peer Results**, and **Candidate Hypotheses**.
   - Hyperlinks every financial figure directly to its primary public source.
   - Emits measurable **Popperian Falsification Criteria** and an un-inflated **Evidence Strength Rating**.

---

## 3. Architecture & Data Flow

```
+-----------------------------------------------------------------------------------+
| 1. DATA AUDIT & INGESTION (data/sample.csv)                                       |
|    - Schema validation (bank, quarter, loan_growth_yoy_pct, gnpa_pct, etc.)      |
|    - Duplicate bank-quarter detection (no silent drops)                           |
|    - Non-numeric value coercion to NaN with audit tracking                        |
|    - Primary source URL & page classification (Direct PDF vs Landing Page)        |
+-----------------------------------------+-----------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
| 2. DETERMINISTIC QUANTITATIVE BENCHMARKING (src/analysis.py)                      |
|    - Strict target exclusion from peer median                                     |
|    - Minimum 2-peer quorum check                                                  |
|    - Target Gap = Target - Peer Median (labeled in percentage points / pp)        |
|    - Growth-Risk Divergence = Loan Growth Gap - Credit Cost Gap                   |
|    - Configurable asset-quality & CUSUM change-point rules                        |
+-----------------------------------------+-----------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
| 3. DISCONFIRMATION & FALSIFICATION ENGINE (src/analysis.py)                       |
|    - Peer sectoral trend analysis (distinguish sector headwinds vs idiosyncratic) |
|    - Explicit Popperian falsification criteria                                    |
|    - Rule-based evidence strength scoring (source depth, time series, completeness) |
|    - Explicit non-causation disclaimers                                           |
+-----------------------------------------+-----------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
| 4. INTERACTIVE RESEARCH DOSSIER GENERATION (src/report.py -> out/report.html)     |
|    - Precomputed multi-bank payload for client-side target switching             |
|    - Responsive dark-mode styling with Chart.js visualizations                   |
|    - Clickable source provenance ledger with verification status tags             |
|    - Truth-in-data presentation (explicit 'data missing' tags)                    |
+-----------------------------------------------------------------------------------+
```

---

## 4. Project File Structure

```text
next-signal-track-a/
├── .env.example              # Environment configuration template
├── .gitignore                # Production ignore rules (caches, virtualenvs, credentials)
├── requirements.txt          # Minimal Python dependencies (pandas, numpy, scipy, pytest)
├── README.md                 # Complete project documentation and guide
├── DEMO.md                   # Step-by-step reproducible demonstration script
├── run.py                    # Primary application CLI entry point
├── configs/
│   └── feasibility_config.json # Source feasibility parameters from Phase 0
├── data/
│   ├── sample.csv            # Primary input dataset (Q2 FY27 audited records)
│   ├── sample_q2_fy27.csv    # Q2 FY27 backup copy
│   └── feasibility_results.json # Phase 0 empirical source retrieval results
├── out/
│   └── report.html           # Generated interactive HTML research dossier
├── reports/
│   ├── data_validation.md    # Institutional verification & discrepancy ledger
│   └── feasibility_report.md # Phase 0 source feasibility findings
├── src/
│   ├── __init__.py
│   ├── analysis.py           # Core quantitative engine, missing data audits & signals
│   └── report.py             # HTML dossier generator with interactive bank selector
└── tests/
    ├── __init__.py
    └── test_analysis.py      # Automated test suite (17 comprehensive tests)
```

---

## 5. Environment & System Requirements

- **Operating System:** Windows 10/11, macOS, or Linux
- **Python Version:** Python 3.11 or higher (Tested on Python 3.14.3)
- **Dependencies:**
  - `pandas >= 2.0.0` (DataFrames and missing value tracking)
  - `numpy >= 1.24.0` (Statistical arrays and medians)
  - `scipy >= 1.10.0` (Statistical thresholds)
  - `pytest >= 7.0.0` (Automated testing framework)

---

## 6. Windows PowerShell Setup & Execution

### Step 1: Open PowerShell and Navigate to Workspace
```powershell
cd c:\Users\Jainisha\Desktop\next-signal-track-a
```

### Step 2: Set Up Virtual Environment (Optional but Recommended)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Step 3: Install Required Dependencies
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Step 4: Run the Complete Automated Test Suite
```powershell
python -m pytest -v
```
*(All 17 tests will execute and pass in ~3 seconds).*

### Step 5: Run the Research Engine (Default Target: ICICI Bank)
```powershell
python run.py
```

### Step 6: Run with Alternate Target Institutions
You can switch the target institution directly from the CLI or via environment variable:

```powershell
# Using CLI argument:
python run.py --target "HDFC Bank"
python run.py --target "Axis Bank"
python run.py --target "Kotak Mahindra Bank"

# Or using Windows PowerShell environment variable:
$env:TARGET="HDFC Bank"
python run.py
```

### Step 7: Open the Generated HTML Report
```powershell
Start-Process "out\report.html"
```
*(Opens the research dossier in your default web browser).*

---

## 7. Input CSV Schema & Metric Definitions

The engine expects a comma-separated values (CSV) file formatted as follows:

| Column Header | Data Type | Description & Unit |
| :--- | :--- | :--- |
| `bank` | String | Legal commercial bank name (e.g., `ICICI Bank`, `HDFC Bank`). |
| `quarter` | String | Standard reporting quarter label (e.g., `Q2 FY27 (quarter ended 2026-09-30)`). |
| `loan_growth_yoy_pct` | Float / Empty | Year-on-year loan book / advances growth percentage (`%`). |
| `gnpa_pct` | Float / Empty | Gross Non-Performing Assets as a percentage of gross advances (`%`). |
| `credit_cost_pct` | Float / Empty | Annualised credit provisions divided by average total advances (`%`). |
| `source_url` | String (URL) | Direct HTTP/HTTPS link to official investor relations filing or press release. |
| `source_page` | String | Filing document title, page number, and verification status notes. |

### Definition Nuance & ICICI Discrepancy Note:
- **ICICI Bank Loan Growth:** Headline total advances grew **30.0% YoY** (reaching ₹18.32 lakh crore). However, underlying domestic advances grew **22.8% YoY**, and core retail advances grew **14.8% YoY**. The headline growth was propelled by overseas branch lending against Foreign Currency Non-Resident [FCNR(B)] concessional swap deposits. The engine documents this discrepancy in `reports/data_validation.md` to prevent false comparisons.
- **Kotak Mahindra Bank Missing Cells:** In `data/sample.csv`, Kotak's GNPA and Credit Cost are left blank because its official Board Meeting for audited Q2 FY27 results was scheduled for October 24, 2026. Only a provisional business update was released to exchanges. The engine strictly preserves these values as `NaN` (never `0.0`).

---

## 8. Data-Quality & Evidence-Strength Methodology

### 1. Truth-in-Data & Zero Fabrication Principle:
- Missing cells are never imputed or replaced with 0.0.
- If a target value is missing, the KPI gap is reported as `Insufficient Data`.
- If fewer than 2 peers report a KPI, the peer median is withheld.
- CUSUM change-point detection requires $\ge 3$ sequential periods; change-points are never forced on single-quarter data.

### 2. Evidence Strength Rating (0 to 3 Points):
- **Source Document Depth (+1 point):** Dataset cites at least 3 distinct primary URLs.
- **Time-Series Completeness (+1 point):** Dataset spans $\ge 4$ quarters with zero missing KPI cells.
- **Verification Integrity (+1 point):** All cited documents point to verified primary filings with direct page numbers.
- **Rating Output:**
  - `3/3`: HIGH (Green)
  - `2/3`: MEDIUM (Yellow)
  - `0-1/3`: LOW (Red)
- *The current dataset scores `LOW (1/3)` due to single-quarter coverage and pending page numbers. The score is transparently reported and never inflated.*

---

## 9. Implemented vs. Planned Features

| Feature Component | Status in Current Prototype | Future Production Roadmap |
| :--- | :--- | :--- |
| **Deterministic Financial Arithmetic** | ✅ **Implemented** (Pure Python, strictly typed) | Maintained |
| **Peer Median Calculation** | ✅ **Implemented** (Target strictly excluded) | Maintained |
| **Peer Quorum Enforcement** | ✅ **Implemented** (Minimum 2 valid peers required) | Dynamic cohort expansion |
| **Interactive Bank Selector** | ✅ **Implemented** (Instant client-side dropdown) | Multi-target comparative dashboards |
| **Data Integrity & Duplicate Auditing** | ✅ **Implemented** (Audits dups/invalid numerics) | Automated ingestion sanitizer |
| **CUSUM Change-Point Detection** | ✅ **Implemented** (Requires $\ge 3$ quarters) | Bayesian change-point models |
| **Popperian Falsification Rules** | ✅ **Implemented** (Explicit disconfirmation conditions) | Automated falsification search |
| **Clickable Source Hyperlinks** | ✅ **Implemented** (Directly rendered in report) | Automated PDF snippet viewer |
| **Autonomous Web Scraping** | ⏳ *Planned* (Manually curated in prototype) | Headless browser filing parser |
| **LLM-Based Red-Team Analysis** | ⏳ *Planned* (Rule-based heuristics in prototype) | Multi-agent adversarial tournament |
| **Automated Say-Show Text Extraction**| ⏳ *Planned* (Report notes future phase) | Speech-to-text earnings call parser |

---

## 10. Alignment with Submission PDF

For complete alignment with the official two-page hackathon submission:
1. **Framing:** The project is accurately described as a **rule-based financial screening prototype** with manually curated data.
2. **Current Limitations:** The current dataset has limited single-quarter coverage (Q2 FY27) and contains unreleased metrics that remain blank.
3. **Evidence Rating:** Remains **LOW / Weak**, reflecting strict adherence to evidence-quality scoring without artificial inflation.
4. **No Exaggerated Claims:** Autonomous agent retrieval, LLM tournaments, and real-time scrapers are declared as future roadmap items, not existing code.
