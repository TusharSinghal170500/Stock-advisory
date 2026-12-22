"""
Honest, zero-look-ahead next-bar-open backtester with real Indian delivery costs.

Fixes over india-trade-cli:
  - Evaluates signal at bar `i` close, fills at bar `i+1` OPEN (zero same-bar close bias)
  - Charges real STT, exchange txn, SEBI fee, GST, stamp duty, brokerage & slippage
  - Annualized Sharpe computed from daily equity returns (never per-trade sqrt(252)!)
  - Closes any open position on the final bar with accurate qty & hold days
  - Reports walk-forward out-of-sample (last 30%) return & win rate separately
  - Guarded CAGR when final equity <= 0; JSON-safe finite profit_factor
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from backend.analysis.indicators import atr_series, ema_series, rsi_series
from backend.config import IndianCostSchedule
from backend.models import BacktestStats, BacktestTrade, Candle


def _daily_sharpe(equities: List[float]) -> float:
    if len(equities) < 10:
        return 0.0
    rets: List[float] = []
    for i in range(1, len(equities)):
        if equities[i - 1] > 0:
            rets.append((equities[i] - equities[i - 1]) / equities[i - 1])
    if len(rets) < 5:
        return 0.0
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / max(len(rets) - 1, 1)
    sd = math.sqrt(var)
    if sd <= 1e-12:
        return 0.0
    return round((mean / sd) * math.sqrt(252.0), 2)


def _max_drawdown(equities: List[float]) -> float:
    peak = 0.0
    max_dd = 0.0
    for eq in equities:
        if eq > peak:
            peak = eq
        if peak > 0:
            dd = ((peak - eq) / peak) * 100.0
            if dd > max_dd:
                max_dd = dd
    return round(max_dd, 2)


def _simulate_slice(
    candles: List[Candle],
    initial_capital: float,
    costs: IndianCostSchedule,
    atr_stop_mult: float = 2.0,
) -> tuple[List[BacktestTrade], List[Dict[str, Any]], float, float]:
    closes = [c.close for c in candles]
    e20 = ema_series(closes, 20)
    e50 = ema_series(closes, 50)
    rsi = rsi_series(closes, 14)
    atr = atr_series(candles, 14)

    buy_cost_rate = costs.side_cost_pct(is_buy=True) / 100.0
    sell_cost_rate = costs.side_cost_pct(is_buy=False) / 100.0

    cash = initial_capital
    qty = 0
    entry_idx = -1
    entry_price = 0.0
    entry_cost = 0.0
    stop_price = 0.0
    pending_entry = False
    pending_exit_reason: Optional[str] = None

    trades: List[BacktestTrade] = []
    curve: List[Dict[str, Any]] = []
    total_costs_paid = 0.0

    for i, bar in enumerate(candles):
        # 1. Execute pending next-bar-open order
        if pending_entry and qty == 0:
            fill = bar.open
            if fill > 0:
                unit_cost = fill * (1.0 + buy_cost_rate)
                max_qty = int(cash // unit_cost)
                if max_qty > 0:
                    qty = max_qty
                    entry_price = fill
                    entry_cost = fill * qty * buy_cost_rate
                    cash -= fill * qty + entry_cost
                    total_costs_paid += entry_cost
                    entry_idx = i
                    bar_atr = atr[i - 1] if (i > 0 and atr[i - 1] is not None) else fill * 0.025
                    stop_price = fill - atr_stop_mult * float(bar_atr)
            pending_entry = False

        if pending_exit_reason and qty > 0:
            fill = bar.open
            gross = (fill - entry_price) * qty
            exit_cost = fill * qty * sell_cost_rate
            net = gross - entry_cost - exit_cost
            cash += fill * qty - exit_cost
            total_costs_paid += exit_cost
            ret_pct = (net / (entry_price * qty + entry_cost)) * 100.0 if entry_price > 0 else 0.0
            trades.append(
                BacktestTrade(
                    entry_date=candles[entry_idx].date,
                    exit_date=bar.date,
                    entry_price=round(entry_price, 2),
                    exit_price=round(fill, 2),
                    quantity=qty,
                    gross_pnl=round(gross, 2),
                    total_costs=round(entry_cost + exit_cost, 2),
                    net_pnl=round(net, 2),
                    return_pct=round(ret_pct, 2),
                    exit_reason=pending_exit_reason,
                    hold_days=max(1, i - entry_idx),
                )
            )
            qty = 0
            entry_price = 0.0
            entry_cost = 0.0
            stop_price = 0.0
            pending_exit_reason = None

        # 2. Mark-to-market equity at close
        equity = cash + qty * bar.close
        curve.append({"date": bar.date, "equity": round(equity, 2), "close": round(bar.close, 2)})

        # 3. Signal evaluation strictly on closed bar i (executes at bar i+1 open)
        if i >= len(candles) - 1:
            continue
        if e20[i] is None or e50[i] is None or rsi[i] is None:
            continue

        if qty == 0:
            trend_ok = bar.close > float(e50[i]) and float(e20[i]) >= float(e50[i]) * 0.99
            rsi_ok = 42.0 <= float(rsi[i]) <= 68.0
            prev_close = candles[i - 1].close if i > 0 else bar.close
            momentum_ok = bar.close > prev_close and bar.close >= float(e20[i]) * 0.985
            if trend_ok and rsi_ok and momentum_ok:
                pending_entry = True
        else:
            # Trail stop upward with EMA50 / ATR
            bar_atr = float(atr[i]) if atr[i] is not None else bar.close * 0.025
            trail_candidate = max(float(e50[i]) * 0.985, bar.close - atr_stop_mult * bar_atr * 1.15)
            if trail_candidate > stop_price:
                stop_price = trail_candidate
            if bar.close < stop_price:
                pending_exit_reason = "TRAILING_STOP"
            elif float(rsi[i]) > 78.0:
                pending_exit_reason = "OVERBOUGHT_EXIT"
            elif float(e20[i]) < float(e50[i]) and bar.close < float(e50[i]):
                pending_exit_reason = "TREND_BREAK"

    # 4. Close any open trade cleanly at final bar close
    if qty > 0:
        last = candles[-1]
        gross = (last.close - entry_price) * qty
        exit_cost = last.close * qty * sell_cost_rate
        net = gross - entry_cost - exit_cost
        cash += last.close * qty - exit_cost
        total_costs_paid += exit_cost
        ret_pct = (net / (entry_price * qty + entry_cost)) * 100.0 if entry_price > 0 else 0.0
        trades.append(
            BacktestTrade(
                entry_date=candles[entry_idx].date,
                exit_date=last.date,
                entry_price=round(entry_price, 2),
                exit_price=round(last.close, 2),
                quantity=qty,
                gross_pnl=round(gross, 2),
                total_costs=round(entry_cost + exit_cost, 2),
                net_pnl=round(net, 2),
                return_pct=round(ret_pct, 2),
                exit_reason="END_OF_DATA",
                hold_days=max(1, len(candles) - 1 - entry_idx),
            )
        )
        curve[-1]["equity"] = round(cash, 2)

    final_eq = cash
    return trades, curve, final_eq, round(total_costs_paid, 2)


def run_confluence_backtest(
    symbol: str,
    candles: List[Candle],
    costs: IndianCostSchedule | None = None,
    initial_capital: float = 100_000.0,
    min_trades: int = 5,
    atr_stop_mult: float = 2.0,
) -> BacktestStats:
    cost_sched = costs or IndianCostSchedule()
    if len(candles) < 80:
        return BacktestStats(
            symbol=symbol,
            strategy_name="Trend + Pullback (Next-Bar Open)",
            total_trades=0,
            win_rate_pct=0.0,
            net_return_pct=0.0,
            buy_hold_return_pct=0.0,
            cagr_pct=0.0,
            max_drawdown_pct=0.0,
            sharpe_ratio=0.0,
            profit_factor=0.0,
            expectancy_pct=0.0,
            avg_hold_days=0.0,
            total_costs_paid=0.0,
            walk_forward_oos_return_pct=None,
            walk_forward_oos_win_rate_pct=None,
            edge_verified=False,
            notes=["Insufficient history (< 80 bars) for honest backtest."],
        )

    trades, curve, final_eq, costs_paid = _simulate_slice(candles, initial_capital, cost_sched, atr_stop_mult)
    equities = [p["equity"] for p in curve]
    net_ret = ((final_eq - initial_capital) / initial_capital) * 100.0
    bh_ret = ((candles[-1].close - candles[0].close) / max(candles[0].close, 1e-6)) * 100.0
    years = max(len(candles) / 252.0, 0.25)
    cagr = ((final_eq / initial_capital) ** (1.0 / years) - 1.0) * 100.0 if final_eq > 0 else -100.0

    wins = [t for t in trades if t.net_pnl > 0]
    losses = [t for t in trades if t.net_pnl <= 0]
    win_rate = (len(wins) / len(trades) * 100.0) if trades else 0.0
    gross_win = sum(t.net_pnl for t in wins)
    gross_loss = abs(sum(t.net_pnl for t in losses))
    if gross_loss > 0:
        pf = round(gross_win / gross_loss, 2)
    elif gross_win > 0:
        pf = 99.0  # JSON-safe cap instead of Infinity
    else:
        pf = 0.0
    expectancy = (sum(t.return_pct for t in trades) / len(trades)) if trades else 0.0
    avg_hold = (sum(t.hold_days for t in trades) / len(trades)) if trades else 0.0

    # Walk-forward out-of-sample check: strictly evaluate last 30% slice independently
    oos_ret: Optional[float] = None
    oos_wr: Optional[float] = None
    split_idx = int(len(candles) * 0.70)
    if len(candles) - split_idx >= 65:
        oos_trades, _, oos_final, _ = _simulate_slice(candles[split_idx:], initial_capital, cost_sched, atr_stop_mult)
        oos_ret = round(((oos_final - initial_capital) / initial_capital) * 100.0, 2)
        oos_wr = round((sum(1 for t in oos_trades if t.net_pnl > 0) / len(oos_trades) * 100.0), 1) if oos_trades else 0.0

    edge_verified = (
        len(trades) >= min_trades
        and expectancy > 0.0
        and (oos_ret is None or oos_ret >= -2.0)
    )
    notes = [
        f"Next-bar-open fills with ~{cost_sched.side_cost_pct(True):.3f}% buy / {cost_sched.side_cost_pct(False):.3f}% sell friction.",
        "Annualized Sharpe uses daily mark-to-market equity returns.",
    ]
    if len(trades) < min_trades:
        notes.append(f"Low sample size ({len(trades)} trades < min {min_trades}) — treat as inconclusive.")
    if oos_ret is not None:
        notes.append(f"Out-of-sample (last 30%): {oos_ret:+.2f}% return, {oos_wr:.0f}% win rate.")

    return BacktestStats(
        symbol=symbol,
        strategy_name="Trend + Pullback (Next-Bar Open)",
        total_trades=len(trades),
        win_rate_pct=round(win_rate, 1),
        net_return_pct=round(net_ret, 2),
        buy_hold_return_pct=round(bh_ret, 2),
        cagr_pct=round(cagr, 2),
        max_drawdown_pct=_max_drawdown(equities),
        sharpe_ratio=_daily_sharpe(equities),
        profit_factor=pf,
        expectancy_pct=round(expectancy, 2),
        avg_hold_days=round(avg_hold, 1),
        total_costs_paid=costs_paid,
        walk_forward_oos_return_pct=oos_ret,
        walk_forward_oos_win_rate_pct=oos_wr,
        edge_verified=edge_verified,
        equity_curve=curve,
        trades=trades,
        notes=notes,
    )
