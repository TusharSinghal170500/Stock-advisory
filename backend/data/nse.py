"""
Polite live NSE India public API client & pure parsers (zero auth required).

Verified live endpoints:
  - /api/fiidiiTradeReact                              -> FII/FPI & DII daily cash flows
  - /api/corporate-board-meetings?index=equities       -> upcoming Financial Results dates
  - /api/corporate-announcements?index=equities&symbol -> date-filtered corporate filings (PDF)
  - /api/marketStatus                                  -> Capital Market status + NIFTY 50 + GIFT NIFTY
  - /api/allIndices                                    -> NIFTY 50 breadth (adv/dec) + live India VIX
  - /api/snapshot-capital-market-largedeal             -> latest Bulk & Block deals

Avoids india-trade-cli bugs:
  - Parses NSE '%d-%b-%Y' dates strictly into ISO 'YYYY-MM-DD'
  - Uses date-filtered announcements (~7 KB instead of ~1.9 MB)
  - Closes httpx.Client cleanly with polite throttling & TTL caching
  - Does NOT misclassify entities with naive substring rules like 'LIC'
"""

from __future__ import annotations

import threading
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.models import NewsItem

_BASE_URL = "https://www.nseindia.com"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en-US;q=0.9,en;q=0.8",
    "Referer": "https://www.nseindia.com/",
}
_MIN_INTERVAL_SEC = 0.35
_LOCK = threading.Lock()
_last_ts = 0.0
_CACHE_TTL_SEC = 300.0  # 5 minutes


def _throttle() -> None:
    global _last_ts
    now = time.monotonic()
    wait = _MIN_INTERVAL_SEC - (now - _last_ts)
    if wait > 0:
        time.sleep(wait)
    _last_ts = time.monotonic()


def _parse_nse_date(raw: Any) -> Optional[date]:
    if not raw:
        return None
    s = str(raw).strip().split(" ")[0]
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _to_float(raw: Any) -> Optional[float]:
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", "").strip())
    except ValueError:
        return None


# ── Pure Parsers (unit-tested offline) ────────────────────────


def parse_fii_dii(rows: Any) -> Optional[Tuple[str, float, float]]:
    """Return (iso_date, fii_net_cr, dii_net_cr) from /api/fiidiiTradeReact."""
    if not isinstance(rows, list) or not rows:
        return None
    iso_date: Optional[str] = None
    fii_net: Optional[float] = None
    dii_net: Optional[float] = None
    for row in rows:
        if not isinstance(row, dict):
            continue
        cat = str(row.get("category", "")).upper()
        dt = _parse_nse_date(row.get("date"))
        if dt and iso_date is None:
            iso_date = dt.isoformat()
        val = _to_float(row.get("netValue"))
        if val is None:
            continue
        if "FII" in cat or "FPI" in cat:
            fii_net = val
        elif "DII" in cat:
            dii_net = val
    if iso_date is None or (fii_net is None and dii_net is None):
        return None
    return iso_date, (fii_net if fii_net is not None else 0.0), (dii_net if dii_net is not None else 0.0)


def parse_board_meetings(rows: Any, today: Optional[date] = None) -> Dict[str, int]:
    """Return {SYMBOL: nearest_days_to_results} for upcoming Financial Results only."""
    ref = today or date.today()
    out: Dict[str, int] = {}
    if not isinstance(rows, list):
        return out
    for row in rows:
        if not isinstance(row, dict):
            continue
        purpose = str(row.get("bm_purpose", "")).lower()
        desc = str(row.get("bm_desc", "")).lower()
        if "financial result" not in purpose and "financial result" not in desc:
            continue
        sym = str(row.get("bm_symbol", "")).strip().upper()
        dt = _parse_nse_date(row.get("bm_date"))
        if not sym or not dt:
            continue
        delta = (dt - ref).days
        if delta < 0:
            continue
        if sym not in out or delta < out[sym]:
            out[sym] = delta
    return out


def parse_announcements(rows: Any, symbol: str, sentiment_fn=None) -> List[NewsItem]:
    """Convert NSE corporate announcements to NewsItem(scope='CORPORATE_FILING')."""
    if not isinstance(rows, list):
        return []
    out: List[NewsItem] = []
    sym = symbol.upper()
    for row in rows:
        if not isinstance(row, dict):
            continue
        desc = str(row.get("desc", "Corporate Filing")).strip()
        text = str(row.get("attchmntText", "")).strip()
        raw_dt = str(row.get("an_dt", "")).strip()
        iso_pub = raw_dt
        for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y"):
            try:
                iso_pub = datetime.strptime(raw_dt, fmt).replace(tzinfo=timezone.utc).isoformat()
                break
            except ValueError:
                continue
        url = str(row.get("attchmntFile") or "https://www.nseindia.com/companies-listing/corporate-filings-announcements")
        title = f"{sym}: {desc}"
        summary = text[:300]
        sent = sentiment_fn(f"{desc} {summary}") if sentiment_fn else 0.0
        out.append(
            NewsItem(
                title=title,
                source="NSE Filing",
                scope="CORPORATE_FILING",
                published=iso_pub,
                url=url,
                sentiment_score=sent,
                summary=summary,
                symbol=sym,
            )
        )
    return out


_TRACKED_INDICES = (
    "NIFTY 50",
    "NIFTY BANK",
    "NIFTY MIDCAP 100",
    "NIFTY IT",
    "NIFTY PHARMA",
    "INDIA VIX",
)


def parse_market_and_indices(
    market_status_json: Optional[Dict[str, Any]],
    all_indices_json: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    out: Dict[str, Any] = {"indices": []}
    if isinstance(market_status_json, dict):
        for ms in market_status_json.get("marketState", []):
            if str(ms.get("market", "")).lower() == "capital market":
                out["market_status"] = str(ms.get("marketStatus", ""))
                out["market_status_message"] = str(ms.get("marketStatusMessage", ""))
                out["market_trade_date"] = str(ms.get("tradeDate", ""))
                if ms.get("index") == "NIFTY 50":
                    out["nifty50"] = _to_float(ms.get("last"))
                    out["nifty50_change_pct"] = _to_float(ms.get("percentChange"))
                break
        gn = market_status_json.get("giftnifty")
        if isinstance(gn, dict):
            out["gift_nifty"] = _to_float(gn.get("LASTPRICE"))
            out["gift_nifty_change_pct"] = _to_float(gn.get("PERCHANGE"))
            out["gift_nifty_change"] = _to_float(gn.get("DAYCHANGE"))
            out["gift_nifty_timestamp"] = str(gn.get("TIMESTMP", ""))

    if isinstance(all_indices_json, dict):
        by_name: Dict[str, Dict[str, Any]] = {}
        for row in all_indices_json.get("data", []):
            idx = str(row.get("index", "")).upper()
            if idx in _TRACKED_INDICES:
                last = _to_float(row.get("last"))
                var = _to_float(row.get("variation"))
                pct = _to_float(row.get("percentChange"))
                hi = _to_float(row.get("high"))
                lo = _to_float(row.get("low"))
                op = _to_float(row.get("open"))
                adv = _to_float(row.get("advances"))
                dec = _to_float(row.get("declines"))
                by_name[idx] = {
                    "name": idx,
                    "exchange": "NSE",
                    "last": last,
                    "change": var,
                    "change_pct": pct,
                    "open": op,
                    "high": hi,
                    "low": lo,
                    "advances": int(adv) if adv is not None else None,
                    "declines": int(dec) if dec is not None else None,
                    "source": "NSE",
                    "verify_url": "https://www.nseindia.com/market-data/live-market-indices",
                }
            if idx == "NIFTY 50":
                if out.get("nifty50") is None:
                    out["nifty50"] = _to_float(row.get("last"))
                    out["nifty50_change_pct"] = _to_float(row.get("percentChange"))
                adv = _to_float(row.get("advances"))
                dec = _to_float(row.get("declines"))
                out["nifty_advances"] = int(adv) if adv is not None else None
                out["nifty_declines"] = int(dec) if dec is not None else None
            elif idx == "INDIA VIX":
                out["india_vix"] = _to_float(row.get("last"))
        out["indices"] = [by_name[name] for name in _TRACKED_INDICES if name in by_name]
    return out


def parse_large_deals(
    payload: Optional[Dict[str, Any]],
    watchlist_symbols: Optional[Set[str]] = None,
    limit: int = 12,
) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {"as_on_date": None, "bulk_count": 0, "block_count": 0, "deals": []}
    dt = _parse_nse_date(payload.get("as_on_date"))
    bulk = payload.get("BULK_DEALS_DATA") or []
    block = payload.get("BLOCK_DEALS_DATA") or []
    watch = {s.upper() for s in (watchlist_symbols or set())}

    combined: List[Dict[str, Any]] = []
    for kind, items in (("BLOCK", block), ("BULK", bulk)):
        if not isinstance(items, list):
            continue
        for row in items:
            if not isinstance(row, dict):
                continue
            sym = str(row.get("symbol", "")).strip().upper()
            qty = _to_float(row.get("qty")) or 0.0
            price = _to_float(row.get("watp")) or 0.0
            value_cr = round((qty * price) / 1e7, 2) if (qty and price) else 0.0
            entry = {
                "kind": kind,
                "symbol": sym,
                "name": str(row.get("name", sym)).strip(),
                "client": str(row.get("clientName", "")).strip(),
                "side": str(row.get("buySell", "")).strip().upper(),
                "qty": int(qty),
                "price": round(price, 2),
                "value_cr": value_cr,
                "date": dt.isoformat() if dt else str(row.get("date", "")),
                "in_watchlist": sym in watch,
            }
            combined.append(entry)

    # Sort watchlist hits first, then largest ₹ value
    combined.sort(key=lambda d: (0 if d["in_watchlist"] else 1, -d["value_cr"]))
    return {
        "as_on_date": dt.isoformat() if dt else None,
        "bulk_count": len(bulk) if isinstance(bulk, list) else 0,
        "block_count": len(block) if isinstance(block, list) else 0,
        "deals": combined[:limit],
    }


# ── Live Cached Client ────────────────────────────────────────


class NseLiveClient:
    """Thread-safe, TTL-cached live client for public NSE India APIs."""

    def __init__(self, ttl_sec: float = _CACHE_TTL_SEC) -> None:
        self.ttl_sec = ttl_sec
        self._cache: Dict[str, Tuple[float, Any]] = {}

    def _cached(self, key: str, loader) -> Any:
        now = time.monotonic()
        with _LOCK:
            hit = self._cache.get(key)
            if hit and (now - hit[0]) < self.ttl_sec:
                return hit[1]
        data = loader()
        if data is not None:
            with _LOCK:
                self._cache[key] = (now, data)
        return data

    def _get_json(self, path: str, params: Optional[Dict[str, str]] = None) -> Any:
        try:
            import httpx  # type: ignore
        except ImportError:
            return None
        with _LOCK:
            try:
                _throttle()
                with httpx.Client(headers=_HEADERS, follow_redirects=True, timeout=10.0) as client:
                    resp = client.get(f"{_BASE_URL}{path}", params=params)
                    if resp.status_code != 200:
                        return None
                    return resp.json()
            except Exception:
                return None

    def get_fii_dii(self) -> Optional[Tuple[str, float, float]]:
        return self._cached("fiidii", lambda: parse_fii_dii(self._get_json("/api/fiidiiTradeReact")))

    def get_upcoming_earnings_map(self) -> Dict[str, int]:
        res = self._cached(
            "board_meetings",
            lambda: parse_board_meetings(
                self._get_json("/api/corporate-board-meetings", params={"index": "equities"})
            ),
        )
        return res if isinstance(res, dict) else {}

    def get_market_snapshot(self) -> Dict[str, Any]:
        def _load():
            ms = self._get_json("/api/marketStatus")
            ai = self._get_json("/api/allIndices")
            parsed = parse_market_and_indices(ms, ai)
            return parsed or None

        res = self._cached("market_snapshot", _load)
        return res if isinstance(res, dict) else {}

    def get_announcements(self, symbol: str, days_back: int = 30, limit: int = 5, sentiment_fn=None) -> List[NewsItem]:
        sym = symbol.upper()
        today = date.today()
        from_d = (today - timedelta(days=days_back)).strftime("%d-%m-%Y")
        to_d = today.strftime("%d-%m-%Y")

        def _load():
            raw = self._get_json(
                "/api/corporate-announcements",
                params={"index": "equities", "symbol": sym, "from_date": from_d, "to_date": to_d},
            )
            if raw is None:
                return None
            return parse_announcements(raw, sym, sentiment_fn=sentiment_fn)[:limit]

        res = self._cached(f"ann:{sym}", _load)
        return res if isinstance(res, list) else []

    def get_large_deals(self, watchlist_symbols: Optional[Set[str]] = None, limit: int = 12) -> Dict[str, Any]:
        raw = self._cached(
            "large_deals",
            lambda: self._get_json("/api/snapshot-capital-market-largedeal"),
        )
        return parse_large_deals(raw, watchlist_symbols=watchlist_symbols, limit=limit)


nse_client = NseLiveClient()
