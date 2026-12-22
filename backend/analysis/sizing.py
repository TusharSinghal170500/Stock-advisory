"""Portfolio-aware quantity sizing, stop-loss, targets, and trim/sell guidance."""

from __future__ import annotations

from typing import Dict, List, Optional

from backend.config import RiskConfig
from backend.models import Holding, SizingPlan, TechnicalSummary


def build_sizing_plan(
    action: str,
    symbol: str,
    sector: str,
    tech: TechnicalSummary,
    risk: RiskConfig,
    available_cash: float,
    total_capital: float,
    holdings_by_symbol: Dict[str, Holding],
    sector_exposure: Dict[str, float],
    vix: Optional[float],
) -> SizingPlan:
    ltp = tech.ltp
    atr = tech.atr14 if (tech.atr14 and tech.atr14 > 0) else (ltp * 0.025 if ltp > 0 else 1.0)
    current = holdings_by_symbol.get(symbol.upper())
    cur_qty = current.quantity if current else 0
    cur_avg = current.avg_price if current else 0.0
    cur_val = cur_qty * ltp
    cur_pnl_pct = ((ltp - cur_avg) / cur_avg * 100.0) if (current and cur_avg > 0) else 0.0
    cur_alloc_pct = (cur_val / total_capital * 100.0) if total_capital > 0 else 0.0
    cur_sector_val = sector_exposure.get(sector, 0.0)
    cur_sector_pct = (cur_sector_val / total_capital * 100.0) if total_capital > 0 else 0.0

    # Derive entry zone, stop-loss, and targets from S/R + ATR
    sup_zones = [z for z in tech.zones if z.kind == "SUPPORT" and z.price < ltp]
    nearest_sup = max(sup_zones, key=lambda z: z.price).price if sup_zones else None
    entry_low = round(max(ltp - 0.55 * atr, (nearest_sup * 0.995) if nearest_sup else ltp * 0.985), 2)
    entry_high = round(ltp + 0.15 * atr, 2)
    entry_mid = round((entry_low + entry_high) / 2.0, 2) if ltp > 0 else 0.0

    atr_stop = ltp - risk.atr_stop_multiplier * atr
    if nearest_sup and nearest_sup < ltp and (ltp - nearest_sup) <= 3.0 * atr:
        stop_loss = round(min(atr_stop, nearest_sup * 0.98), 2)
    else:
        stop_loss = round(max(0.01, atr_stop), 2)

    risk_per_share = max(0.01, entry_mid - stop_loss) if ltp > 0 else 1.0
    t1 = round(entry_mid + risk.target1_r_multiple * risk_per_share, 2)
    t2 = round(entry_mid + risk.target2_r_multiple * risk_per_share, 2)
    rr = round((t1 - entry_mid) / risk_per_share, 2) if risk_per_share > 0 else 0.0

    vix_mult = risk.vix_scale(vix)
    reasons: List[str] = []
    suggested_qty = 0

    if action in ("BUY", "ADD") and ltp > 0 and total_capital > 0:
        max_rupee_risk = total_capital * (risk.max_risk_per_trade_pct / 100.0) * vix_mult
        qty_by_risk = int(max_rupee_risk // risk_per_share)

        stock_room_val = max(0.0, total_capital * (risk.max_single_stock_pct / 100.0) - cur_val)
        sector_room_val = max(0.0, total_capital * (risk.max_sector_pct / 100.0) - cur_sector_val)
        qty_by_stock_cap = int(stock_room_val // ltp)
        qty_by_sector_cap = int(sector_room_val // ltp)
        qty_by_cash = int(max(0.0, available_cash) // (ltp * 1.003))

        suggested_qty = max(0, min(qty_by_risk, qty_by_stock_cap, qty_by_sector_cap, qty_by_cash))

        reasons.append(f"Risk cap ({risk.max_risk_per_trade_pct:.1f}% × VIX {vix_mult:.2f}): max {qty_by_risk} shares.")
        if qty_by_stock_cap < qty_by_risk:
            reasons.append(f"Single-stock {risk.max_single_stock_pct:.0f}% cap limits addition to {qty_by_stock_cap} shares.")
        if qty_by_sector_cap < min(qty_by_risk, qty_by_stock_cap):
            reasons.append(f"Sector ({sector}) {risk.max_sector_pct:.0f}% cap limits addition to {qty_by_sector_cap} shares.")
        if qty_by_cash < min(qty_by_risk, qty_by_stock_cap, qty_by_sector_cap):
            reasons.append(f"Available cash (₹{available_cash:,.0f}) limits buy to {qty_by_cash} shares.")

        if suggested_qty == 0:
            action = "HOLD" if cur_qty > 0 else "WAIT"
            reasons.append("No headroom left under risk, concentration, or cash limits.")

    elif action == "TRIM" and cur_qty > 0:
        # Trim back overweight position to target max_single_stock_pct, or 25% of holding
        excess_val = cur_val - total_capital * (risk.max_single_stock_pct / 100.0)
        if excess_val > ltp:
            suggested_qty = min(cur_qty, max(1, int(excess_val // ltp)))
            reasons.append(f"Position ({cur_alloc_pct:.1f}%) exceeds {risk.max_single_stock_pct:.0f}% single-stock limit.")
        else:
            suggested_qty = max(1, int(round(cur_qty * 0.25)))
            reasons.append("Lock partial gains (~25% trim) into strength / extended zone.")

    elif action == "SELL" and cur_qty > 0:
        suggested_qty = cur_qty
        reasons.append("Full exit suggested based on thesis/trend/risk break.")
    else:
        if cur_qty > 0:
            reasons.append(f"Holding {cur_qty} shares ({cur_alloc_pct:.1f}% of capital, {cur_pnl_pct:+.1f}% P&L).")
        else:
            reasons.append("No position currently held; wait for a cleaner setup.")

    order_value = round(suggested_qty * ltp, 2)
    if action in ("BUY", "ADD"):
        alloc_after = ((cur_val + order_value) / total_capital * 100.0) if total_capital > 0 else 0.0
        sector_after = ((cur_sector_val + order_value) / total_capital * 100.0) if total_capital > 0 else 0.0
        max_risk_amt = round(suggested_qty * risk_per_share, 2)
    elif action in ("TRIM", "SELL"):
        alloc_after = (max(0.0, cur_val - order_value) / total_capital * 100.0) if total_capital > 0 else 0.0
        sector_after = (max(0.0, cur_sector_val - order_value) / total_capital * 100.0) if total_capital > 0 else 0.0
        max_risk_amt = 0.0
    else:
        alloc_after = cur_alloc_pct
        sector_after = cur_sector_pct
        max_risk_amt = round(cur_qty * max(0.0, ltp - stop_loss), 2)

    risk_pct_cap = (max_risk_amt / total_capital * 100.0) if total_capital > 0 else 0.0

    return SizingPlan(
        action=action,
        suggested_qty=suggested_qty,
        order_value=order_value,
        allocation_pct_after=round(alloc_after, 1),
        sector_pct_after=round(sector_after, 1),
        max_rupee_risk=max_risk_amt,
        risk_pct_of_capital=round(risk_pct_cap, 2),
        vix_multiplier=vix_mult,
        entry_low=entry_low,
        entry_high=entry_high,
        stop_loss=stop_loss,
        target_1=t1,
        target_2=t2,
        reward_risk_ratio=rr,
        current_qty=cur_qty,
        current_avg_price=round(cur_avg, 2),
        current_pnl_pct=round(cur_pnl_pct, 2),
        reasons=reasons,
    )
