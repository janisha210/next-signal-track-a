# Next-Signal: Reproducible Demonstration Walkthrough
**Track A: Banking, NBFCs & Financial Services**  
**Hackathon:** Finding the Next Signal  
**Participant:** Janisha Sonigara  

---

## 1. Objective of the Demonstration

This demonstration walks through a reproducible run of the **Next-Signal Research Engine**, evaluating **ICICI Bank** as the primary target institution against its major private-sector peers (**HDFC Bank**, **Axis Bank**, and **Kotak Mahindra Bank**) for the reporting period **Q2 FY27 (quarter ended September 30, 2026)**.

The demonstration shows how the engine:
1. Audits and loads primary public data without inventing numbers.
2. Benchmarks the target strictly against its peer median (excluding the target from peers).
3. Identifies a candidate loan-growth divergence (+10.30 pp gap).
4. Explains the critical definition discrepancy (Total Advances vs. Domestic Advances).
5. Provides counterarguments, falsification criteria, and evidence strength ratings.
6. Enables instant client-side switching to other banks (HDFC Bank, Axis Bank, Kotak Mahindra Bank).

---

## 2. Step 1: Inspect the Input Dataset

The dataset resides at `data/sample.csv`. Inspect it directly:

```powershell
Get-Content data/sample.csv
```

**Output:**
```csv
bank,quarter,loan_growth_yoy_pct,gnpa_pct,credit_cost_pct,source_url,source_page
ICICI Bank,Q2 FY27 (quarter ended 2026-09-30),30.0,1.2,,https://www.icici.bank.in/about-us/investor/2027,Investor Presentation on Performance Review-Q2-2027 (official listing; direct PDF/page number still to verify)
HDFC Bank,Q2 FY27 (quarter ended 2026-09-30),16.4,1.11,,https://www.hdfc.bank.in/about-us/investor-relations/financial-results,"Official quarterly financial results page; loan growth and GNPA corroborated by current reporting, direct presentation/page number still to verify"
Axis Bank,Q2 FY27 (quarter ended 2026-09-30),23.0,1.16,0.45,https://www.axis.bank.in/quarterly-results/2026-2027/q2/index.html,Q2 FY27 official results page; net credit cost annualised
Kotak Mahindra Bank,Q2 FY27 (quarter ended 2026-09-30),,,,https://www.kotak.bank.in/en/investor-relations/financial-results/quarterly-results.html,Official quarterly results page; Q2 FY27 metrics not yet verified
```

### Data Integrity Observations:
- **Missing values are preserved as blank/NaN:** Credit cost is missing for ICICI, HDFC, and Kotak; Kotak's GNPA and Loan Growth are blank because its board meeting was scheduled for October 24, 2026 (only provisional data existed).
- **Zero Fabrication:** The engine never imputes `0.0` for missing cells.

---

## 3. Step 2: Run the Analysis Engine

Execute the entry point from Windows PowerShell:

```powershell
python run.py
```

Or specify a custom target bank:
```powershell
python run.py --target "ICICI Bank"
```

**Actual Console Output:**
```
========================================================================
NEXT-SIGNAL: TRACK A FINANCIAL RESEARCH ENGINE (PROTOTYPE)
Target Institution: ICICI Bank
Input Dataset:      C:\Users\Jainisha\Desktop\next-signal-track-a\data\sample.csv
========================================================================

[1/4] Loading and auditing CSV data integrity...
      Total records loaded:    4
      Institutions identified: Axis Bank, HDFC Bank, ICICI Bank, Kotak Mahindra Bank
      Reporting quarters:      Q2 FY27 (quarter ended 2026-09-30)
      Data Integrity Alerts (13 notice(s)):
        • Credit Cost is missing for 3 of 4 bank records.
        • Loan Growth is missing for 1 of 4 bank records.
        • Gross NPA is missing for 1 of 4 bank records.
        • Institution 'ICICI Bank' has incomplete data for: credit_cost_pct.
        • Institution 'HDFC Bank' has incomplete data for: credit_cost_pct.
        ... and 8 more.

[2/4] Benchmarking 'ICICI Bank' against peer universe...
      Quarter: Q2 FY27 (quarter ended 2026-09-30)
        - loan_growth_yoy_pct : Target=30.00% | PeerMed=19.70% (2 peers) | Gap=+10.30 pp
        - gnpa_pct            : Target=1.20% | PeerMed=1.14% (2 peers) | Gap=+0.07 pp
        - credit_cost_pct     : [Insufficient Data] Target value for Credit Cost (%) is missing.

[3/4] Evaluating analytical signals and disconfirmation rules...
      Strongest Signal: Elevated Loan Growth (+10.30 pp vs Peer Median)
      Summary:          In Q2 FY27 (quarter ended 2026-09-30), ICICI Bank reported year-on-year loan growth of 30.0%, outpacing the peer median of 19.7% by +10.30 percentage points across 2 valid peer institutions. Gross NPA gap is +0.07 pp vs peer median (1.20% vs 1.14%). Credit Cost gap cannot be evaluated because target credit cost is missing from the source dataset.
      Change Point:     INSUFFICIENT_DATA - Insufficient historical periods (0 valid divergence observation(s) available; minimum 3 sequential observations required for CUSUM change-point detection). Change point was not forced.
      Evidence Rating:  LOW (1/3)

[4/4] Precomputing peer models for all banks and generating dossier...

========================================================================
ANALYSIS COMPLETE
Interactive Dossier: file:///C:/Users/Jainisha/Desktop/next-signal-track-a/out/report.html
Tip: Switch between HDFC, ICICI, Axis, and Kotak dynamically in the report!
========================================================================
```

---

## 4. Step 3: Open the Generated HTML Research Dossier

Open the generated dossier in your default browser:

```powershell
Start-Process "out\report.html"
```

---

## 5. Step 4: Key Elements to Inspect in the Report

### 1. Peer-Median Comparison & Target Exclusion:
- Target (ICICI): **30.0%**
- Valid Peers: HDFC Bank (**16.4%**) and Axis Bank (**23.0%**)
- Peer Median: $(16.4 + 23.0) / 2 =$ **19.70%**
- Relative Gap: $30.0 - 19.70 =$ **+10.30 percentage points (pp)**
- Target Exclusion Proof: If ICICI (30.0%) were included in its own median, the median would be 23.0%. The engine strictly excludes ICICI, yielding 19.70%.

### 2. Discrepancy Reconciliation (Total vs. Domestic Advances):
- In `reports/data_validation.md`, we document that ICICI Bank's headline 30.0% includes overseas branch lending against FCNR(B) deposits.
- Domestic advances grew **22.8% YoY**; core retail advances grew **14.8% YoY**.
- The report notes this definition nuance so analysts do not misinterpret foreign currency growth as domestic credit market-share gains.

### 3. Alternative Explanation (Counterargument):
- The report highlights that because the dataset currently covers a single cross-sectional quarter (Q2 FY27), the gap cannot be confirmed as a sustained trend.

### 4. Measurable Falsification Criteria (Popperian Standard):
- The hypothesis that ICICI Bank is expanding aggressively would be falsified if:
  1. Loan growth gap drops $\le 0.00\text{ pp}$ for two consecutive quarters.
  2. Credit cost gap rises to eliminate the spread.
  3. Verified peer data reveals peers expanded in the identical asset classes with identical credit outcomes.
  4. The gap is fully attributable to low-risk overseas FCNR(B) lending rather than uncollateralized domestic retail lending.

### 5. Evidence Strength Rating:
- **Rating:** `LOW (1/3)`
- **Explanation:** Only 1 quarter present, missing credit cost cells, and citation notes indicate direct page numbers are pending. The score is transparently NOT inflated.

### 6. Interactive Target Bank Switching:
- Use the **Target Bank Selector** dropdown in the header of `out/report.html`.
- Select **HDFC Bank**: Charts and tables instantly switch to show HDFC Bank as Target (-10.10 pp loan growth gap vs. peer median of 26.50%).
- Select **Axis Bank**: Shows Axis Bank (-0.20 pp loan growth gap vs. peer median of 23.20%).
- Select **Kotak Mahindra Bank**: Transparently displays *Insufficient Data* due to unreleased quarterly metrics.
- No code reload or server process is required.
