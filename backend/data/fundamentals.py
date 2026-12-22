"""
Fundamentals loader supporting NON_FINANCIAL and BANK_NBFC templates.

Live priority chain:
  1. Same-day SQLite snapshot cache (avoids re-scraping Screener.in across restarts)
  2. Screener.in live parser (ROCE, ROE, OPM + trend, OCF/PAT, D/E, Interest Cov,
     3Y Sales/EPS growth, Promoter %, FCF 5Y, Bank ROA/GNPA/NNPA, 5Y PE median & percentile)
  3. yfinance gap-fill / fallback (fills any missing fields cleanly)
"""

from __future__ import annotations

import threading
import time
from dataclasses import replace
from datetime import date
from typing import Dict, Optional, Tuple

from backend.data.demo_fixtures import get_demo_fundamentals
from backend.data.nse import nse_client
from backend.data.screener import fetch_screener_fundamentals
from backend.models import FundamentalMetrics
from backend.storage import AdvisoryStore

_FUND_TTL_SEC = 6 * 3600.0  # 6 hours in-memory


def _merge_metrics(primary: FundamentalMetrics, fallback: FundamentalMetrics) -> FundamentalMetrics:
    """Fill only None fields in `primary` using `fallback`."""
    kwargs: Dict[str, object] = {}
    used_fallback = False
    for field_name in primary.__dataclass_fields__:
        if field_name in ("symbol", "template", "as_of_date", "source"):
            continue
        if getattr(primary, field_name) is None and getattr(fallback, field_name) is not None:
            kwargs[field_name] = getattr(fallback, field_name)
            used_fallback = True
    if not used_fallback:
        return primary
    kwargs["source"] = f"{primary.source}+{fallback.source}"
    return replace(primary, **kwargs)


def _fetch_yfinance_fundamentals(sym: str, tmpl: str) -> Optional[FundamentalMetrics]:
    try:
        import yfinance as yf  # type: ignore

        info = yf.Ticker(f"{sym}.NS").info or {}
        if not info:
            return None
        roe = info.get("returnOnEquity")
        roe_pct = round(roe * 100.0, 2) if isinstance(roe, (int, float)) else None
        roa = info.get("returnOnAssets")
        roa_pct = round(roa * 100.0, 2) if isinstance(roa, (int, float)) else None
        de = info.get("debtToEquity")
        de_ratio = round(de / 100.0, 2) if isinstance(de, (int, float)) else None
        opm = info.get("operatingMargins")
        opm_pct = round(opm * 100.0, 2) if isinstance(opm, (int, float)) else None
        rev_g = info.get("revenueGrowth")
        eps_g = info.get("earningsGrowth")
        div_y = info.get("dividendYield")
        div_pct = None
        if isinstance(div_y, (int, float)):
            div_pct = round(div_y if div_y > 0.25 else div_y * 100.0, 2)
        return FundamentalMetrics(
            symbol=sym,
            template=tmpl,
            as_of_date=date.today().isoformat(),
            source="yfinance",
            roe_pct=roe_pct,
            roa_pct=roa_pct,
            opm_pct=opm_pct,
            debt_to_equity=de_ratio,
            pe_ratio=round(float(info["trailingPE"]), 2) if info.get("trailingPE") else None,
            pb_ratio=round(float(info["priceToBook"]), 2) if info.get("priceToBook") else None,
            revenue_growth_3y_pct=round(rev_g * 100.0, 2) if isinstance(rev_g, (int, float)) else None,
            eps_growth_3y_pct=round(eps_g * 100.0, 2) if isinstance(eps_g, (int, float)) else None,
            dividend_yield_pct=div_pct,
        )
    except Exception:
        return None


class FundamentalsService:
    """Loads fundamentals (demo offline; Screener.in + yfinance live) and snapshots them."""

    def __init__(self, store: AdvisoryStore, data_mode: str = "demo") -> None:
        self.store = store
        self.data_mode = data_mode.lower()
        self._lock = threading.Lock()
        self._cache: Dict[Tuple[str, str], Tuple[float, FundamentalMetrics]] = {}

    def get_metrics(self, symbol: str, template: str = "NON_FINANCIAL") -> FundamentalMetrics:
        sym = symbol.upper()
        tmpl = template.upper()

        if self.data_mode == "demo":
            metrics = get_demo_fundamentals(sym, template=tmpl)
            self.store.save_fundamentals(metrics)
            return metrics

        now = time.monotonic()
        today_str = date.today().isoformat()
        key = (sym, tmpl)

        # 1. In-memory TTL cache
        with self._lock:
            cached = self._cache.get(key)
            if cached and (now - cached[0]) < _FUND_TTL_SEC:
                return cached[1]

        # 2. Same-day SQLite snapshot cache (only reuse if Screener-backed!)
        disk = self.store.get_latest_fundamentals(sym, max_age_date=today_str)
        if disk and disk.template == tmpl and "screener" in disk.source:
            metrics = disk
        else:
            # 3. Live Screener.in -> yfinance gap-fill
            screener_m = fetch_screener_fundamentals(sym, template=tmpl)
            yf_m = _fetch_yfinance_fundamentals(sym, tmpl)

            if screener_m and yf_m:
                metrics = _merge_metrics(screener_m, yf_m)
            elif screener_m:
                metrics = screener_m
            elif yf_m:
                metrics = yf_m
            elif disk:
                # Stale fallback beats returning empty if network momentarily blips
                metrics = disk
            else:
                metrics = FundamentalMetrics(
                    symbol=sym,
                    template=tmpl,
                    as_of_date=today_str,
                    source="unavailable",
                )

        # Attach live upcoming earnings date from NSE board meetings when available
        if metrics.source != "unavailable":
            try:
                earnings_map = nse_client.get_upcoming_earnings_map()
                if sym in earnings_map:
                    metrics = replace(metrics, days_to_earnings=earnings_map[sym])
            except Exception:
                pass
            self.store.save_fundamentals(metrics)
            with self._lock:
                self._cache[key] = (now, metrics)
        return metrics
