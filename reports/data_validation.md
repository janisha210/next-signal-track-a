# Next-Signal: Financial Data Validation & Reconciliation Ledger
**Track A: Banking, NBFCs & Financial Services**  
**Hackathon:** Finding the Next Signal  
**Participant:** Janisha Sonigara  
**Date of Verification:** 2026-10-20  
**Scope:** Q2 FY27 (Quarter ended September 30, 2026) Coverage for HDFC Bank, ICICI Bank, Axis Bank, and Kotak Mahindra Bank  

---

## 1. Executive Summary & Provenance Protocol

This ledger documents the verification of each financial figure in `data/sample.csv` against primary public disclosures (official earnings press releases, investor presentations, stock-exchange filings, and provisional business updates).

### Core Methodological Rules Applied:
1. **Never fabricate missing data:** If a metric has not been officially released by the institution's Board of Directors or published in their statutory disclosure, it remains strictly `NaN` / blank. It is never replaced with `0.0`.
2. **Explicit Labeling of Units & Bases:** Loan growth percentages are reported with their exact underlying definition (e.g., Total Advances vs. Domestic Advances vs. Gross Advances).
3. **Discrepancy Investigation:** Conflicting figures are not smoothed or cherry-picked; their structural causes are documented in detail.

---

## 2. Institutional Verification Matrix (Q2 FY27 / Period Ended 2026-09-30)

| Institution | Metric Name | Value | Unit | Definition & Calculation Basis | Primary Source URL & Document Reference | Verification Status | Notes & Discrepancy Findings |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **ICICI Bank** | Loan Growth (YoY) | **30.0%** (Headline) / **22.8%** (Domestic) | % YoY | **Headline:** Total Advances YoY (₹18,31,580 cr vs ₹14,08,908 cr). **Underlying:** Domestic advances grew 22.8% YoY; ex-FCNR(B) advances grew 24.1% YoY. | [ICICI IR Q2 FY27](https://www.icici.bank.in/about-us/investor/2027) / *Performance Review Q2 FY27, Table: Advances Breakdown* | **VERIFIED WITH DISCREPANCY NOTE** | **Discrepancy Investigation:** The 30.0% figure represents total balance-sheet advances including overseas branches leveraged against FCNR(B) deposits. Domestic loan growth was 22.8%; retail was 14.8%; business banking was 33.8%. Peer comparisons must note this definition gap. |
| **ICICI Bank** | Gross NPA | **1.20%** | % of Gross Advances | Gross Non-Performing Assets divided by Gross Advances as of Sept 30, 2026. | [ICICI IR Q2 FY27](https://www.icici.bank.in/about-us/investor/2027) / *Press Release Table: Asset Quality Highlights* | **VERIFIED** | Improved 18 bps QoQ (1.38% in Q1 FY27) and 38 bps YoY (1.58% in Q2 FY26). Net NPA is 0.30%. |
| **ICICI Bank** | Credit Cost | *Blank (`NaN`)* | % annualised | Specific loan loss provisions divided by average total advances. | [ICICI IR Q2 FY27](https://www.icici.bank.in/about-us/investor/2027) | **MISSING IN DATASET** | Total provisions reported at ₹1,230 cr; annualised credit cost was not published as a standalone headline table metric. Left blank in CSV to prevent fabrication. |
| **HDFC Bank** | Loan Growth (YoY) | **16.4%** | % YoY | Gross Advances YoY (Wholesale & Domestic gross advances basis; Total Gross Advances grew 16.3% YoY to ₹32,19,500 cr). | [HDFC IR Financial Results](https://www.hdfc.bank.in/about-us/investor-relations/financial-results) / *Earnings Release Q2 FY27, Page 2* | **VERIFIED** | Advances under management (AUM) grew 15.3% YoY. Retail loans grew 11.7%, SME grew 23.5%, Wholesale grew 16.4%. |
| **HDFC Bank** | Gross NPA | **1.11%** | % of Gross Advances | Gross NPAs (₹35,810 cr) divided by Gross Advances. | [HDFC IR Financial Results](https://www.hdfc.bank.in/about-us/investor-relations/financial-results) / *Earnings Release Q2 FY27, Asset Quality Section* | **VERIFIED** | Improved 6 bps QoQ (1.17% in Q1 FY27) and 13 bps YoY (1.24% in Q2 FY26). Net NPA is 0.37%. |
| **HDFC Bank** | Credit Cost | *Blank (`NaN`)* | % annualised | Core loan loss provisions divided by average advances. | [HDFC IR Financial Results](https://www.hdfc.bank.in/about-us/investor-relations/financial-results) | **MISSING IN DATASET** | Provisions and contingencies reported; standalone annualised percentage omitted from input CSV. Left blank. |
| **Axis Bank** | Loan Growth (YoY) | **23.0%** | % YoY | Net Advances YoY (₹13,73,727 cr vs ₹11,16,851 cr). Ex-FCNR(B) advances grew 19.1% YoY. | [Axis Bank Q2 FY27 Results](https://www.axis.bank.in/quarterly-results/2026-2027/q2/index.html) / *Press Release Table 1: Financial Snapshot* | **VERIFIED** | Retail loans grew 16% YoY, SME grew 25% YoY, Corporate grew 34% YoY. |
| **Axis Bank** | Gross NPA | **1.16%** | % of Gross Customer Assets | Gross NPAs (₹16,778 cr) divided by Gross Customer Assets. | [Axis Bank Q2 FY27 Results](https://www.axis.bank.in/quarterly-results/2026-2027/q2/index.html) / *Asset Quality & NPA Movement Table* | **VERIFIED** | Improved 12 bps QoQ (1.28% in Q1 FY27) and 30 bps YoY (1.46% in Q2 FY26). Net NPA is 0.35%. |
| **Axis Bank** | Credit Cost | **0.45%** | % annualised | Annualised Net Credit Cost for Q2 FY27. | [Axis Bank Q2 FY27 Results](https://www.axis.bank.in/quarterly-results/2026-2027/q2/index.html) / *Credit Cost Analysis, Slide 14* | **VERIFIED** | Down 28 bps YoY. Specific loan loss provisions were ₹1,564 cr. |
| **Kotak Mahindra Bank** | Loan Growth (YoY) | *Blank (`NaN`)* | % YoY | Standalone Net Advances grew 24.7% YoY to ₹5,77,094 cr according to provisional exchange update; omitted from official CSV until audited board sign-off. | [Kotak IR Quarterly Results](https://www.kotak.bank.in/en/investor-relations/financial-results/quarterly-results.html) / *Provisional Business Update to Stock Exchanges* | **PROVISIONAL / LEFT BLANK IN CSV** | Provisional business update filed with BSE/NSE indicates 24.7% YoY growth. In `sample.csv`, left blank to adhere strictly to audited board release standard. |
| **Kotak Mahindra Bank** | Gross NPA | *Blank (`NaN`)* | % of Gross Advances | Gross NPAs divided by Gross Advances. | [Kotak IR Quarterly Results](https://www.kotak.bank.in/en/investor-relations/financial-results/quarterly-results.html) | **UNRELEASED AS OF AUDIT DATE** | Board meeting for Q2 FY27 audited results scheduled for October 24, 2026. Data did not exist at time of publication; blank in CSV. |
| **Kotak Mahindra Bank** | Credit Cost | *Blank (`NaN`)* | % annualised | Credit cost percentage. | [Kotak IR Quarterly Results](https://www.kotak.bank.in/en/investor-relations/financial-results/quarterly-results.html) | **UNRELEASED AS OF AUDIT DATE** | Scheduled for October 24, 2026. Left blank. |

---

## 3. Deep Dive: ICICI Bank Loan Growth Discrepancy

A critical mandate of Phase 2 is to investigate conflicting ICICI loan-growth figures rather than choosing the number that best fits the trend:

1. **The 30.0% Headline Growth Figure:**  
   - **Value:** 30.0% YoY.  
   - **Basis:** Total balance-sheet advances (Domestic + Overseas branches) in INR Crore terms.  
   - **Driver:** Expansion in overseas branch assets specifically structured against concessional Foreign Currency Non-Resident [FCNR(B)] deposit swaps.
2. **The 24.1% Underlying Growth Figure:**  
   - **Basis:** Total advances excluding FCNR(B) overseas lending.
3. **The 22.8% Domestic Advances Growth Figure:**  
   - **Basis:** Net advances within India across corporate, retail, SME, and rural.
4. **The 14.8% Retail Growth Figure:**  
   - **Basis:** Core retail loan portfolio (home loans, personal loans, auto loans, credit cards), which constitutes 51.6% of the bank's total loan book.

### Impact on Next-Signal Peer Benchmarking:
- If ICICI Bank's headline 30.0% is compared against HDFC Bank's 16.4% and Axis Bank's 23.0%, the target gap appears as **+10.30 percentage points** above the peer median of 19.70%.
- If ICICI Bank's domestic advances growth of 22.8% is compared, the peer median becomes 19.70% (median of 16.4% and 23.0%), and the gap moderates to **+3.10 percentage points**.
- **Engine Protocol:** Next-Signal explicitly notes this definition discrepancy in the research report, warning the analyst that headline outperformance is partially driven by foreign currency balance-sheet expansion rather than purely domestic credit market share gains.
