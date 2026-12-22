"""
Incremental market data provider.

Priority:
  - In `demo` mode: explicit deterministic demo fixtures (source="demo")
  - In `live` mode: ReadOnlyBroker -> yfinance (.NS/.BO) -> SQLite cache
Includes a thread-safe in-memory TTL cache so parallel UI calls don't hammer Yahoo Finance.
"""

from __future__ import annotations

import math
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from backend.brokers.base import ReadOnlyBroker
from backend.data.demo_fixtures import get_demo_ohlcv, get_demo_quote
from backend.models import Candle, Quote
from backend.storage import AdvisoryStore

_OHLCV_TTL_SEC = 300.0  # 5 minutes
# yfinance.download() uses shared global state internally and can cross-contaminate
# DataFrames across concurrent threads; serialize calls + use Ticker.history().
_YF_DOWNLOAD_LOCK = threading.Lock()


def _to_yf_ticker(symbol: str, exchange: str) -> str:
    sym = symbol.upper()
    if sym.startswith("^") or sym.endswith(".NS") or sym.endswith(".BO"):
        return sym
    return f"{sym}.BO" if exchange.upper() == "BSE" else f"{sym}.NS"


def _as_float(val) -> float | None:
    try:
        if hasattr(val, "iloc"):
            val = val.iloc[0]
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except Exception:
        return None


class MarketDataService:
    """Fetches and caches daily/weekly OHLCV and quotes with strict cache keys."""

    def __init__(
        self,
        store: AdvisoryStore,
        broker: ReadOnlyBroker,
        data_mode: str = "demo",
    ) -> None:
        self.store = store
        self.broker = broker
        self.data_mode = data_mode.lower()
        self._lock = threading.Lock()
        self._ohlcv_mem: Dict[Tuple[str, str, str, int], Tuple[float, List[Candle]]] = {}

    def get_ohlcv(
        self,
        symbol: str,
        exchange: str = "NSE",
        days: int = 320,
        interval: str = "1d",
    ) -> List[Candle]:
        sym = symbol.upper()
        exch = exchange.upper()
        iv = interval.lower()

        if self.data_mode == "demo":
            candles = get_demo_ohlcv(sym, days=days)
            self.store.upsert_ohlcv(sym, exch, iv, candles)
            return candles

        cache_key = (sym, exch, iv, days)
        now = time.monotonic()
        with self._lock:
            cached = self._ohlcv_mem.get(cache_key)
            if cached and (now - cached[0]) < _OHLCV_TTL_SEC:
                return cached[1]

        # 1. Active read-only broker
        if self.broker.is_connected:
            try:
                candles = self.broker.get_historical_ohlcv(sym, exch, days=days, interval=iv)
                if candles:
                    self.store.upsert_ohlcv(sym, exch, iv, candles)
                    with self._lock:
                        self._ohlcv_mem[cache_key] = (now, candles)
                    return candles
            except NotImplementedError:
                pass
            except Exception:
                pass

        # 2. yfinance fallback (exclusive end=tomorrow so today's bar is included!)
        try:
            import yfinance as yf  # type: ignore

            ticker = _to_yf_ticker(sym, exch)
            end_dt = datetime.now(timezone.utc).date() + timedelta(days=1)
            start_dt = end_dt - timedelta(days=int(days * 1.55))
            with _YF_DOWNLOAD_LOCK:
                df = yf.Ticker(ticker).history(
                    start=start_dt.isoformat(),
                    end=end_dt.isoformat(),
                    interval=iv,
                    auto_adjust=True,
                )
            if df is not None and not df.empty:
                candles: List[Candle] = []
                for idx, row in df.iterrows():
                    o = _as_float(row["Open"])
                    h = _as_float(row["High"])
                    l = _as_float(row["Low"])
                    c = _as_float(row["Close"])
                    v = _as_float(row["Volume"]) or 0.0
                    if None in (o, h, l, c) or c <= 0:
                        continue
                    d_str = str(idx.date()) if hasattr(idx, "date") else str(idx)[:10]
                    candles.append(
                        Candle(
                            date=d_str,
                            open=round(float(o), 2),
                            high=round(float(h), 2),
                            low=round(float(l), 2),
                            close=round(float(c), 2),
                            volume=float(v),
                        )
                    )
                if candles:
                    result = candles[-days:] if len(candles) > days else candles
                    self.store.upsert_ohlcv(sym, exch, iv, result)
                    with self._lock:
                        self._ohlcv_mem[cache_key] = (now, result)
                    return result
        except Exception:
            pass

        # 3. Local SQLite cache (isolated by symbol, exchange, interval)
        return self.store.get_ohlcv(sym, exch, iv, limit=days)

    def get_quotes(self, symbols: List[str], exchange: str = "NSE") -> Dict[str, Quote]:
        syms = [s.upper() for s in symbols if s]
        if not syms:
            return {}

        if self.data_mode == "demo":
            return {s: get_demo_quote(s, exchange) for s in syms}

        quotes: Dict[str, Quote] = {}
        if self.broker.is_connected:
            try:
                quotes.update(self.broker.get_quotes(syms, exchange))
            except NotImplementedError:
                pass
            except Exception:
                pass

        missing = [s for s in syms if s not in quotes]
        for s in missing:
            candles = self.get_ohlcv(s, exchange=exchange, days=320)
            if len(candles) >= 2:
                last, prev = candles[-1], candles[-2]
                chg = round(last.close - prev.close, 2)
                pct = round(chg / prev.close * 100.0, 2) if prev.close > 0 else 0.0
                quotes[s] = Quote(
                    symbol=s,
                    exchange=exchange.upper(),
                    ltp=last.close,
                    open=last.open,
                    high=last.high,
                    low=last.low,
                    prev_close=prev.close,
                    volume=last.volume,
                    change=chg,
                    change_pct=pct,
                    source="yfinance",
                    timestamp=last.date,
                )
        return quotes
