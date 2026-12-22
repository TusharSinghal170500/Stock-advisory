"""
Explicit, deterministic demo fixtures for offline development & UI preview.

Every object emitted here carries `source="demo"` so neither the API nor UI
can ever mistake simulated data for live broker or NSE market data.
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta
from typing import Dict, List

from backend.models import Candle, FundamentalMetrics, MacroSnapshot, NewsItem, Quote


def _trading_dates(count: int, end_date: date | None = None) -> List[str]:
    cur = end_date or date.today()
    out: List[str] = []
    while len(out) < count:
        if cur.weekday() < 5:
            out.append(cur.isoformat())
        cur -= timedelta(days=1)
    out.reverse()
    return out


def _generate_series(
    seed: int,
    base_price: float,
    count: int,
    pattern: str,
) -> List[Candle]:
    rng = random.Random(seed)
    dates = _trading_dates(count)
    closes: List[float] = []

    for i in range(count):
        t = i / max(count - 1, 1)
        noise = rng.gauss(0.0, 0.008)
        if pattern == "uptrend_breakout":
            # Smooth base, double-bottom dip, strong breakout with volume near the end
            wave = 0.04 * math.sin(t * 6.0 * math.pi)
            drift = 0.24 * t
            dip = -0.06 * math.exp(-((t - 0.78) ** 2) / 0.002) - 0.055 * math.exp(
                -((t - 0.88) ** 2) / 0.002
            )
            push = 0.075 * max(0.0, (t - 0.90) / 0.10)
            mult = 1.0 + drift + wave * 0.4 + dip + push + noise
        elif pattern == "steady_pullback":
            drift = 0.28 * t
            pullback = -0.045 * max(0.0, (t - 0.88) / 0.12)
            mult = 1.0 + drift + 0.025 * math.sin(t * 8.0 * math.pi) + pullback + noise
        elif pattern == "extended_rally":
            drift = 0.18 * t + 0.16 * max(0.0, (t - 0.78) / 0.22)
            mult = 1.0 + drift + 0.02 * math.sin(t * 10.0 * math.pi) + noise
        elif pattern == "range_bound":
            mult = 1.0 + 0.06 * math.sin(t * 9.0 * math.pi) + noise
        elif pattern == "downtrend_fade":
            drift = -0.14 * t + 0.05 * math.sin(t * 7.0 * math.pi)
            mult = 1.0 + drift + noise
        else:
            mult = 1.0 + 0.12 * t + 0.03 * math.sin(t * 6.0 * math.pi) + noise

        price = max(base_price * 0.5, base_price * mult)
        closes.append(round(price, 2))

    candles: List[Candle] = []
    for i, d in enumerate(dates):
        prev = closes[i - 1] if i > 0 else closes[i] * 0.996
        c = closes[i]
        o = round(prev + (c - prev) * rng.uniform(0.1, 0.35), 2)
        hi = round(max(o, c) * (1.0 + rng.uniform(0.003, 0.014)), 2)
        lo = round(min(o, c) * (1.0 - rng.uniform(0.003, 0.014)), 2)
        vol = rng.uniform(1_800_000, 3_200_000)
        if pattern == "uptrend_breakout" and i >= count - 4:
            vol *= 2.1  # clear breakout volume confirmation
        delivery = round(rng.uniform(42.0, 68.0), 1)
        candles.append(Candle(date=d, open=o, high=hi, low=lo, close=c, volume=round(vol, 0), delivery_pct=delivery))
    return candles


_DEMO_SPECS = {
    "HDFCBANK": (101, 1460.0, "uptrend_breakout"),
    "ICICIBANK": (202, 1080.0, "uptrend_breakout"),
    "RELIANCE": (303, 1180.0, "extended_rally"),
    "TCS": (404, 3820.0, "range_bound"),
    "INFY": (505, 1690.0, "steady_pullback"),
    "SUNPHARMA": (606, 1620.0, "extended_rally"),
}


def get_demo_ohlcv(symbol: str, days: int = 320) -> List[Candle]:
    sym = symbol.upper()
    seed, base, pattern = _DEMO_SPECS.get(sym, (sum(ord(ch) for ch in sym), 1200.0, "range_bound"))
    return _generate_series(seed=seed, base_price=base, count=max(days, 60), pattern=pattern)


def get_demo_quote(symbol: str, exchange: str = "NSE") -> Quote:
    candles = get_demo_ohlcv(symbol, days=320)
    last = candles[-1]
    prev = candles[-2]
    change = round(last.close - prev.close, 2)
    pct = round((change / prev.close) * 100.0, 2) if prev.close > 0 else 0.0
    return Quote(
        symbol=symbol.upper(),
        exchange=exchange.upper(),
        ltp=last.close,
        open=last.open,
        high=last.high,
        low=last.low,
        prev_close=prev.close,
        volume=last.volume,
        change=change,
        change_pct=pct,
        source="demo",
        timestamp=last.date,
    )


def get_demo_fundamentals(symbol: str, template: str = "NON_FINANCIAL") -> FundamentalMetrics:
    today = date.today().isoformat()
    sym = symbol.upper()
    presets: Dict[str, FundamentalMetrics] = {
        "HDFCBANK": FundamentalMetrics(
            symbol="HDFCBANK",
            template="BANK_NBFC",
            as_of_date=today,
            source="demo",
            roe_pct=16.8,
            revenue_growth_3y_pct=17.4,
            eps_growth_3y_pct=16.2,
            latest_qtr_yoy_profit_pct=12.8,
            promoter_holding_pct=0.0,  # Widely held institution
            promoter_change_qoq_pct=0.0,
            promoter_pledge_pct=0.0,
            pe_ratio=18.2,
            pe_5y_median=21.5,
            pb_ratio=2.6,
            pb_5y_median=3.2,
            valuation_percentile_5y=34.0,
            dividend_yield_pct=1.2,
            roa_pct=1.9,
            nim_pct=3.55,
            gnpa_pct=1.36,
            nnpa_pct=0.41,
            casa_pct=36.0,
            car_pct=19.2,
            cost_of_equity_pct=12.5,
            retention_ratio=0.80,
            days_to_earnings=24,
        ),
        "ICICIBANK": FundamentalMetrics(
            symbol="ICICIBANK",
            template="BANK_NBFC",
            as_of_date=today,
            source="demo",
            roe_pct=18.6,
            revenue_growth_3y_pct=19.5,
            eps_growth_3y_pct=21.8,
            latest_qtr_yoy_profit_pct=16.4,
            promoter_holding_pct=0.0,
            promoter_change_qoq_pct=0.0,
            promoter_pledge_pct=0.0,
            pe_ratio=19.4,
            pe_5y_median=20.0,
            pb_ratio=3.1,
            pb_5y_median=3.0,
            valuation_percentile_5y=56.0,
            dividend_yield_pct=0.8,
            roa_pct=2.35,
            nim_pct=4.32,
            gnpa_pct=1.97,
            nnpa_pct=0.42,
            casa_pct=40.6,
            car_pct=16.3,
            cost_of_equity_pct=12.5,
            retention_ratio=0.82,
            days_to_earnings=19,
        ),
        "RELIANCE": FundamentalMetrics(
            symbol="RELIANCE",
            template="NON_FINANCIAL",
            as_of_date=today,
            source="demo",
            roe_pct=10.6,
            roce_pct=11.2,
            opm_pct=17.4,
            opm_trend="STABLE",
            ocf_to_pat=1.65,
            debt_to_equity=0.42,
            interest_coverage=5.8,
            revenue_growth_3y_pct=11.8,
            eps_growth_3y_pct=9.4,
            latest_qtr_yoy_profit_pct=8.2,
            promoter_holding_pct=50.3,
            promoter_change_qoq_pct=0.0,
            promoter_pledge_pct=0.0,
            pe_ratio=28.4,
            pe_5y_median=25.0,
            ev_ebitda=14.6,
            ev_ebitda_5y_median=12.8,
            valuation_percentile_5y=78.0,
            fcf_positive_years_of_5=4,
            dividend_yield_pct=0.4,
            days_to_earnings=28,
        ),
        "TCS": FundamentalMetrics(
            symbol="TCS",
            template="NON_FINANCIAL",
            as_of_date=today,
            source="demo",
            roe_pct=51.2,
            roce_pct=62.5,
            opm_pct=25.1,
            opm_trend="STABLE",
            ocf_to_pat=0.98,
            debt_to_equity=0.08,
            interest_coverage=68.0,
            revenue_growth_3y_pct=10.2,
            eps_growth_3y_pct=9.5,
            latest_qtr_yoy_profit_pct=6.1,
            promoter_holding_pct=71.8,
            promoter_change_qoq_pct=0.0,
            promoter_pledge_pct=0.0,
            pe_ratio=29.2,
            pe_5y_median=29.8,
            ev_ebitda=20.4,
            ev_ebitda_5y_median=20.8,
            valuation_percentile_5y=52.0,
            fcf_positive_years_of_5=5,
            dividend_yield_pct=1.6,
            days_to_earnings=14,
        ),
        "INFY": FundamentalMetrics(
            symbol="INFY",
            template="NON_FINANCIAL",
            as_of_date=today,
            source="demo",
            roe_pct=31.4,
            roce_pct=39.2,
            opm_pct=21.2,
            opm_trend="EXPANDING",
            ocf_to_pat=1.08,
            debt_to_equity=0.09,
            interest_coverage=44.0,
            revenue_growth_3y_pct=9.6,
            eps_growth_3y_pct=8.9,
            latest_qtr_yoy_profit_pct=7.8,
            promoter_holding_pct=14.6,
            promoter_change_qoq_pct=0.0,
            promoter_pledge_pct=0.0,
            pe_ratio=25.1,
            pe_5y_median=26.4,
            ev_ebitda=17.1,
            ev_ebitda_5y_median=17.8,
            valuation_percentile_5y=46.0,
            fcf_positive_years_of_5=5,
            dividend_yield_pct=2.3,
            days_to_earnings=2,  # Triggers earnings blackout gate honestly
        ),
        "SUNPHARMA": FundamentalMetrics(
            symbol="SUNPHARMA",
            template="NON_FINANCIAL",
            as_of_date=today,
            source="demo",
            roe_pct=17.5,
            roce_pct=20.4,
            opm_pct=27.6,
            opm_trend="EXPANDING",
            ocf_to_pat=1.12,
            debt_to_equity=0.06,
            interest_coverage=36.0,
            revenue_growth_3y_pct=12.4,
            eps_growth_3y_pct=18.2,
            latest_qtr_yoy_profit_pct=21.0,
            promoter_holding_pct=54.5,
            promoter_change_qoq_pct=0.0,
            promoter_pledge_pct=0.0,
            pe_ratio=39.5,
            pe_5y_median=29.0,
            ev_ebitda=26.2,
            ev_ebitda_5y_median=18.5,
            valuation_percentile_5y=93.0,  # Triggers expensive valuation gate
            fcf_positive_years_of_5=5,
            dividend_yield_pct=0.8,
            days_to_earnings=31,
        ),
    }
    if sym in presets:
        return presets[sym]
    return FundamentalMetrics(
        symbol=sym,
        template=template,
        as_of_date=today,
        source="demo",
        roe_pct=16.0,
        roce_pct=18.0,
        opm_pct=16.0,
        opm_trend="STABLE",
        ocf_to_pat=0.95,
        debt_to_equity=0.35,
        interest_coverage=9.0,
        revenue_growth_3y_pct=12.0,
        eps_growth_3y_pct=13.0,
        latest_qtr_yoy_profit_pct=11.0,
        promoter_holding_pct=52.0,
        promoter_pledge_pct=0.0,
        pe_ratio=24.0,
        pe_5y_median=24.0,
        valuation_percentile_5y=50.0,
        fcf_positive_years_of_5=4,
        days_to_earnings=25,
    )


def get_demo_macro() -> MacroSnapshot:
    return MacroSnapshot(
        as_of=date.today().isoformat(),
        nifty50=24_820.5,
        nifty50_change_pct=0.64,
        india_vix=13.4,
        usdinr=84.55,
        usdinr_change_pct=0.08,
        brent_crude=73.2,
        brent_change_pct=-0.9,
        gold_usd=2640.0,
        gold_change_pct=0.4,
        us10y_yield=4.22,
        us10y_change_bps=-3.0,
        dxy=106.1,
        dxy_change_pct=-0.18,
        fii_net_cr=1420.0,
        dii_net_cr=1185.0,
        fii_streak_days=3,
        regime="RISK_ON",
        source="demo",
    )


def get_demo_news(symbol: str | None = None) -> List[NewsItem]:
    today = date.today().isoformat()
    all_news = [
        NewsItem(
            title="RBI liquidity commentary supports large private sector banks ahead of Q4 credit cycle",
            source="Demo • ET Markets",
            scope="INDIA_LOCAL",
            published=f"{today}T09:00:00Z",
            url="https://economictimes.indiatimes.com",
            sentiment_score=45.0,
            summary="Stable deposit growth and healthy asset quality remain tailwinds for Tier-1 lenders.",
            symbol="HDFCBANK",
        ),
        NewsItem(
            title="ICICI Bank maintains industry-leading ROA and low slippages in quarterly update",
            source="Demo • Business Standard",
            scope="INDIA_LOCAL",
            published=f"{today}T08:30:00Z",
            url="https://www.business-standard.com",
            sentiment_score=60.0,
            summary="Strong retail and business banking book supports earnings visibility.",
            symbol="ICICIBANK",
        ),
        NewsItem(
            title="US 10Y Treasury yield eases slightly; Fed tone keeps IT client budgets cautious",
            source="Demo • Global Macro",
            scope="GLOBAL",
            published=f"{today}T07:15:00Z",
            url="https://newsapi.org",
            sentiment_score=10.0,
            summary="Lower yields offer valuation support while discretionary tech spending recovers gradually.",
            symbol="TCS",
        ),
        NewsItem(
            title="Infosys board meeting scheduled for quarterly financial results",
            source="Demo • NSE Filing",
            scope="CORPORATE_FILING",
            published=f"{today}T06:45:00Z",
            url="https://www.nseindia.com",
            sentiment_score=0.0,
            summary="Earnings blackout window active — avoid fresh aggressive entries until results digest.",
            symbol="INFY",
        ),
        NewsItem(
            title="Brent crude softens below $74/bbl, easing India import inflation concerns",
            source="Demo • Global Macro",
            scope="GLOBAL",
            published=f"{today}T05:20:00Z",
            url="https://newsapi.org",
            sentiment_score=35.0,
            summary="Lower crude is broadly constructive for domestic inflation, rupee stability, and margins.",
            symbol="RELIANCE",
        ),
        NewsItem(
            title="US specialty pharma channel checks healthy, but valuations near multi-year peak",
            source="Demo • LiveMint",
            scope="INDIA_LOCAL",
            published=f"{today}T04:50:00Z",
            url="https://www.livemint.com",
            sentiment_score=20.0,
            summary="Earnings momentum remains solid; risk-reward tighter at elevated multiples.",
            symbol="SUNPHARMA",
        ),
        NewsItem(
            title="FIIs turn net buyers for 3 consecutive sessions alongside steady DII inflows",
            source="Demo • NSE Flows",
            scope="INDIA_LOCAL",
            published=f"{today}T03:00:00Z",
            url="https://www.nseindia.com",
            sentiment_score=50.0,
            summary="Sustained institutional participation supports large-cap breakouts.",
            symbol=None,
        ),
    ]
    if not symbol:
        return all_news
    sym = symbol.upper()
    return [n for n in all_news if n.symbol == sym or n.symbol is None]
