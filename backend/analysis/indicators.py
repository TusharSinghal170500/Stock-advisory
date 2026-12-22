"""
Pure-Python technical indicators with exact Wilder smoothing and zero look-ahead.

Fixes over india-trade-cli:
  - RSI handles avg_loss == 0 -> 100.0 (not NaN/50.0)
  - ADX and ATR use true Wilder smoothing (not EMA span)
  - Never labels a shorter SMA as '200 DMA' when fewer than 200 bars exist
"""

from __future__ import annotations

import math
from datetime import date
from typing import List, Optional, Tuple

from backend.models import Candle


def sma_series(values: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return out
    running = sum(values[:period])
    out[period - 1] = running / period
    for i in range(period, len(values)):
        running += values[i] - values[i - period]
        out[i] = running / period
    return out


def ema_series(values: List[float], period: int) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if period <= 0 or len(values) < period:
        return out
    k = 2.0 / (period + 1.0)
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1.0 - k)
        out[i] = prev
    return out


def rsi_series(values: List[float], period: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(values)
    if period <= 0 or len(values) <= period:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        delta = values[i] - values[i - 1]
        if delta > 0:
            gains += delta
        else:
            losses -= delta
    avg_gain = gains / period
    avg_loss = losses / period
    out[period] = _rsi_from_avgs(avg_gain, avg_loss)
    for i in range(period + 1, len(values)):
        delta = values[i] - values[i - 1]
        gain = delta if delta > 0 else 0.0
        loss = -delta if delta < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[i] = _rsi_from_avgs(avg_gain, avg_loss)
    return out


def _rsi_from_avgs(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    if avg_gain == 0.0:
        return 0.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def macd_series(
    values: List[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> Tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
    ema_fast = ema_series(values, fast)
    ema_slow = ema_series(values, slow)
    macd_line: List[Optional[float]] = [None] * len(values)
    valid_vals: List[float] = []
    valid_idx: List[int] = []
    for i in range(len(values)):
        if ema_fast[i] is not None and ema_slow[i] is not None:
            m = float(ema_fast[i]) - float(ema_slow[i])
            macd_line[i] = m
            valid_vals.append(m)
            valid_idx.append(i)
    sig_compact = ema_series(valid_vals, signal)
    signal_line: List[Optional[float]] = [None] * len(values)
    hist_line: List[Optional[float]] = [None] * len(values)
    for k, orig_i in enumerate(valid_idx):
        if sig_compact[k] is not None:
            signal_line[orig_i] = sig_compact[k]
            hist_line[orig_i] = float(macd_line[orig_i]) - float(sig_compact[k])
    return macd_line, signal_line, hist_line


def bollinger_series(
    values: List[float],
    period: int = 20,
    num_std: float = 2.0,
) -> Tuple[List[Optional[float]], List[Optional[float]], List[Optional[float]]]:
    mid = sma_series(values, period)
    upper: List[Optional[float]] = [None] * len(values)
    lower: List[Optional[float]] = [None] * len(values)
    for i in range(period - 1, len(values)):
        m = mid[i]
        if m is None:
            continue
        window = values[i - period + 1 : i + 1]
        var = sum((x - m) ** 2 for x in window) / period
        sd = math.sqrt(var)
        upper[i] = m + num_std * sd
        lower[i] = m - num_std * sd
    return upper, mid, lower


def atr_series(candles: List[Candle], period: int = 14) -> List[Optional[float]]:
    out: List[Optional[float]] = [None] * len(candles)
    if len(candles) <= period:
        return out
    trs: List[float] = [0.0]
    for i in range(1, len(candles)):
        h, l, pc = candles[i].high, candles[i].low, candles[i - 1].close
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    atr = sum(trs[1 : period + 1]) / period
    out[period] = atr
    for i in range(period + 1, len(candles)):
        atr = (atr * (period - 1) + trs[i]) / period
        out[i] = atr
    return out


def adx_series(candles: List[Candle], period: int = 14) -> List[Optional[float]]:
    """True Wilder ADX(14)."""
    n = len(candles)
    out: List[Optional[float]] = [None] * n
    if n < period * 2 + 1:
        return out
    trs: List[float] = [0.0]
    plus_dm: List[float] = [0.0]
    minus_dm: List[float] = [0.0]
    for i in range(1, n):
        up = candles[i].high - candles[i - 1].high
        down = candles[i - 1].low - candles[i].low
        plus_dm.append(up if (up > down and up > 0) else 0.0)
        minus_dm.append(down if (down > up and down > 0) else 0.0)
        h, l, pc = candles[i].high, candles[i].low, candles[i - 1].close
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))

    tr_s = sum(trs[1 : period + 1])
    p_s = sum(plus_dm[1 : period + 1])
    m_s = sum(minus_dm[1 : period + 1])
    dx_vals: List[Tuple[int, float]] = []

    def _calc_dx(tr_v: float, p_v: float, m_v: float) -> float:
        if tr_v == 0.0:
            return 0.0
        pdi = 100.0 * p_v / tr_v
        mdi = 100.0 * m_v / tr_v
        denom = pdi + mdi
        return 100.0 * abs(pdi - mdi) / denom if denom > 0 else 0.0

    dx_vals.append((period, _calc_dx(tr_s, p_s, m_s)))
    for i in range(period + 1, n):
        tr_s = tr_s - (tr_s / period) + trs[i]
        p_s = p_s - (p_s / period) + plus_dm[i]
        m_s = m_s - (m_s / period) + minus_dm[i]
        dx_vals.append((i, _calc_dx(tr_s, p_s, m_s)))

    if len(dx_vals) < period:
        return out
    adx = sum(v for _, v in dx_vals[:period]) / period
    out[dx_vals[period - 1][0]] = adx
    for idx, dx_v in dx_vals[period:]:
        adx = (adx * (period - 1) + dx_v) / period
        out[idx] = adx
    return out


def relative_volume(candles: List[Candle], lookback: int = 20) -> Optional[float]:
    if len(candles) < lookback + 1:
        return None
    avg_vol = sum(c.volume for c in candles[-lookback - 1 : -1]) / lookback
    if avg_vol <= 0:
        return None
    return candles[-1].volume / avg_vol


def resample_weekly(candles: List[Candle]) -> List[Candle]:
    """Group daily candles into ISO-week candles strictly ordered oldest -> newest."""
    if not candles:
        return []
    buckets: List[List[Candle]] = []
    current_key: Optional[Tuple[int, int]] = None
    for c in candles:
        try:
            d = date.fromisoformat(c.date[:10])
            iso = d.isocalendar()
            key = (iso[0], iso[1])
        except ValueError:
            key = (0, len(buckets))
        if key != current_key:
            buckets.append([c])
            current_key = key
        else:
            buckets[-1].append(c)

    weekly: List[Candle] = []
    for grp in buckets:
        weekly.append(
            Candle(
                date=grp[-1].date,
                open=grp[0].open,
                high=max(x.high for x in grp),
                low=min(x.low for x in grp),
                close=grp[-1].close,
                volume=sum(x.volume for x in grp),
            )
        )
    return weekly
