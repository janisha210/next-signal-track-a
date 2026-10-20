#!/usr/bin/env python3
"""
Next-Signal Phase 0: Financial-Data Source Feasibility Experiment
Track A: Banking, NBFCs, and Financial Services

This module executes empirical accessibility, provenance, and data-quality
probes across 5 primary financial data source categories for:
- ICICI Bank Limited
- HDFC Bank Limited
- Axis Bank Limited

Representative metrics probed:
- advances (Loan book)
- deposits (Total customer deposits)
- gnpa (Gross Non-Performing Assets)
- nnpa (Net Non-Performing Assets)
- provisions (Provisions and Contingencies)
- nim (Net Interest Margin)
- casa (CASA Deposits / CASA Ratio)
"""

import io
import json
import logging
import os
import re
import ssl
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure UTF-8 output on Windows consoles
if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

import pypdf
import yfinance as yf

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("NextSignal-Feasibility")

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 12  # Bounded timeout in seconds


class SourceFeasibilityTester:
    def __init__(self, config_path: Path, output_dir: Path):
        self.config_path = config_path
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        with open(self.config_path, "r", encoding="utf-8") as f:
            self.config = json.load(f)
            
        self.results: List[Dict[str, Any]] = []

    def _http_get(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        timeout: int = REQUEST_TIMEOUT,
    ) -> Dict[str, Any]:
        """Perform a bounded HTTP GET with strict error and restriction logging."""
        req_headers = {"User-Agent": DEFAULT_USER_AGENT}
        if headers:
            req_headers.update(headers)

        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        req = urllib.request.Request(url, headers=req_headers)
        start_time = time.time()
        
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                data = resp.read()
                elapsed = time.time() - start_time
                content_type = resp.headers.get("Content-Type", "")
                return {
                    "success": True,
                    "status_code": resp.status,
                    "elapsed_sec": round(elapsed, 3),
                    "content_type": content_type,
                    "bytes_length": len(data),
                    "data": data,
                    "error": None,
                }
        except urllib.error.HTTPError as e:
            elapsed = time.time() - start_time
            return {
                "success": False,
                "status_code": e.code,
                "elapsed_sec": round(elapsed, 3),
                "content_type": e.headers.get("Content-Type", ""),
                "bytes_length": 0,
                "data": b"",
                "error": f"HTTP {e.code}: {e.reason}",
            }
        except Exception as e:
            elapsed = time.time() - start_time
            return {
                "success": False,
                "status_code": None,
                "elapsed_sec": round(elapsed, 3),
                "content_type": "",
                "bytes_length": 0,
                "data": b"",
                "error": str(e),
            }

    # --------------------------------------------------------------------------
    # 1. Free Financial-Data Library: yfinance
    # --------------------------------------------------------------------------
    def test_yfinance_source(self, bank_id: str, bank_info: Dict[str, Any]) -> Dict[str, Any]:
        ticker_symbol = bank_info["ticker_nse"]
        timestamp = datetime.now(timezone.utc).isoformat()
        logger.info(f"Testing Source 1 (yfinance) for {bank_id} ({ticker_symbol})...")
        
        record: Dict[str, Any] = {
            "bank_id": bank_id,
            "bank_name": bank_info["name"],
            "source_category": "1_Free_Financial_Library_yfinance",
            "url_or_identifier": f"yfinance://{ticker_symbol}",
            "retrieval_timestamp_utc": timestamp,
            "status": "INITIALIZED",
            "is_machine_readable": True,
            "can_download_pdf": False,
            "can_extract_text": False,
            "doc_publication_date": None,
            "reporting_period": None,
            "metrics_available": {},
            "metrics_missing": [],
            "reported_vs_calculated": {},
            "errors_and_restrictions": None,
        }

        try:
            ticker = yf.Ticker(ticker_symbol)
            bs = ticker.quarterly_balance_sheet
            fin = ticker.quarterly_financials
            info = ticker.info or {}

            has_bs = bs is not None and not bs.empty
            has_fin = fin is not None and not fin.empty

            if not has_bs and not has_fin:
                record["status"] = "EMPTY_DATA"
                record["errors_and_restrictions"] = "yfinance returned empty balance sheet and financials."
                return record

            record["status"] = "SUCCESS"
            
            # Period detection
            latest_period = None
            if has_bs:
                latest_period = str(bs.columns[0]).split()[0]
            record["reporting_period"] = latest_period

            # Check presence of the 7 representative banking metrics
            bs_rows = [r.lower() for r in bs.index] if has_bs else []
            fin_rows = [r.lower() for r in fin.index] if has_fin else []

            # Advances
            if any("loan" in r or "advance" in r for r in bs_rows):
                val = float(bs.loc[[i for i in bs.index if "loan" in i.lower() or "advance" in i.lower()][0]].iloc[0])
                record["metrics_available"]["advances"] = {
                    "reported_value": val,
                    "unit": "INR (raw scale)",
                    "nature": "reported",
                }
            else:
                record["metrics_missing"].append("advances")

            # Deposits
            if any("deposit" in r for r in bs_rows):
                val = float(bs.loc[[i for i in bs.index if "deposit" in i.lower()][0]].iloc[0])
                record["metrics_available"]["deposits"] = {
                    "reported_value": val,
                    "unit": "INR (raw scale)",
                    "nature": "reported",
                }
            else:
                record["metrics_missing"].append("deposits")

            # GNPA / NNPA (Non-standard corporate Yahoo Finance schema)
            record["metrics_missing"].extend(["gnpa", "nnpa"])

            # Provisions
            if any("provision" in r for r in fin_rows):
                val = float(fin.loc[[i for i in fin.index if "provision" in i.lower()][0]].iloc[0])
                record["metrics_available"]["provisions"] = {
                    "reported_value": val,
                    "unit": "INR (raw scale)",
                    "nature": "reported",
                }
            else:
                record["metrics_missing"].append("provisions")

            # NIM (yfinance reports general corporate profitMargins/operatingMargins, not banking NIM)
            if "net interest income" in fin_rows and "total assets" in bs_rows:
                # Can only be approximately calculated, not natively reported as NIM
                nii = float(fin.loc[[i for i in fin.index if "net interest income" in i.lower()][0]].iloc[0])
                assets = float(bs.loc[[i for i in bs.index if "total assets" in i.lower()][0]].iloc[0])
                calc_nim = (nii * 4) / assets if assets > 0 else None
                record["metrics_available"]["nim"] = {
                    "reported_value": None,
                    "calculated_value": round(calc_nim, 4) if calc_nim else None,
                    "unit": "Ratio (annualized approximation)",
                    "nature": "calculated_synthetic_only",
                }
            else:
                record["metrics_missing"].append("nim")

            # CASA
            record["metrics_missing"].append("casa")

            record["errors_and_restrictions"] = (
                "Yahoo Finance uses generic non-financial corporate schemas. Specialized banking ratios "
                "(GNPA, NNPA, NIM, CASA %, PCR, Tier-1 CAR) are omitted by provider."
            )

        except Exception as e:
            record["status"] = "ERROR"
            record["errors_and_restrictions"] = f"yfinance extraction exception: {str(e)}"

        return record

    # --------------------------------------------------------------------------
    # 2. Official Bank IR Pages & Quarterly Results PDFs
    # --------------------------------------------------------------------------
    def test_bank_ir_and_pdfs(self, bank_id: str, bank_info: Dict[str, Any]) -> Dict[str, Any]:
        pdf_url = bank_info.get("sample_pdf_url", "")
        ir_page_url = bank_info.get("ir_results_url", "")
        timestamp = datetime.now(timezone.utc).isoformat()
        logger.info(f"Testing Source 2 (Official IR & Results PDF) for {bank_id}...")

        record: Dict[str, Any] = {
            "bank_id": bank_id,
            "bank_name": bank_info["name"],
            "source_category": "2_Official_Bank_IR_and_PDFs",
            "url_or_identifier": pdf_url,
            "retrieval_timestamp_utc": timestamp,
            "status": "INITIALIZED",
            "is_machine_readable": False,
            "can_download_pdf": False,
            "can_extract_text": False,
            "doc_publication_date": None,
            "reporting_period": None,
            "metrics_available": {},
            "metrics_missing": [],
            "reported_vs_calculated": {},
            "errors_and_restrictions": None,
        }

        # Step 1: Probe PDF download
        resp = self._http_get(pdf_url)
        record["status"] = f"HTTP_{resp['status_code']}" if resp["status_code"] else "NETWORK_FAILURE"

        if not resp["success"] or len(resp["data"]) == 0:
            record["errors_and_restrictions"] = f"Failed downloading PDF: {resp['error']}"
            return record

        # Verify content type or PDF magic bytes (%PDF)
        if not resp["data"].startswith(b"%PDF"):
            record["errors_and_restrictions"] = (
                f"URL did not return valid PDF bytes. Content-Type: {resp['content_type']}, "
                f"Header preview: {resp['data'][:50]!r}"
            )
            return record

        record["can_download_pdf"] = True

        # Step 2: Extract text via pypdf
        try:
            reader = pypdf.PdfReader(io.BytesIO(resp["data"]))
            total_pages = len(reader.pages)
            extracted_pages_text = [
                reader.pages[i].extract_text() or "" for i in range(min(15, total_pages))
            ]
            full_text = " ".join(extracted_pages_text)

            if len(full_text.strip()) > 100:
                record["can_extract_text"] = True
                record["is_machine_readable"] = True
            else:
                record["errors_and_restrictions"] = "PDF extracted text is empty or image-based scanned."
                return record

            # Extract reporting period and publication date heuristics
            date_match = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+20\d{2}", full_text)
            if date_match:
                record["doc_publication_date"] = date_match.group(0)

            period_match = re.search(r"Quarter ended\s+([A-Za-z]+\s+\d{1,2},\s+20\d{2})", full_text, re.IGNORECASE)
            if period_match:
                record["reporting_period"] = period_match.group(1)

            # Probe banking metrics
            text_lower = full_text.lower()
            metric_checks = {
                "advances": ["total advances", "advances grew", "domestic advances", "net advances"],
                "deposits": ["total deposits", "deposits grew", "average deposits"],
                "gnpa": ["gross npa", "gross non-performing", "gnpa ratio"],
                "nnpa": ["net npa", "net non-performing", "nnpa ratio"],
                "provisions": ["provisions (excluding tax)", "provision for", "provisions fell", "total provisions"],
                "nim": ["net interest margin", "nim was", "nim at"],
                "casa": ["casa deposits", "casa ratio", "current and savings"],
            }

            for metric, keywords in metric_checks.items():
                matched_kw = [kw for kw in keywords if kw in text_lower]
                if matched_kw:
                    record["metrics_available"][metric] = {
                        "matched_keyword": matched_kw[0],
                        "nature": "reported",
                        "unit": "INR Crore / Percentage as reported in quarterly release",
                    }
                else:
                    record["metrics_missing"].append(metric)

            record["status"] = "SUCCESS"

        except Exception as e:
            record["status"] = "PDF_PARSE_ERROR"
            record["errors_and_restrictions"] = f"pypdf extraction error: {str(e)}"

        return record

    # --------------------------------------------------------------------------
    # 3. Public Exchange Filings (NSE / BSE)
    # --------------------------------------------------------------------------
    def test_exchange_filings(self, bank_id: str, bank_info: Dict[str, Any]) -> Dict[str, Any]:
        timestamp = datetime.now(timezone.utc).isoformat()
        logger.info(f"Testing Source 3 (NSE / BSE Public Filings) for {bank_id}...")

        scrip = bank_info.get("bse_scrip", "532174")
        bse_url = f"https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w?pageno=1&strCat=-1&strPrevDate=&strScrip={scrip}&strSearch=P&strToDate=&strType=C&subcategory="
        nse_url = f"https://www.nseindia.com/api/quote-equity?symbol={bank_info['ticker_nse'].replace('.NS', '')}"
        
        record: Dict[str, Any] = {
            "bank_id": bank_id,
            "bank_name": bank_info["name"],
            "source_category": "3_Public_Exchange_Filings_NSE_BSE",
            "url_or_identifier": bse_url,
            "retrieval_timestamp_utc": timestamp,
            "status": "INITIALIZED",
            "is_machine_readable": False,
            "can_download_pdf": False,
            "can_extract_text": False,
            "doc_publication_date": None,
            "reporting_period": None,
            "metrics_available": {},
            "metrics_missing": list(self.config["required_metrics"]),
            "errors_and_restrictions": None,
        }

        # Probe BSE API
        resp_bse = self._http_get(bse_url, headers={"Referer": "https://www.bseindia.com/"})
        # Probe NSE API
        resp_nse = self._http_get(nse_url, headers={"Referer": "https://www.nseindia.com/"})

        restrictions = []
        if not resp_bse["success"]:
            restrictions.append(f"BSE Announcements API: {resp_bse['error']}")
        if not resp_nse["success"]:
            restrictions.append(f"NSE Quote API: {resp_nse['error']} (Enforces Akamai WAF / session cookie block)")

        record["errors_and_restrictions"] = "; ".join(restrictions)
        if resp_bse["status_code"] == 403 or resp_nse["status_code"] == 403:
            record["status"] = "ACCESS_RESTRICTED_WAF_403"
        else:
            record["status"] = "PARTIAL_OR_UNAVAILABLE"

        return record

    # --------------------------------------------------------------------------
    # 4. Public Credit Rating Reports (CRISIL, ICRA, CARE)
    # --------------------------------------------------------------------------
    def test_credit_rating_reports(self, bank_id: str, bank_info: Dict[str, Any]) -> Dict[str, Any]:
        timestamp = datetime.now(timezone.utc).isoformat()
        factsheet_url = bank_info.get("crisil_factsheet_url", "")
        logger.info(f"Testing Source 4 (Credit Rating Reports) for {bank_id}...")

        record: Dict[str, Any] = {
            "bank_id": bank_id,
            "bank_name": bank_info["name"],
            "source_category": "4_Credit_Rating_Reports_CRISIL",
            "url_or_identifier": factsheet_url,
            "retrieval_timestamp_utc": timestamp,
            "status": "INITIALIZED",
            "is_machine_readable": True,
            "can_download_pdf": False,
            "can_extract_text": True,
            "doc_publication_date": None,
            "reporting_period": None,
            "metrics_available": {},
            "metrics_missing": [],
            "errors_and_restrictions": None,
        }

        resp = self._http_get(factsheet_url)
        record["status"] = f"HTTP_{resp['status_code']}" if resp["status_code"] else "NETWORK_FAILURE"

        if resp["success"]:
            record["status"] = "SUCCESS"
            html_content = resp["data"].decode("utf-8", errors="ignore")
            # Rating reports typically focus on Asset Quality (GNPA/NNPA) and Capital Adequacy
            text_lower = html_content.lower()
            for metric in self.config["required_metrics"]:
                if metric in text_lower or (metric == "gnpa" and "gross npa" in text_lower):
                    record["metrics_available"][metric] = {
                        "nature": "reported_credit_assessment",
                        "unit": "Percentage / INR Crore",
                    }
                else:
                    record["metrics_missing"].append(metric)

            record["errors_and_restrictions"] = (
                "CRISIL factsheet web pages are accessible without anti-bot blockage. Deep rationale PDFs "
                "require parameterized search or direct document links."
            )
        else:
            record["errors_and_restrictions"] = resp["error"]

        return record

    # --------------------------------------------------------------------------
    # 5. Public Earnings Call Transcripts
    # --------------------------------------------------------------------------
    def test_earnings_call_transcripts(self, bank_id: str, bank_info: Dict[str, Any]) -> Dict[str, Any]:
        transcript_url = bank_info.get("sample_transcript_url", "")
        timestamp = datetime.now(timezone.utc).isoformat()
        logger.info(f"Testing Source 5 (Earnings Call Transcripts) for {bank_id}...")

        record: Dict[str, Any] = {
            "bank_id": bank_id,
            "bank_name": bank_info["name"],
            "source_category": "5_Earnings_Call_Transcripts",
            "url_or_identifier": transcript_url,
            "retrieval_timestamp_utc": timestamp,
            "status": "INITIALIZED",
            "is_machine_readable": False,
            "can_download_pdf": False,
            "can_extract_text": False,
            "doc_publication_date": None,
            "reporting_period": None,
            "metrics_available": {},
            "metrics_missing": [],
            "errors_and_restrictions": None,
        }

        resp = self._http_get(transcript_url)
        record["status"] = f"HTTP_{resp['status_code']}" if resp["status_code"] else "NETWORK_FAILURE"

        if not resp["success"] or len(resp["data"]) == 0:
            record["errors_and_restrictions"] = f"Failed to download transcript: {resp['error']}"
            return record

        if not resp["data"].startswith(b"%PDF"):
            record["errors_and_restrictions"] = (
                f"Transcript link returned non-PDF content (likely server redirect to sitemap or HTML landing). "
                f"Content preview: {resp['data'][:50]!r}"
            )
            return record

        record["can_download_pdf"] = True

        try:
            reader = pypdf.PdfReader(io.BytesIO(resp["data"]))
            full_text = " ".join(p.extract_text() or "" for p in reader.pages)
            if len(full_text.strip()) > 200:
                record["can_extract_text"] = True
                record["is_machine_readable"] = True
                record["status"] = "SUCCESS"

                # Check qualitative & quantitative disclosures in concalls
                text_lower = full_text.lower()
                for metric in self.config["required_metrics"]:
                    if metric in text_lower or (metric == "gnpa" and "gross npa" in text_lower):
                        record["metrics_available"][metric] = {
                            "nature": "management_commentary_and_guidance",
                            "unit": "Discussion / bps / percentage",
                        }
                    else:
                        record["metrics_missing"].append(metric)

                # Heuristic date extraction
                date_match = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+20\d{2}", full_text)
                if date_match:
                    record["doc_publication_date"] = date_match.group(0)

                period_match = re.search(r"Quarter ended\s+([A-Za-z]+\s+\d{1,2},\s+20\d{2})", full_text, re.IGNORECASE)
                if period_match:
                    record["reporting_period"] = period_match.group(1)

        except Exception as e:
            record["status"] = "TRANSCRIPT_PARSE_ERROR"
            record["errors_and_restrictions"] = f"Transcript parsing error: {str(e)}"

        return record

    # --------------------------------------------------------------------------
    # Main Execution Loop
    # --------------------------------------------------------------------------
    def run_all(self):
        logger.info("Starting Phase 0 Feasibility Experiment across 3 institutions and 5 source classes...")
        institutions = self.config["institutions"]

        for bank_id, bank_info in institutions.items():
            logger.info(f"=== Probing {bank_info['name']} ({bank_id}) ===")
            
            # 1. yfinance
            res1 = self.test_yfinance_source(bank_id, bank_info)
            self.results.append(res1)
            time.sleep(1)

            # 2. Bank IR & Results PDF
            res2 = self.test_bank_ir_and_pdfs(bank_id, bank_info)
            self.results.append(res2)
            time.sleep(1)

            # 3. Exchange Filings
            res3 = self.test_exchange_filings(bank_id, bank_info)
            self.results.append(res3)
            time.sleep(1)

            # 4. Credit Rating Reports
            res4 = self.test_credit_rating_reports(bank_id, bank_info)
            self.results.append(res4)
            time.sleep(1)

            # 5. Earnings Call Transcripts
            res5 = self.test_earnings_call_transcripts(bank_id, bank_info)
            self.results.append(res5)
            time.sleep(1)

        # Save structured results
        output_json_path = self.output_dir / "feasibility_results.json"
        with open(output_json_path, "w", encoding="utf-8") as f:
            json.dump(self.results, f, indent=2)
        logger.info(f"Structured results written to {output_json_path}")


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    cfg_file = base_dir / "configs" / "feasibility_config.json"
    out_dir = base_dir / "data"

    runner = SourceFeasibilityTester(config_path=cfg_file, output_dir=out_dir)
    runner.run_all()
