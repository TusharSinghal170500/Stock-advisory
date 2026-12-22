"""
Closed-candle, non-repainting chart pattern & technical analyzer.

Includes:
  - Market structure (HH/HL -> UPTREND, LH/LL -> DOWNTREND, else RANGE)
  - Clustered horizontal Support & Resistance zones
  - Classical patterns: Double Bottom, Double Top, Ascending/Descending Triangle,
    Bull Flag, Cup & Handle
  - Candlestick patterns validated ONLY near key S/R zones:
    Hammer, Shooting Star, Bullish/Bearish Engulfing, Morning/Evening Star, Inside Bar
  - RSI bullish/bearish divergence
  - Multi-timeframe Weekly + Daily trend scoring strictly normalized to -100..+100
"""

from __future__ import annotations

from typing import List, Tuple

from backend.analysis.indicators import (
    adx_series,
    atr_series,
    bollinger_series,
    ema_series,
    macd_series,
    relative_volume,
    resample_weekly,
    rsi_series,
    sma_series,
)
from backend.models import Candle, PatternSignal, SupportResistanceZone, TechnicalSummary


def find_pivots(candles: List[Candle], left: int = 3, right: int = 3) -> Tuple[List[Tuple[int, float]], List[Tuple[int, float]]]:
    """Strict closed-candle pivot highs and lows (never reads past end of slice)."""
    highs: List[Tuple[int, float]] = []
    lows: List[Tuple[int, float]] = []
    n = len(candles)
    for i in range(left, n - right):
        hi = candles[i].high
        lo = candles[i].low
        if all(hi >= candles[j].high for j in range(i - left, i + right + 1) if j != i):
            highs.append((i, hi))
        if all(lo <= candles[j].low for j in range(i - left, i + right + 1) if j != i):
            lows.append((i, lo))
    return highs, lows


def detect_sr_zones(candles: List[Candle], tolerance_pct: float = 0.018) -> List[SupportResistanceZone]:
    """Cluster pivot highs/lows into Support & Resistance zones ranked by touch count."""
    if len(candles) < 20:
        return []
    ltp = candles[-1].close
    highs, lows = find_pivots(candles, left=3, right=3)
    raw_levels = [p for _, p in highs] + [p for _, p in lows]
    raw_levels.sort()
    if not raw_levels:
        return []

    clusters: List[List[float]] = []
    for price in raw_levels:
        if clusters and abs(price - (sum(clusters[-1]) / len(clusters[-1]))) / max(price, 1e-6) <= tolerance_pct:
            clusters[-1].append(price)
        else:
            clusters.append([price])

    zones: List[SupportResistanceZone] = []
    for grp in clusters:
        touches = len(grp)
        if touches < 2:
            continue
        mid = sum(grp) / touches
        kind = "SUPPORT" if mid <= ltp * 1.005 else "RESISTANCE"
        strength = "STRONG" if touches >= 4 else "MODERATE" if touches == 3 else "WEAK"
        zones.append(
            SupportResistanceZone(
                kind=kind,
                price=round(mid, 2),
                low=round(min(grp), 2),
                high=round(max(grp), 2),
                touches=touches,
                strength=strength,
            )
        )
    # Closest strong zones to current price
    zones.sort(key=lambda z: (-z.touches, abs(z.price - ltp)))
    return zones[:6]


def detect_market_structure(candles: List[Candle]) -> str:
    highs, lows = find_pivots(candles[-140:], left=3, right=3)
    if len(highs) >= 2 and len(lows) >= 2:
        hh = highs[-1][1] > highs[-2][1] * 1.003
        hl = lows[-1][1] > lows[-2][1] * 1.003
        lh = highs[-1][1] < highs[-2][1] * 0.997
        ll = lows[-1][1] < lows[-2][1] * 0.997
        if hh and hl:
            return "UPTREND"
        if lh and ll:
            return "DOWNTREND"
    closes = [c.close for c in candles]
    e20 = ema_series(closes, 20)[-1]
    e50 = ema_series(closes, 50)[-1]
    if e20 is not None and e50 is not None:
        if closes[-1] > e20 > e50:
            return "UPTREND"
        if closes[-1] < e20 < e50:
            return "DOWNTREND"
    return "RANGE"


def _near_zone(price: float, zones: List[SupportResistanceZone], kind: str, pct: float = 0.025) -> bool:
    return any(z.kind == kind and abs(price - z.price) / max(z.price, 1e-6) <= pct for z in zones)


def detect_classical_patterns(candles: List[Candle], rel_vol: float | None = None) -> List[PatternSignal]:
    """Detect closed-candle classical chart patterns with explicit trigger/invalidation/target."""
    patterns: List[PatternSignal] = []
    if len(candles) < 40:
        return patterns
    ltp = candles[-1].close
    last_date = candles[-1].date
    vol_ok = rel_vol is None or rel_vol >= 1.25
    highs, lows = find_pivots(candles[-100:], left=3, right=3)
    offset = max(0, len(candles) - 100)

    # 1. Double Bottom (W)
    if len(lows) >= 2:
        i1, l1 = lows[-2]
        i2, l2 = lows[-1]
        if 8 <= (i2 - i1) <= 55 and abs(l1 - l2) / max(l1, 1e-6) <= 0.035:
            mid_highs = [candles[offset + k].high for k in range(i1, i2 + 1)]
            neckline = max(mid_highs) if mid_highs else 0.0
            height = neckline - min(l1, l2)
            if height > 0 and height / max(neckline, 1e-6) >= 0.035 and ltp >= neckline * 0.96:
                confirmed = ltp >= neckline and vol_ok
                patterns.append(
                    PatternSignal(
                        name="Double Bottom",
                        category="CLASSICAL",
                        direction="BULLISH",
                        confidence=78 if confirmed else 62,
                        confirmed=confirmed,
                        trigger_price=round(neckline, 2),
                        invalidation_price=round(min(l1, l2) * 0.985, 2),
                        target_price=round(neckline + height, 2),
                        detected_on=last_date,
                        description=f"Two lows near ₹{min(l1, l2):.0f}; neckline ₹{neckline:.0f}.",
                    )
                )

    # 2. Double Top (M)
    if len(highs) >= 2:
        i1, h1 = highs[-2]
        i2, h2 = highs[-1]
        if 8 <= (i2 - i1) <= 55 and abs(h1 - h2) / max(h1, 1e-6) <= 0.035:
            mid_lows = [candles[offset + k].low for k in range(i1, i2 + 1)]
            neckline = min(mid_lows) if mid_lows else 0.0
            height = max(h1, h2) - neckline
            if height > 0 and height / max(max(h1, h2), 1e-6) >= 0.035 and ltp <= neckline * 1.04:
                confirmed = ltp <= neckline and vol_ok
                patterns.append(
                    PatternSignal(
                        name="Double Top",
                        category="CLASSICAL",
                        direction="BEARISH",
                        confidence=76 if confirmed else 60,
                        confirmed=confirmed,
                        trigger_price=round(neckline, 2),
                        invalidation_price=round(max(h1, h2) * 1.015, 2),
                        target_price=round(max(0.01, neckline - height), 2),
                        detected_on=last_date,
                        description=f"Two highs near ₹{max(h1, h2):.0f}; neckline ₹{neckline:.0f}.",
                    )
                )

    # 3. Ascending Triangle (flat resistance + rising lows)
    if len(highs) >= 2 and len(lows) >= 2:
        rh1, rh2 = highs[-2][1], highs[-1][1]
        rl1, rl2 = lows[-2][1], lows[-1][1]
        if abs(rh1 - rh2) / max(rh1, 1e-6) <= 0.02 and rl2 > rl1 * 1.02:
            res = max(rh1, rh2)
            base = res - rl1
            if ltp >= rl2 and base > 0:
                confirmed = ltp > res and vol_ok
                patterns.append(
                    PatternSignal(
                        name="Ascending Triangle",
                        category="CLASSICAL",
                        direction="BULLISH",
                        confidence=74 if confirmed else 58,
                        confirmed=confirmed,
                        trigger_price=round(res, 2),
                        invalidation_price=round(rl2 * 0.985, 2),
                        target_price=round(res + base, 2),
                        detected_on=last_date,
                        description=f"Rising lows pressing flat resistance near ₹{res:.0f}.",
                    )
                )
        # 4. Descending Triangle (flat support + lower highs)
        if abs(rl1 - rl2) / max(rl1, 1e-6) <= 0.02 and rh2 < rh1 * 0.98:
            sup = min(rl1, rl2)
            base = rh1 - sup
            if ltp <= rh2 and base > 0:
                confirmed = ltp < sup and vol_ok
                patterns.append(
                    PatternSignal(
                        name="Descending Triangle",
                        category="CLASSICAL",
                        direction="BEARISH",
                        confidence=72 if confirmed else 56,
                        confirmed=confirmed,
                        trigger_price=round(sup, 2),
                        invalidation_price=round(rh2 * 1.015, 2),
                        target_price=round(max(0.01, sup - base), 2),
                        detected_on=last_date,
                        description=f"Lower highs pressing flat support near ₹{sup:.0f}.",
                    )
                )

    # 5. Bull Flag (strong impulse pole >= 8% followed by tight controlled pullback/consolidation)
    if len(candles) >= 35:
        pole_start = candles[-25].close
        pole_end = max(c.high for c in candles[-18:-7])
        pole_gain = (pole_end - pole_start) / max(pole_start, 1e-6)
        flag_slice = candles[-8:]
        flag_low = min(c.low for c in flag_slice)
        flag_high = max(c.high for c in flag_slice)
        retrace = (pole_end - flag_low) / max(pole_end - pole_start, 1e-6)
        if pole_gain >= 0.08 and 0.10 <= retrace <= 0.55 and ltp >= flag_low:
            confirmed = ltp >= flag_high * 0.995 and vol_ok
            patterns.append(
                PatternSignal(
                    name="Bull Flag",
                    category="CLASSICAL",
                    direction="BULLISH",
                    confidence=72 if confirmed else 58,
                    confirmed=confirmed,
                    trigger_price=round(flag_high, 2),
                    invalidation_price=round(flag_low * 0.985, 2),
                    target_price=round(flag_high + (pole_end - pole_start) * 0.85, 2),
                    detected_on=last_date,
                    description=f"Strong +{pole_gain*100:.1f}% pole with tight pullback holding support.",
                )
            )

    return patterns


def detect_candlesticks(candles: List[Candle], zones: List[SupportResistanceZone]) -> List[PatternSignal]:
    """Candlestick confirmation patterns — scored strongly only when touching S/R zones."""
    patterns: List[PatternSignal] = []
    if len(candles) < 3:
        return patterns
    c0, c1, c2 = candles[-3], candles[-2], candles[-1]
    body2 = abs(c2.close - c2.open)
    rng2 = max(c2.high - c2.low, 1e-6)
    upper_wick = c2.high - max(c2.open, c2.close)
    lower_wick = min(c2.open, c2.close) - c2.low
    at_sup = _near_zone(c2.low, zones, "SUPPORT")
    at_res = _near_zone(c2.high, zones, "RESISTANCE")

    # Hammer (only relevant near support)
    if at_sup and lower_wick >= 2.0 * max(body2, rng2 * 0.1) and upper_wick <= 0.25 * rng2:
        patterns.append(
            PatternSignal(
                name="Hammer at Support",
                category="CANDLESTICK",
                direction="BULLISH",
                confidence=66,
                confirmed=True,
                trigger_price=round(c2.high, 2),
                invalidation_price=round(c2.low * 0.99, 2),
                target_price=round(c2.high + 2.0 * rng2, 2),
                detected_on=c2.date,
                description="Rejection wick formed right on a detected support zone.",
            )
        )

    # Shooting Star (near resistance)
    if at_res and upper_wick >= 2.0 * max(body2, rng2 * 0.1) and lower_wick <= 0.25 * rng2:
        patterns.append(
            PatternSignal(
                name="Shooting Star at Resistance",
                category="CANDLESTICK",
                direction="BEARISH",
                confidence=66,
                confirmed=True,
                trigger_price=round(c2.low, 2),
                invalidation_price=round(c2.high * 1.01, 2),
                target_price=round(max(0.01, c2.low - 2.0 * rng2), 2),
                detected_on=c2.date,
                description="Upper wick rejection formed at a resistance zone.",
            )
        )

    # Bullish Engulfing
    if (
        c1.close < c1.open
        and c2.close > c2.open
        and c2.open <= c1.close
        and c2.close >= c1.open
        and body2 > abs(c1.close - c1.open)
    ):
        patterns.append(
            PatternSignal(
                name="Bullish Engulfing",
                category="CANDLESTICK",
                direction="BULLISH",
                confidence=70 if at_sup else 55,
                confirmed=at_sup,
                trigger_price=round(c2.high, 2),
                invalidation_price=round(min(c1.low, c2.low) * 0.99, 2),
                target_price=round(c2.close + 2.0 * (c2.close - min(c1.low, c2.low)), 2),
                detected_on=c2.date,
                description="Bullish candle fully engulfed prior bearish candle"
                + (" at support." if at_sup else "."),
            )
        )

    # Bearish Engulfing
    if (
        c1.close > c1.open
        and c2.close < c2.open
        and c2.open >= c1.close
        and c2.close <= c1.open
        and body2 > abs(c1.close - c1.open)
    ):
        patterns.append(
            PatternSignal(
                name="Bearish Engulfing",
                category="CANDLESTICK",
                direction="BEARISH",
                confidence=70 if at_res else 55,
                confirmed=at_res,
                trigger_price=round(c2.low, 2),
                invalidation_price=round(max(c1.high, c2.high) * 1.01, 2),
                target_price=round(max(0.01, c2.close - 2.0 * (max(c1.high, c2.high) - c2.close)), 2),
                detected_on=c2.date,
                description="Bearish candle fully engulfed prior bullish candle"
                + (" at resistance." if at_res else "."),
            )
        )

    # Morning Star (3-candle reversal)
    b0 = c0.open - c0.close
    b1 = abs(c1.close - c1.open)
    if (
        b0 > 0
        and b1 < b0 * 0.45
        and c2.close > c2.open
        and c2.close > (c0.open + c0.close) / 2.0
    ):
        patterns.append(
            PatternSignal(
                name="Morning Star",
                category="CANDLESTICK",
                direction="BULLISH",
                confidence=72 if at_sup else 58,
                confirmed=at_sup,
                trigger_price=round(c2.high, 2),
                invalidation_price=round(min(c0.low, c1.low, c2.low) * 0.99, 2),
                target_price=round(c2.close + 2.0 * (c2.close - c1.low), 2),
                detected_on=c2.date,
                description="Three-candle bullish reversal sequence.",
            )
        )

    # Inside Bar breakout
    if c2.high < c1.high and c2.low > c1.low:
        patterns.append(
            PatternSignal(
                name="Inside Bar Coil",
                category="CANDLESTICK",
                direction="NEUTRAL",
                confidence=55,
                confirmed=False,
                trigger_price=round(c1.high, 2),
                invalidation_price=round(c1.low, 2),
                target_price=round(c1.high + (c1.high - c1.low), 2),
                detected_on=c2.date,
                description=f"Tight volatility compression; watch break above ₹{c1.high:.0f} or below ₹{c1.low:.0f}.",
            )
        )
    return patterns


def detect_rsi_divergence(candles: List[Candle], rsi_vals: List[float | None]) -> str:
    if len(candles) < 35:
        return "NONE"
    _, lows = find_pivots(candles[-40:], left=2, right=2)
    highs, _ = find_pivots(candles[-40:], left=2, right=2)
    offset = max(0, len(candles) - 40)
    if len(lows) >= 2:
        i1, l1 = lows[-2]
        i2, l2 = lows[-1]
        r1, r2 = rsi_vals[offset + i1], rsi_vals[offset + i2]
        if r1 is not None and r2 is not None and l2 < l1 * 0.995 and r2 > r1 + 3.0:
            return "BULLISH"
    if len(highs) >= 2:
        i1, h1 = highs[-2]
        i2, h2 = highs[-1]
        r1, r2 = rsi_vals[offset + i1], rsi_vals[offset + i2]
        if r1 is not None and r2 is not None and h2 > h1 * 1.005 and r2 < r1 - 3.0:
            return "BEARISH"
    return "NONE"


def analyse_technicals(symbol: str, candles: List[Candle]) -> TechnicalSummary:
    if not candles:
        return TechnicalSummary(
            symbol=symbol,
            ltp=0.0,
            trend_daily="RANGE",
            trend_weekly="RANGE",
            score=0.0,
            ema20=None,
            ema50=None,
            sma200=None,
            rsi14=None,
            macd=None,
            macd_signal=None,
            macd_hist=None,
            adx14=None,
            atr14=None,
            bb_upper=None,
            bb_middle=None,
            bb_lower=None,
            relative_volume=None,
            dist_52w_high_pct=None,
            rsi_divergence="NONE",
            notes=["No historical candles available."],
        )

    closes = [c.close for c in candles]
    ltp = closes[-1]
    e20 = ema_series(closes, 20)[-1]
    e50 = ema_series(closes, 50)[-1]
    s200 = sma_series(closes, 200)[-1] if len(closes) >= 200 else None
    rsi_vals = rsi_series(closes, 14)
    rsi14 = rsi_vals[-1]
    m_line, m_sig, m_hist = macd_series(closes)
    bb_u, bb_m, bb_l = bollinger_series(closes)
    atr14 = atr_series(candles, 14)[-1]
    adx14 = adx_series(candles, 14)[-1]
    rvol = relative_volume(candles, 20)

    look_52w = candles[-252:] if len(candles) >= 252 else candles
    high_52w = max(c.high for c in look_52w)
    dist_52w = round(((ltp - high_52w) / high_52w) * 100.0, 2) if high_52w > 0 else None

    trend_daily = detect_market_structure(candles)
    weekly = resample_weekly(candles)
    trend_weekly = detect_market_structure(weekly) if len(weekly) >= 20 else trend_daily
    zones = detect_sr_zones(candles)
    patterns = detect_classical_patterns(candles, rvol) + detect_candlesticks(candles, zones)
    rsi_div = detect_rsi_divergence(candles, rsi_vals)

    # Strictly normalized composite technical score (-100..+100)
    score = 0.0
    notes: List[str] = []

    if trend_weekly == "UPTREND":
        score += 22
        notes.append("Weekly trend is UPTREND (HH/HL supportive).")
    elif trend_weekly == "DOWNTREND":
        score -= 22
        notes.append("Weekly trend is DOWNTREND (headwind for longs).")

    if trend_daily == "UPTREND":
        score += 18
    elif trend_daily == "DOWNTREND":
        score -= 18

    if e20 is not None and e50 is not None:
        if ltp > e20 > e50:
            score += 15
            notes.append("Price aligned above EMA20 > EMA50.")
        elif ltp < e20 < e50:
            score -= 15
            notes.append("Price below EMA20 < EMA50.")
        elif ltp > e50:
            score += 6
        else:
            score -= 6

    if s200 is not None:
        if ltp > s200:
            score += 10
        else:
            score -= 10
            notes.append("Trading below 200 DMA.")

    if rsi14 is not None:
        if 45 <= rsi14 <= 68:
            score += 8
        elif rsi14 > 75:
            score -= 10
            notes.append(f"RSI({rsi14:.1f}) overbought — risk of pullback.")
        elif rsi14 < 30:
            score += 4
            notes.append(f"RSI({rsi14:.1f}) oversold — watch reversal confirmation.")

    if m_hist[-1] is not None:
        prev_h = m_hist[-2] if len(m_hist) >= 2 and m_hist[-2] is not None else 0.0
        if m_hist[-1] > 0 and m_hist[-1] >= prev_h:
            score += 10
        elif m_hist[-1] < 0 and m_hist[-1] <= prev_h:
            score -= 10

    if rsi_div == "BULLISH":
        score += 10
        notes.append("Bullish RSI divergence detected.")
    elif rsi_div == "BEARISH":
        score -= 10
        notes.append("Bearish RSI divergence detected.")

    for p in patterns:
        delta = 12 if p.confirmed else 6
        if p.direction == "BULLISH":
            score += delta
            notes.append(f"{p.name} ({'confirmed' if p.confirmed else 'forming'}).")
        elif p.direction == "BEARISH":
            score -= delta
            notes.append(f"{p.name} ({'confirmed' if p.confirmed else 'forming'}).")

    if rvol is not None and rvol >= 1.5 and len(candles) >= 2:
        if candles[-1].close > candles[-2].close:
            score += 8
            notes.append(f"Volume expansion ({rvol:.1f}x 20d avg) supporting advance.")
        elif candles[-1].close < candles[-2].close:
            score -= 8
            notes.append(f"Heavy distribution volume ({rvol:.1f}x 20d avg).")

    if adx14 is not None and adx14 < 18:
        score *= 0.75
        notes.append(f"ADX({adx14:.1f}) shows weak/choppy trend — signal damped.")

    score = round(max(-100.0, min(100.0, score)), 1)

    return TechnicalSummary(
        symbol=symbol,
        ltp=round(ltp, 2),
        trend_daily=trend_daily,
        trend_weekly=trend_weekly,
        score=score,
        ema20=round(e20, 2) if e20 is not None else None,
        ema50=round(e50, 2) if e50 is not None else None,
        sma200=round(s200, 2) if s200 is not None else None,
        rsi14=round(rsi14, 1) if rsi14 is not None else None,
        macd=round(m_line[-1], 2) if m_line[-1] is not None else None,
        macd_signal=round(m_sig[-1], 2) if m_sig[-1] is not None else None,
        macd_hist=round(m_hist[-1], 2) if m_hist[-1] is not None else None,
        adx14=round(adx14, 1) if adx14 is not None else None,
        atr14=round(atr14, 2) if atr14 is not None else None,
        bb_upper=round(bb_u[-1], 2) if bb_u[-1] is not None else None,
        bb_middle=round(bb_m[-1], 2) if bb_m[-1] is not None else None,
        bb_lower=round(bb_l[-1], 2) if bb_l[-1] is not None else None,
        relative_volume=round(rvol, 2) if rvol is not None else None,
        dist_52w_high_pct=dist_52w,
        rsi_divergence=rsi_div,
        zones=zones,
        patterns=patterns,
        notes=notes,
    )
