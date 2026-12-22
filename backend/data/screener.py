"""
Polite Screener.in live fundamentals client & parser (zero auth required).

Uses the real, verified Screener.in endpoints:
  1. Search API:  GET /api/company/search/?q={SYMBOL}
  2. Company page: GET /company/{SYMBOL}/consolidated/ (fallback standalone)
  3. 5Y PE chart:  GET /api/company/{id}/chart/?q=Price+to+Earning-Median+PE-EPS&days=1825&consolidated={bool}

Extracts:
  - Top ratios: Market Cap, Current Price, Stock P/E, Book Value (-> P/B), Div Yield, ROCE, ROE
  - Profit & Loss: OPM % (+ 3Y trend), Interest Coverage, 3Y EPS CAGR
  - Balance Sheet: Debt / Equity, Total Assets (-> Bank ROA)
  - Cash Flow: OCF/PAT, FCF positive years (out of 5)
  - Quarters: Latest quarter YoY profit %, Bank Gross NPA % & Net NPA %
  - Ranges tables: 3Y Compounded Sales Growth & Profit Growth
  - Shareholding: Latest Promoter holding % & QoQ change
  - 5Y PE chart: Exact 5Y Median P/E & 5Y P/E valuation percentile
"""

from __future__ import annotations

import re
import threading
import time
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from backend.models import FundamentalMetrics

_BASE_URL = "https://www.screener.in"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
}
_MIN_REQUEST_INTERVAL_SEC = 0.45
_SCREENER_LOCK = threading.Lock()
_last_request_ts = 0.0


def _throttle() -> None:
    global _last_request_ts
    now = time.monotonic()
    wait = _MIN_REQUEST_INTERVAL_SEC - (now - _last_request_ts)
    if wait > 0:
        time.sleep(wait)
    _last_request_ts = time.monotonic()


def _parse_num(raw: Any) -> Optional[float]:
    if raw is None:
        return None
    s = str(raw).replace(",", "").replace("%", "").replace("₹", "").strip()
    if not s or s in ("—", "-", "NA", "N/A"):
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _parse_table_rows(section) -> Tuple[List[str], Dict[str, List[Optional[float]]]]:
    """Return (headers, {normalized_row_label: [float|None, ...]}) for first table in section."""
    if section is None:
        return [], {}
    table = section.select_one("table")
    if table is None:
        return [], {}
    headers = [th.get_text(" ", strip=True) for th in table.select("thead th")]
    rows: Dict[str, List[Optional[float]]] = {}
    for tr in table.select("tbody tr"):
        tds = tr.select("td")
        if len(tds) < 2:
            continue
        label = re.sub(r"\s*\+\s*$", "", tds[0].get_text(" ", strip=True)).strip()
        label = re.sub(r"\s+", " ", label).lower()
        if not label or label == "raw pdf":
            continue
        vals = [_parse_num(td.get_text(" ", strip=True)) for td in tds[1:]]
        # Keep first occurrence (Screener sometimes shows quarterly + yearly in shareholding)
        if label not in rows:
            rows[label] = vals
    return headers, rows


def _last_valid(vals: List[Optional[float]], skip_ttm: bool = False, headers: Optional[List[str]] = None) -> Optional[float]:
    if not vals:
        return None
    data_headers = headers[1:] if (headers and len(headers) == len(vals) + 1) else None
    for i in range(len(vals) - 1, -1, -1):
        if skip_ttm and data_headers and "ttm" in data_headers[i].lower():
            continue
        if vals[i] is not None:
            return vals[i]
    return None


def _compute_cagr(vals: List[Optional[float]], years: int = 3) -> Optional[float]:
    clean = [v for v in vals if v is not None]
    if len(clean) < years + 1:
        return None
    end_v = clean[-1]
    start_v = clean[-(years + 1)]
    if start_v <= 0 or end_v <= 0:
        return None
    return round(((end_v / start_v) ** (1.0 / years) - 1.0) * 100.0, 2)


def _compute_opm_trend(opm_vals: List[Optional[float]]) -> Optional[str]:
    clean = [v for v in opm_vals if v is not None]
    if len(clean) < 3:
        return None
    recent = clean[-1]
    prior = sum(clean[-4:-1]) / len(clean[-4:-1])
    diff = recent - prior
    if diff >= 1.5:
        return "EXPANDING"
    if diff <= -1.5:
        return "COMPRESSING"
    return "STABLE"


def parse_screener_html(
    symbol: str,
    html_text: str,
    template: str = "NON_FINANCIAL",
    pe_chart_json: Optional[Dict[str, Any]] = None,
) -> FundamentalMetrics:
    """Pure parser converting Screener.in HTML + optional PE chart JSON to FundamentalMetrics."""
    from bs4 import BeautifulSoup  # type: ignore

    soup = BeautifulSoup(html_text, "html.parser")
    sym = symbol.upper()
    tmpl = template.upper()

    # 1. Top ratios
    top: Dict[str, List[Optional[float]]] = {}
    for li in soup.select("#top-ratios li"):
        name_el = li.select_one(".name")
        if not name_el:
            continue
        key = name_el.get_text(" ", strip=True).lower()
        nums = [_parse_num(n.get_text(strip=True)) for n in li.select(".number")]
        top[key] = nums

    cur_price = top.get("current price", [None])[0]
    pe_ratio = top.get("stock p/e", [None])[0]
    book_value = top.get("book value", [None])[0]
    div_yield = top.get("dividend yield", [None])[0]
    roce = top.get("roce", [None])[0]
    roe = top.get("roe", [None])[0]
    pb_ratio = (
        round(cur_price / book_value, 2)
        if (cur_price is not None and book_value is not None and book_value > 0)
        else None
    )

    # 2. Compounded ranges tables
    sales_g_3y: Optional[float] = None
    profit_g_3y: Optional[float] = None
    for tbl in soup.select("table.ranges-table"):
        th = tbl.select_one("th")
        if not th:
            continue
        title = th.get_text(" ", strip=True).lower()
        for tr in tbl.select("tr"):
            tds = tr.select("td")
            if len(tds) >= 2 and "3 year" in tds[0].get_text(" ", strip=True).lower():
                val = _parse_num(tds[1].get_text(" ", strip=True))
                if "sales" in title:
                    sales_g_3y = val
                elif "profit" in title:
                    profit_g_3y = val

    # 3. Profit & Loss
    pl_hdrs, pl_rows = _parse_table_rows(soup.select_one("#profit-loss"))
    op_profit_vals = pl_rows.get("operating profit") or pl_rows.get("financing profit") or []
    opm_vals = pl_rows.get("opm %") or pl_rows.get("financing margin %") or []
    interest_vals = pl_rows.get("interest") or []
    net_profit_vals = pl_rows.get("net profit") or []
    eps_vals = pl_rows.get("eps in rs") or []

    # Exclude trailing TTM for balance-sheet / cash-flow ratios
    opm_pct = _last_valid(opm_vals, skip_ttm=False, headers=pl_hdrs)
    opm_trend = _compute_opm_trend([v for i, v in enumerate(opm_vals) if not (i < len(pl_hdrs) - 1 and "ttm" in pl_hdrs[i + 1].lower())])
    last_op_profit = _last_valid(op_profit_vals, skip_ttm=True, headers=pl_hdrs)
    last_interest = _last_valid(interest_vals, skip_ttm=True, headers=pl_hdrs)
    last_net_profit_fy = _last_valid(net_profit_vals, skip_ttm=True, headers=pl_hdrs)

    interest_cov: Optional[float] = None
    if tmpl != "BANK_NBFC" and last_op_profit is not None and last_interest is not None and last_interest > 0:
        interest_cov = round(last_op_profit / last_interest, 2)

    eps_no_ttm = [
        v for i, v in enumerate(eps_vals) if not (i < len(pl_hdrs) - 1 and "ttm" in pl_hdrs[i + 1].lower())
    ]
    eps_g_3y = _compute_cagr(eps_no_ttm, years=3)
    if eps_g_3y is None and profit_g_3y is not None:
        eps_g_3y = profit_g_3y

    # 4. Balance Sheet
    bs_hdrs, bs_rows = _parse_table_rows(soup.select_one("#balance-sheet"))
    eq_cap = _last_valid(bs_rows.get("equity capital", []), headers=bs_hdrs)
    reserves = _last_valid(bs_rows.get("reserves", []), headers=bs_hdrs)
    borrowings = _last_valid(bs_rows.get("borrowings") or bs_rows.get("borrowing") or [], headers=bs_hdrs)
    total_assets = _last_valid(bs_rows.get("total assets", []), headers=bs_hdrs)

    debt_to_equity: Optional[float] = None
    if tmpl != "BANK_NBFC" and borrowings is not None and eq_cap is not None and reserves is not None:
        equity = eq_cap + reserves
        if equity > 0:
            debt_to_equity = round(borrowings / equity, 2)

    roa_pct: Optional[float] = None
    if tmpl == "BANK_NBFC" and last_net_profit_fy is not None and total_assets is not None and total_assets > 0:
        roa_pct = round((last_net_profit_fy / total_assets) * 100.0, 2)

    # 5. Cash Flow
    cf_hdrs, cf_rows = _parse_table_rows(soup.select_one("#cash-flow"))
    ocf_vals = cf_rows.get("cash from operating activity", [])
    fcf_vals = cf_rows.get("free cash flow", [])
    last_ocf = _last_valid(ocf_vals, headers=cf_hdrs)

    ocf_to_pat: Optional[float] = None
    if tmpl != "BANK_NBFC" and last_ocf is not None and last_net_profit_fy is not None and last_net_profit_fy > 0:
        ocf_to_pat = round(last_ocf / last_net_profit_fy, 2)

    fcf_clean = [v for v in fcf_vals if v is not None]
    fcf_pos_5 = None
    if fcf_clean:
        recent_fcf = fcf_clean[-5:]
        fcf_pos_5 = sum(1 for v in recent_fcf if v > 0)

    # 6. Quarters (YoY profit % + Bank GNPA/NNPA)
    q_hdrs, q_rows = _parse_table_rows(soup.select_one("#quarters"))
    gnpa_pct = _last_valid(q_rows.get("gross npa %", []), headers=q_hdrs)
    nnpa_pct = _last_valid(q_rows.get("net npa %", []), headers=q_hdrs)

    q_np = q_rows.get("net profit", [])
    latest_qtr_yoy: Optional[float] = None
    if len(q_np) >= 5 and q_np[-1] is not None and q_np[-5] is not None and q_np[-5] > 0:
        latest_qtr_yoy = round(((q_np[-1] - q_np[-5]) / abs(q_np[-5])) * 100.0, 2)

    # 7. Shareholding (Promoter % + QoQ change)
    sh_hdrs, sh_rows = _parse_table_rows(soup.select_one("#shareholding"))
    prom_vals = sh_rows.get("promoters", [])
    prom_clean = [v for v in prom_vals if v is not None]
    promoter_holding = prom_clean[-1] if prom_clean else None
    promoter_qoq = (
        round(prom_clean[-1] - prom_clean[-2], 2) if len(prom_clean) >= 2 else None
    )

    # 8. 5Y P/E chart -> exact Median P/E and 5Y Valuation Percentile
    pe_5y_median: Optional[float] = None
    val_pct_5y: Optional[float] = None
    if pe_chart_json and isinstance(pe_chart_json, dict):
        datasets = pe_chart_json.get("datasets", [])
        pe_series: List[float] = []
        for ds in datasets:
            metric = str(ds.get("metric", "")).lower()
            vals = ds.get("values", [])
            if metric == "median pe" and vals:
                pe_5y_median = _parse_num(vals[-1][1])
            elif metric == "price to earning" and vals:
                for pair in vals:
                    if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                        num = _parse_num(pair[1])
                        if num is not None and num > 0:
                            pe_series.append(num)
        if pe_series:
            ref_pe = pe_ratio if pe_ratio is not None else pe_series[-1]
            below = sum(1 for v in pe_series if v <= ref_pe)
            val_pct_5y = round((below / len(pe_series)) * 100.0, 1)
            if pe_5y_median is None:
                pe_sorted = sorted(pe_series)
                mid = len(pe_sorted) // 2
                pe_5y_median = round(pe_sorted[mid], 2)

    return FundamentalMetrics(
        symbol=sym,
        template=tmpl,
        as_of_date=date.today().isoformat(),
        source="screener",
        roe_pct=roe,
        roce_pct=roce if tmpl != "BANK_NBFC" else None,
        opm_pct=opm_pct if tmpl != "BANK_NBFC" else None,
        opm_trend=opm_trend if tmpl != "BANK_NBFC" else None,
        ocf_to_pat=ocf_to_pat,
        debt_to_equity=debt_to_equity,
        interest_coverage=interest_cov,
        revenue_growth_3y_pct=sales_g_3y,
        eps_growth_3y_pct=eps_g_3y,
        latest_qtr_yoy_profit_pct=latest_qtr_yoy,
        promoter_holding_pct=promoter_holding,
        promoter_change_qoq_pct=promoter_qoq,
        promoter_pledge_pct=None,  # Screener requires separate JS/pledge row; NSE XBRL can fill later
        pe_ratio=pe_ratio,
        pe_5y_median=pe_5y_median,
        pb_ratio=pb_ratio,
        valuation_percentile_5y=val_pct_5y,
        dividend_yield_pct=div_yield,
        fcf_positive_years_of_5=fcf_pos_5,
        roa_pct=roa_pct,
        gnpa_pct=gnpa_pct,
        nnpa_pct=nnpa_pct,
    )


def fetch_screener_fundamentals(
    symbol: str,
    template: str = "NON_FINANCIAL",
) -> Optional[FundamentalMetrics]:
    """Fetch and parse live fundamentals from Screener.in politely with rate limiting."""
    try:
        import httpx  # type: ignore
    except ImportError:
        return None

    sym = symbol.upper()
    with _SCREENER_LOCK:
        try:
            with httpx.Client(headers=_HEADERS, follow_redirects=True, timeout=12.0) as client:
                _throttle()
                s_resp = client.get(f"{_BASE_URL}/api/company/search/", params={"q": sym})
                if s_resp.status_code != 200:
                    return None
                matches = s_resp.json()
                if not isinstance(matches, list) or not matches:
                    return None

                # Prefer exact symbol URL match
                chosen = matches[0]
                for m in matches:
                    u = str(m.get("url", "")).upper()
                    if f"/COMPANY/{sym}/" in u:
                        chosen = m
                        break

                comp_id = chosen.get("id")
                comp_url = str(chosen.get("url", f"/company/{sym}/consolidated/"))
                if not comp_url.startswith("/"):
                    comp_url = f"/{comp_url}"
                is_consolidated = "consolidated" in comp_url.lower()

                _throttle()
                page_resp = client.get(f"{_BASE_URL}{comp_url}")
                if page_resp.status_code == 404 and is_consolidated:
                    _throttle()
                    comp_url = f"/company/{sym}/"
                    is_consolidated = False
                    page_resp = client.get(f"{_BASE_URL}{comp_url}")
                if page_resp.status_code != 200:
                    return None

                pe_chart_json: Optional[Dict[str, Any]] = None
                if comp_id:
                    _throttle()
                    c_resp = client.get(
                        f"{_BASE_URL}/api/company/{comp_id}/chart/",
                        params={
                            "q": "Price to Earning-Median PE-EPS",
                            "days": "1825",
                            "consolidated": "true" if is_consolidated else "false",
                        },
                    )
                    if c_resp.status_code == 200:
                        try:
                            pe_chart_json = c_resp.json()
                        except Exception:
                            pe_chart_json = None

            metrics = parse_screener_html(
                symbol=sym,
                html_text=page_resp.text,
                template=template,
                pe_chart_json=pe_chart_json,
            )

            # On Screener.in, bank Gross/Net NPA % rows are empty on /consolidated/
            # and populated on standalone /company/{SYMBOL}/.
            if (
                template.upper() == "BANK_NBFC"
                and is_consolidated
                and (metrics.gnpa_pct is None or metrics.nnpa_pct is None)
            ):
                try:
                    with httpx.Client(headers=_HEADERS, follow_redirects=True, timeout=12.0) as client:
                        _throttle()
                        st_resp = client.get(f"{_BASE_URL}/company/{sym}/")
                        if st_resp.status_code == 200:
                            st_m = parse_screener_html(sym, st_resp.text, template=template)
                            from dataclasses import replace

                            updates: Dict[str, Any] = {}
                            if metrics.gnpa_pct is None and st_m.gnpa_pct is not None:
                                updates["gnpa_pct"] = st_m.gnpa_pct
                            if metrics.nnpa_pct is None and st_m.nnpa_pct is not None:
                                updates["nnpa_pct"] = st_m.nnpa_pct
                            if updates:
                                metrics = replace(metrics, **updates)
                except Exception:
                    pass

            return metrics
        except Exception:
            return None
