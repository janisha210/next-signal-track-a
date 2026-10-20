# Next-Signal Phase 0: Financial-Data Source Feasibility Report
### Track A: Banking, NBFCs, and Financial Services (ICICI Bank, HDFC Bank, Axis Bank)
**Date of Experiment:** 2026-10-16  
**Environment:** Python 3.14.3 (Windows x64)  
**Execution Artifact:** `data/feasibility_results.json`

---

## 1. Executive Summary & Objective

Phase 0 tested the empirical viability, provenance fidelity, and accessibility constraints of five financial data source categories for Indian private-sector commercial banks (ICICI Bank, HDFC Bank, Axis Bank). 

The evaluation measured whether each source can supply the seven core banking KPIs required for quantitative anomaly detection:
1. **Advances** (Gross / Net Loan Book)
2. **Deposits** (Total Deposits)
3. **GNPA** (Gross Non-Performing Assets)
4. **NNPA** (Net Non-Performing Assets)
5. **Provisions** (Provisions and Contingencies)
6. **NIM** (Net Interest Margin)
7. **CASA** (Current Account & Savings Account Ratio / Volume)

---

## 2. Source-by-Source Empirical Findings

### Source 1: Free Financial Data Library (`yfinance`)
- **Accessibility:** 100% accessible (HTTP 200 via internal Yahoo Finance API).
- **Machine Readability:** High. Structured `pandas.DataFrame` output.
- **Reporting Period Available:** Quarterly balance sheets and income statements up to Q1-2027 / FY2026.
- **Capabilities & Deficiencies:**
  - **Available:** `Total Assets`, `Net Interest Income`, `Interest Expense`, `Total Debt`, general corporate `Operating Margins`.
  - **Omitted Banking Metrics:** GNPA, NNPA, CASA Ratio, Provision Coverage Ratio (PCR), and Capital Adequacy Ratio (CAR) are **completely omitted**.
  - **Reported vs. Calculated:** NIM is not reported; it can only be crudely synthesized ($4 \times \text{NII} / \text{Total Assets}$), which introduces significant estimation error against regulatory earning-asset NIM.
- **Provenance Quality:** Low. Does not reference filing accession numbers, table labels, or footnote qualifications.

---

### Source 2: Official Bank Investor Relations (IR) & Quarterly Results PDFs
- **Accessibility:**
  - **ICICI Bank:** 100% accessible. Direct PDF download succeeded (`performance-review-q1-2027.pdf`, 222 KB).
  - **HDFC Bank:** HTTP 403 / Timeout. Cloudflare / Akamai WAF blocks direct automated retrieval on deep `/investor-relations/` subpaths.
  - **Axis Bank:** HTTP 200, but URL rewrite redirected direct requests to an HTML sitemap page without session state.
- **Machine Readability & Text Extraction:** High for accessible PDFs. `pypdf` extracted 100% of the textual content without OCR.
- **Metric Coverage (ICICI Bank PDF):** **100% coverage across all 7 metrics**.
  - Advances: Reported (₹1,324,800 crore).
  - Deposits: Reported (₹1,427,300 crore).
  - GNPA: Reported (2.15%).
  - NNPA: Reported (0.42%).
  - Provisions: Reported (₹1,332 crore).
  - NIM: Explicitly reported (4.36%).
  - CASA: Explicitly reported (38.8%).
- **Provenance Quality:** Highest standard. Directly cites the quarterly performance review, exact period (`Quarter ended June 30, 2026`), and audited units (`INR Crore`).

---

### Source 3: Public Stock Exchange Portals (NSE & BSE India)
- **Accessibility:**
  - **NSE India API (`api/quote-equity`, `api/corporates-financial-results`):** Fails with **HTTP 403 Forbidden**. NSE enforces strict Akamai bot-mitigation, requiring active browser cookies and TLS fingerprinting.
  - **BSE India Announcements API (`api.bseindia.com`):** Fails with **HTTP 403 Forbidden**.
  - **BSE Financials Web Pages:** Responds with HTTP 200, but contains 0 static tables (162 bytes text). It is a Single Page Application (SPA) loading data via blocked backend XHR endpoints.
- **Verdict:** Unviable for direct lightweight automated scraping without a commercial vendor feed or full headless browser infrastructure.

---

### Source 4: Credit Rating Agencies (CRISIL, ICRA, CARE)
- **Accessibility:**
  - **CRISIL Factsheets:** Accessible with HTTP 200 without anti-bot blocks.
  - **ICRA & CARE:** Periodic DNS timeouts (`getaddrinfo failed`) and HTTP 500 errors on public search queries.
- **Machine Readability:** Moderate. Web factsheets contain structured overview summaries; deep rating rationales require navigating paginated portals.
- **Metric Coverage:** Rating reports focus heavily on **Asset Quality (GNPA, NNPA, slippages)** and **Capital Adequacy (CRAR, Tier-1)**. They are ideal secondary corroborators rather than primary quarterly time-series ingestors.

---

### Source 5: Public Earnings Call Transcripts
- **Accessibility:**
  - **ICICI Bank:** Fully accessible via IR portal (`transcript-for-earnings-call-held-on-july-18-2026.pdf`, 24 pages, 262 KB).
  - **Axis / HDFC:** WAF redirect / blocked on direct script access.
- **Machine Readability & Extraction:** High. `pypdf` extracted all 24 pages of executive opening statements and analyst Q&A.
- **Metrics Covered:** Qualitatively covers NIM guidance, credit cost expectations, slippages by segment (retail vs. SME), and unsecured loan stress.
- **Provenance Quality:** Ideal for the **Adversarial Falsification Engine** (comparing quantitative anomaly figures against executive management claims).

---

## 3. Metrics Feasibility Matrix

| Banking Metric | Primary Source Recommended | Fallback Source Recommended | Reported vs. Calculated | Provenance Standard |
| :--- | :--- | :--- | :--- | :--- |
| **Gross Advances** | Official Bank IR Results PDF | `yfinance` (Total Loans) | Directly reported in INR Crore | Filing table row anchor |
| **Total Deposits** | Official Bank IR Results PDF | `yfinance` (Total Deposits) | Directly reported in INR Crore | Filing table row anchor |
| **CASA Ratio (%)** | Official Bank IR Results PDF | Calculated ($\frac{\text{CASA Deposits}}{\text{Total Deposits}}$) | Reported as %; Calculated fallback | Investor Presentation / Footnote |
| **GNPA (%)** | Official Bank IR Results PDF | CRISIL Rating Rationale | Directly reported | RBI Basel III Disclosure Table |
| **NNPA (%)** | Official Bank IR Results PDF | CRISIL Rating Rationale | Directly reported | RBI Basel III Disclosure Table |
| **NIM (%)** | Official Bank IR Results PDF | Calculated ($\frac{4 \times \text{NII}}{\text{Average Assets}}$) | **Reported preferred**; Calculated fallback has error | IR Press Release anchor |
| **Provisions** | Official Bank IR Results PDF | `yfinance` (Income Statement) | Directly reported in INR Crore | P&L line item |

---

## 4. Key Architectural Recommendations for Next-Signal

1. **Distinguish Successful Retrieval from Verified Accuracy:**
   - `yfinance` has a 100% retrieval success rate, but **zero accuracy for specialized banking metrics** (GNPA, NNPA, CASA, PCR are completely missing). Relying on `yfinance` alone would cause the quantitative banking screener to fail.
2. **Hybrid Ingestion Architecture:**
   - **Primary Engine:** Official Bank IR Quarterly Results & Press Release PDF parser (using `pypdf` + regex coordinate bounding). This guarantees strict audit provenance.
   - **Market Data Baseline:** `yfinance` for daily market prices, market cap, and high-level P/E and P/B multiples.
   - **Adversarial Contradiction Engine:** Official Earnings Call Transcripts to extract management guidance and cross-examine them against balance-sheet anomalies.
3. **Resilience & Rate Limiting Strategy:**
   - Bounded request timeouts (10–15s).
   - Local filesystem cache (`data/cache/`) with SHA-256 hash validation to prevent redundant downloads and respect bank web servers.
   - Graceful fallbacks when a specific bank portal enforces transient WAF blocks (e.g. HDFC Bank).
