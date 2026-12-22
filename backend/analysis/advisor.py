"""
6-Gate Resilient Confluence Advisor.

Strictly advisory — zero order execution anywhere.
Every recommendation transparently exposes all 6 gates:
  1. Regime & Event Check (earnings blackout, India VIX, major adverse news)
  2. Fundamental Quality (sector-aware -100..+100 + hard red flags)
  3. Valuation Band (5Y historical percentile sanity check)
  4. Multi-Timeframe Chart & Pattern (Weekly + Daily + S/R + volume)
  5. Historical Edge (next-bar-open backtest + walk-forward after Indian costs)
  6. Portfolio & Sizing Fit (read-only holdings, concentration caps, ATR qty)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.analysis.backtest import run_confluence_backtest
from backend.analysis.fundamentals_scorer import score_fundamentals
from backend.analysis.indicators import ema_series, sma_series
from backend.analysis.patterns import analyse_technicals
from backend.analysis.sizing import build_sizing_plan
from backend.config import AppConfig, WatchlistItem
from backend.data.fundamentals import FundamentalsService
from backend.data.market_data import MarketDataService
from backend.data.news_macro import NewsMacroService
from backend.models import (
    AdviceCard,
    Candle,
    FundamentalMetrics,
    GateResult,
    Holding,
    MacroSnapshot,
    NewsItem,
)


def _build_price_series(candles: List[Candle], limit: int = 120) -> List[Dict[str, Any]]:
    closes = [c.close for c in candles]
    e20 = ema_series(closes, 20)
    e50 = ema_series(closes, 50)
    s200 = sma_series(closes, 200)
    start = max(0, len(candles) - limit)
    out: List[Dict[str, Any]] = []
    for i in range(start, len(candles)):
        c = candles[i]
        out.append(
            {
                "date": c.date,
                "open": c.open,
                "high": c.high,
                "low": c.low,
                "close": c.close,
                "volume": c.volume,
                "ema20": round(e20[i], 2) if e20[i] is not None else None,
                "ema50": round(e50[i], 2) if e50[i] is not None else None,
                "sma200": round(s200[i], 2) if s200[i] is not None else None,
            }
        )
    return out


def evaluate_stock(
    item: WatchlistItem,
    candles: List[Candle],
    metrics: FundamentalMetrics,
    macro: MacroSnapshot,
    news: List[NewsItem],
    config: AppConfig,
    available_cash: float,
    total_capital: float,
    holdings_by_symbol: Dict[str, Holding],
    sector_exposure: Dict[str, float],
) -> AdviceCard:
    risk = config.risk
    tech = analyse_technicals(item.symbol, candles)
    fund = score_fundamentals(metrics, max_pledge_pct=risk.max_pledge_pct)
    bt = run_confluence_backtest(
        symbol=item.symbol,
        candles=candles,
        costs=risk.costs,
        initial_capital=100_000.0,
        min_trades=risk.min_backtest_trades,
        atr_stop_mult=risk.atr_stop_multiplier,
    )

    holding = holdings_by_symbol.get(item.symbol.upper())
    has_holding = holding is not None and holding.quantity > 0
    avg_news_sent = (
        sum(n.sentiment_score for n in news) / len(news) if news else 0.0
    )

    # ── Gate 1: Regime & Event Check ──────────────────────────
    g1_details: List[str] = []
    g1_status = "PASS"
    g1_score = 30.0
    if metrics.days_to_earnings is not None and 0 <= metrics.days_to_earnings <= risk.earnings_blackout_days:
        g1_status = "FAIL"
        g1_score = -40.0
        g1_details.append(f"Earnings blackout: results in {metrics.days_to_earnings} day(s).")
    if macro.india_vix is not None and macro.india_vix >= 25:
        if g1_status != "FAIL":
            g1_status = "WARN"
        g1_score -= 35.0
        g1_details.append(f"Extreme India VIX ({macro.india_vix:.1f}) — position sizing halved.")
    elif macro.india_vix is not None and macro.india_vix >= 18:
        if g1_status == "PASS":
            g1_status = "WARN"
        g1_score -= 10.0
        g1_details.append(f"Elevated India VIX ({macro.india_vix:.1f}).")
    if avg_news_sent <= -50:
        g1_status = "FAIL"
        g1_score -= 40.0
        g1_details.append(f"Strongly negative local/global news ({avg_news_sent:+.0f}).")
    elif avg_news_sent >= 25:
        g1_score += 20.0
        g1_details.append(f"Constructive news sentiment ({avg_news_sent:+.0f}).")
    if not g1_details:
        g1_details.append(f"Macro regime {macro.regime}, VIX {macro.india_vix or 'N/A'}, no event blackout.")
    gate1 = GateResult(
        gate="1. Regime & Event",
        status=g1_status,
        score=round(max(-100.0, min(100.0, g1_score)), 1),
        summary=g1_details[0],
        details=g1_details,
    )

    # ── Gate 2: Fundamental Quality ───────────────────────────
    if fund.red_flags and any("pledge" in f.lower() or "unavailable" in f.lower() for f in fund.red_flags):
        g2_status = "FAIL"
    elif fund.score >= risk.min_fundamental_score:
        g2_status = "PASS"
    elif fund.score >= 0:
        g2_status = "WARN"
    else:
        g2_status = "FAIL"
    gate2 = GateResult(
        gate="2. Fundamental Quality",
        status=g2_status,
        score=fund.score,
        summary=f"Grade {fund.quality_grade} ({fund.score:+.0f}/100, {item.template})",
        details=fund.strengths + fund.red_flags or ["Balanced fundamental profile."],
    )

    # ── Gate 3: Valuation Band ────────────────────────────────
    val_pct = metrics.valuation_percentile_5y
    if fund.valuation_status == "EXPENSIVE" or (val_pct is not None and val_pct >= risk.max_valuation_percentile):
        g3_status = "WARN"
        g3_score = -35.0
        g3_sum = (
            f"Expensive ({val_pct:.0f}th 5Y pct)"
            if val_pct is not None
            else "Expensive vs 5Y median"
        )
    elif fund.valuation_status == "ATTRACTIVE":
        g3_status = "PASS"
        g3_score = 45.0
        g3_sum = (
            f"Attractive ({val_pct:.0f}th 5Y pct)"
            if val_pct is not None
            else "Discount to 5Y median"
        )
    elif fund.valuation_status == "FAIR":
        g3_status = "PASS"
        g3_score = 10.0
        g3_sum = "Fair vs 5Y historical band"
    else:
        g3_status = "WARN"
        g3_score = 0.0
        g3_sum = "Valuation history unavailable"
    g3_details = [g3_sum]
    if fund.justified_pbv is not None and metrics.pb_ratio is not None:
        g3_details.append(f"Bank Gordon P/BV: justified {fund.justified_pbv:.2f}x vs current {metrics.pb_ratio:.2f}x.")
    gate3 = GateResult(
        gate="3. Valuation Band",
        status=g3_status,
        score=g3_score,
        summary=g3_sum,
        details=g3_details,
    )

    # ── Gate 4: Multi-Timeframe Chart & Pattern ───────────────
    if tech.score >= 25 and tech.trend_weekly != "DOWNTREND":
        g4_status = "PASS"
    elif tech.score <= -25:
        g4_status = "FAIL"
    else:
        g4_status = "WARN"
    pattern_summary = (
        ", ".join(p.name for p in tech.patterns[:2])
        if tech.patterns
        else f"W:{tech.trend_weekly} / D:{tech.trend_daily}"
    )
    gate4 = GateResult(
        gate="4. Chart & Patterns",
        status=g4_status,
        score=tech.score,
        summary=f"{pattern_summary} ({tech.score:+.0f}/100)",
        details=tech.notes or ["Neutral price structure."],
    )

    # ── Gate 5: Historical Edge (Walk-Forward) ────────────────
    if bt.edge_verified:
        g5_status = "PASS"
        g5_score = min(80.0, max(15.0, bt.expectancy_pct * 12.0 + (bt.win_rate_pct - 45.0)))
        g5_sum = f"Verified: {bt.win_rate_pct:.0f}% win, {bt.expectancy_pct:+.2f}%/trade"
    elif bt.total_trades < risk.min_backtest_trades:
        g5_status = "WARN"
        g5_score = 0.0
        g5_sum = f"Low sample ({bt.total_trades} trades) — cautious"
    else:
        g5_status = "WARN"
        g5_score = -25.0
        g5_sum = f"Weak edge ({bt.expectancy_pct:+.2f}%/trade, OOS {bt.walk_forward_oos_return_pct}%)"
    gate5 = GateResult(
        gate="5. Historical Edge",
        status=g5_status,
        score=round(max(-100.0, min(100.0, g5_score)), 1),
        summary=g5_sum,
        details=bt.notes,
    )

    # ── Weighted Composite Score (-100..+100) ─────────────────
    composite = round(
        0.10 * gate1.score
        + 0.30 * gate2.score
        + 0.12 * gate3.score
        + 0.30 * gate4.score
        + 0.18 * gate5.score,
        1,
    )

    # ── Deterministic Action Decision ─────────────────────────
    cur_val = (holding.quantity * tech.ltp) if has_holding and holding else 0.0
    cur_alloc_pct = (cur_val / total_capital * 100.0) if total_capital > 0 else 0.0
    overweight = cur_alloc_pct > risk.max_single_stock_pct * 1.05
    overbought = tech.rsi14 is not None and tech.rsi14 >= 74.0

    action = "WAIT"
    timing_window = "Wait for confirmation"

    if has_holding:
        if gate2.status == "FAIL" and gate4.status == "FAIL":
            action = "SELL"
            timing_window = "Exit on bounce or breakdown"
        elif tech.trend_daily == "DOWNTREND" and tech.trend_weekly == "DOWNTREND" and tech.score <= -40:
            action = "SELL"
            timing_window = "Protect capital — trend broken"
        elif overweight or (overbought and gate3.status == "WARN"):
            action = "TRIM"
            timing_window = "Trim into strength near resistance"
        elif (
            gate1.status != "FAIL"
            and gate2.status == "PASS"
            and gate4.status == "PASS"
            and gate3.status != "WARN"
            and composite >= 28.0
            and cur_alloc_pct < risk.max_single_stock_pct * 0.90
        ):
            action = "ADD"
            timing_window = "Scale in on pullback / breakout zone"
        else:
            action = "HOLD"
            timing_window = "Hold with trailing stop"
    else:
        if gate2.status == "FAIL" and fund.red_flags:
            action = "AVOID"
            timing_window = "Avoid — fundamental red flag"
        elif gate1.status == "FAIL":
            action = "WAIT"
            timing_window = f"Wait — {gate1.summary}"
        elif (
            gate2.status == "PASS"
            and gate4.status == "PASS"
            and gate3.status == "PASS"
            and composite >= 28.0
        ):
            action = "BUY"
            timing_window = "Actionable inside entry zone"
        else:
            action = "WAIT"
            timing_window = "Wait for better valuation / chart trigger"

    sizing = build_sizing_plan(
        action=action,
        symbol=item.symbol,
        sector=item.sector,
        tech=tech,
        risk=risk,
        available_cash=available_cash,
        total_capital=total_capital,
        holdings_by_symbol=holdings_by_symbol,
        sector_exposure=sector_exposure,
        vix=macro.india_vix,
    )
    final_action = sizing.action

    # Gate 6: Portfolio & Sizing Fit
    if final_action in ("BUY", "ADD") and sizing.suggested_qty > 0:
        g6_status = "PASS"
        g6_score = 40.0
        g6_sum = f"Size: {sizing.suggested_qty} sh (₹{sizing.order_value:,.0f}, {sizing.allocation_pct_after:.1f}% alloc)"
    elif final_action in ("TRIM", "SELL"):
        g6_status = "WARN"
        g6_score = -25.0
        g6_sum = f"Suggested {final_action}: {sizing.suggested_qty} sh (₹{sizing.order_value:,.0f})"
    elif action in ("BUY", "ADD") and sizing.suggested_qty == 0:
        g6_status = "WARN"
        g6_score = 0.0
        g6_sum = "Blocked by portfolio / cash / sector cap"
    else:
        g6_status = "PASS"
        g6_score = 0.0
        g6_sum = f"Current alloc: {cur_alloc_pct:.1f}% ({sizing.current_qty} sh)"
    gate6 = GateResult(
        gate="6. Portfolio & Sizing",
        status=g6_status,
        score=g6_score,
        summary=g6_sum,
        details=sizing.reasons,
    )

    gates = [gate1, gate2, gate3, gate4, gate5, gate6]
    pass_count = sum(1 for g in gates if g.status == "PASS")
    confidence = int(max(20, min(95, 35 + pass_count * 9 + (composite * 0.25))))

    day_chg_pct = 0.0
    if len(candles) >= 2 and candles[-2].close > 0:
        day_chg_pct = round(((candles[-1].close - candles[-2].close) / candles[-2].close) * 100.0, 2)

    rationale = [
        f"{g.gate}: [{g.status}] {g.summary}" for g in gates
    ]
    headline = {
        "BUY": f"Buy up to {sizing.suggested_qty} shares in ₹{sizing.entry_low:,.0f}–₹{sizing.entry_high:,.0f}",
        "ADD": f"Add up to {sizing.suggested_qty} shares on strength/pullback",
        "TRIM": f"Trim {sizing.suggested_qty} shares to manage risk/extended move",
        "SELL": f"Exit {sizing.suggested_qty} shares — trend/thesis weakened",
        "HOLD": f"Hold {sizing.current_qty} shares with stop near ₹{sizing.stop_loss:,.0f}",
        "AVOID": "Avoid new entry due to fundamental red flag",
        "WAIT": f"Stand aside — {timing_window}",
    }.get(final_action, timing_window)

    return AdviceCard(
        symbol=item.symbol,
        exchange=item.exchange,
        name=item.name,
        sector=item.sector,
        template=item.template,
        as_of=datetime.now(timezone.utc).isoformat(),
        data_source=config.data_mode,
        ltp=tech.ltp,
        day_change_pct=day_chg_pct,
        action=final_action,
        confidence=confidence,
        composite_score=composite,
        timing_window=timing_window,
        headline=headline,
        rationale=rationale,
        gates=gates,
        sizing=sizing,
        technical=tech,
        fundamentals=fund,
        backtest=bt,
        news=news,
        price_series=_build_price_series(candles, limit=120),
    )


def evaluate_watchlist(
    config: AppConfig,
    market: MarketDataService,
    fundamentals: FundamentalsService,
    news_macro: NewsMacroService,
    raw_holdings: List[Holding],
    available_cash: float,
) -> tuple[List[AdviceCard], MacroSnapshot, List[Holding], float]:
    macro = news_macro.get_macro_snapshot()
    all_news = news_macro.get_news(symbol=None, limit=30)

    # Fetch quotes for watchlist + any extra held symbols
    symbols = list({i.symbol for i in config.watchlist} | {h.symbol for h in raw_holdings})
    quotes = market.get_quotes(symbols)
    sector_map = {i.symbol: i.sector for i in config.watchlist}

    holdings: List[Holding] = []
    for h in raw_holdings:
        q = quotes.get(h.symbol.upper())
        holdings.append(
            Holding(
                symbol=h.symbol,
                exchange=h.exchange,
                sector=sector_map.get(h.symbol.upper(), h.sector),
                quantity=h.quantity,
                avg_price=h.avg_price,
                ltp=q.ltp if q and q.ltp > 0 else h.avg_price,
                source=h.source,
            )
        )

    holdings_by_symbol = {h.symbol.upper(): h for h in holdings}
    sector_exposure: Dict[str, float] = {}
    for h in holdings:
        sector_exposure[h.sector] = sector_exposure.get(h.sector, 0.0) + h.market_value

    invested_mkt = sum(h.market_value for h in holdings)
    total_capital = max(config.risk.total_capital, invested_mkt + available_cash)

    cards: List[AdviceCard] = []
    for item in config.watchlist:
        candles = market.get_ohlcv(item.symbol, item.exchange, days=320)
        metrics = fundamentals.get_metrics(item.symbol, item.template)
        sym_news = [n for n in all_news if n.symbol == item.symbol or n.symbol is None][:6]
        card = evaluate_stock(
            item=item,
            candles=candles,
            metrics=metrics,
            macro=macro,
            news=sym_news,
            config=config,
            available_cash=available_cash,
            total_capital=total_capital,
            holdings_by_symbol=holdings_by_symbol,
            sector_exposure=sector_exposure,
        )
        cards.append(card)

    # Sort actionable decisions first
    priority = {"SELL": 0, "TRIM": 1, "BUY": 2, "ADD": 3, "HOLD": 4, "WAIT": 5, "AVOID": 6}
    cards.sort(key=lambda c: (priority.get(c.action, 9), -c.composite_score))
    return cards, macro, holdings, total_capital
