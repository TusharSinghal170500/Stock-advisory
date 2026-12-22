"""
Local India + Global news and macro provider.

Fixes over india-trade-cli:
  - Phrase-aware sentiment scoring (handles multi-word phrases like 'rate hike')
  - Uses httpx.Client with explicit timeout + proper close for RSS feeds
  - Strict ISO date sorting for FII/DII history
  - Explicit INDIA_LOCAL / GLOBAL / CORPORATE_FILING scope tags
  - Thread-safe TTL caching for macro & news
"""

from __future__ import annotations

import html
import math
import os
import re
import threading
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from backend.data.demo_fixtures import get_demo_macro, get_demo_news
from backend.data.nse import nse_client
from backend.models import MacroSnapshot, NewsItem
from backend.storage import AdvisoryStore

_MACRO_TTL_SEC = 300.0  # 5 minutes
_NEWS_TTL_SEC = 300.0  # 5 minutes

INDIA_RSS_FEEDS: Dict[str, str] = {
    "ET Markets": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "MoneyControl": "https://www.moneycontrol.com/rss/latestnews.xml",
    "Business Standard": "https://www.business-standard.com/rss/markets-106.rss",
    "LiveMint Markets": "https://www.livemint.com/rss/markets",
    "Hindu BL": "https://www.thehindubusinessline.com/markets/?service=rss",
}

_BULLISH_PHRASES = (
    "beats estimate",
    "strong growth",
    "order win",
    "upgrade",
    "rate cut",
    "net buyers",
    "record profit",
    "margin expansion",
    "buyback",
    "outperform",
    "bullish",
    "rally",
    "surge",
    "healthy asset quality",
    "maintains industry-leading",
    "rise",
    "gains",
    "jumps",
)
_BEARISH_PHRASES = (
    "rate hike",
    "misses estimate",
    "downgrade",
    "promoter pledge",
    "net sellers",
    "profit fall",
    "margin pressure",
    "usfda warning",
    "sebi notice",
    "default",
    "fraud",
    "auditor resignation",
    "weak guidance",
    "selloff",
    "crash",
    "headwind",
    "slump",
    "falls",
    "drops",
    "plunges",
)


def _as_float(val) -> Optional[float]:
    try:
        if hasattr(val, "iloc"):
            val = val.iloc[0]
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except Exception:
        return None


def score_headline_sentiment(text: str) -> float:
    """Phrase-aware headline sentiment score normalized to -100..+100."""
    low = re.sub(r"\s+", " ", (text or "").lower())
    pos = sum(1 for p in _BULLISH_PHRASES if p in low)
    neg = sum(1 for p in _BEARISH_PHRASES if p in low)
    if pos == 0 and neg == 0:
        return 0.0
    raw = (pos - neg) / (pos + neg)
    return round(max(-100.0, min(100.0, raw * 100.0)), 1)


def _classify_regime(
    vix: Optional[float],
    us10y_bps: Optional[float],
    fii_streak: int,
    brent_chg: Optional[float],
) -> str:
    score = 0
    if vix is not None:
        if vix < 14:
            score += 2
        elif vix < 18:
            score += 1
        elif vix < 23:
            score -= 1
        else:
            score -= 2
    if fii_streak >= 2:
        score += 1
    elif fii_streak <= -2:
        score -= 1
    if us10y_bps is not None:
        if us10y_bps >= 10:
            score -= 1
        elif us10y_bps <= -5:
            score += 1
    if brent_chg is not None and brent_chg >= 4.0:
        score -= 1

    if score >= 2:
        return "RISK_ON"
    if score >= 0:
        return "NEUTRAL"
    if score == -1:
        return "CAUTIOUS"
    return "RISK_OFF"


class NewsMacroService:
    """Fetches local India news, global news, and global macro indicators."""

    def __init__(self, store: AdvisoryStore, data_mode: str = "demo") -> None:
        self.store = store
        self.data_mode = data_mode.lower()
        self._lock = threading.Lock()
        self._macro_cache: Optional[Tuple[float, MacroSnapshot]] = None
        self._news_cache: Dict[Tuple[Optional[str], int], Tuple[float, List[NewsItem]]] = {}

    def get_macro_snapshot(self) -> MacroSnapshot:
        if self.data_mode == "demo":
            snap = get_demo_macro()
            if snap.fii_net_cr is not None and snap.dii_net_cr is not None:
                self.store.upsert_fii_dii(snap.as_of, snap.fii_net_cr, snap.dii_net_cr, "demo")
            return snap

        now = time.monotonic()
        with self._lock:
            if self._macro_cache and (now - self._macro_cache[0]) < _MACRO_TTL_SEC:
                return self._macro_cache[1]

        as_of = datetime.now(timezone.utc).date().isoformat()
        vals: Dict[str, Optional[float]] = {}
        try:
            import yfinance as yf  # type: ignore

            tickers = {
                "nifty50": "^NSEI",
                "india_vix": "^INDIAVIX",
                "usdinr": "INR=X",
                "brent_crude": "BZ=F",
                "gold_usd": "GC=F",
                "us10y_yield": "^TNX",
                "dxy": "DX-Y.NYB",
            }
            for key, tk in tickers.items():
                try:
                    df = yf.Ticker(tk).history(period="5d", interval="1d")
                    if df is not None and len(df) >= 2:
                        c_now = _as_float(df["Close"].iloc[-1])
                        c_prev = _as_float(df["Close"].iloc[-2])
                        if c_now is not None and c_prev is not None:
                            vals[key] = round(c_now, 2)
                            if key == "us10y_yield":
                                vals["us10y_change_bps"] = round((c_now - c_prev) * 100.0, 1)
                            else:
                                vals[f"{key}_change_pct"] = (
                                    round(((c_now - c_prev) / c_prev) * 100.0, 2) if c_prev else 0.0
                                )
                except Exception:
                    continue
        except Exception:
            pass

        # Live NSE FII/DII daily cash flow + persist chronologically in SQLite
        nse_fii = nse_client.get_fii_dii()
        if nse_fii is not None:
            fii_iso, fii_val, dii_val = nse_fii
            self.store.upsert_fii_dii(fii_iso, fii_val, dii_val, "nse")

        # Live NSE marketStatus + allIndices (NIFTY 50, India VIX, GIFT NIFTY, A/D breadth)
        nse_ms = nse_client.get_market_snapshot()
        if nse_ms.get("nifty50") is not None:
            vals["nifty50"] = round(float(nse_ms["nifty50"]), 2)
        if nse_ms.get("nifty50_change_pct") is not None:
            vals["nifty50_change_pct"] = round(float(nse_ms["nifty50_change_pct"]), 2)
        if nse_ms.get("india_vix") is not None:
            vals["india_vix"] = round(float(nse_ms["india_vix"]), 2)

        history = self.store.get_fii_dii_history(days=10)
        # Do not leak demo FII/DII records into live mode!
        live_history = [r for r in history if r.get("source") != "demo"]
        fii_net = live_history[0]["fii_net_cr"] if live_history else None
        dii_net = live_history[0]["dii_net_cr"] if live_history else None
        fii_date = live_history[0]["date"] if live_history else None
        streak = 0
        for row in live_history:
            net = row["fii_net_cr"]
            if net > 0 and streak >= 0:
                streak += 1
            elif net < 0 and streak <= 0:
                streak -= 1
            else:
                break

        # Include single-day heavy institutional flow in regime even before multi-day history builds
        effective_streak = streak
        if fii_net is not None:
            if fii_net <= -3000:
                effective_streak = min(effective_streak, -2)
            elif fii_net >= 3000:
                effective_streak = max(effective_streak, 2)

        regime = _classify_regime(
            vals.get("india_vix"),
            vals.get("us10y_change_bps"),
            effective_streak,
            vals.get("brent_crude_change_pct"),
        )
        snap = MacroSnapshot(
            as_of=as_of,
            nifty50=vals.get("nifty50"),
            nifty50_change_pct=vals.get("nifty50_change_pct"),
            india_vix=vals.get("india_vix"),
            usdinr=vals.get("usdinr"),
            usdinr_change_pct=vals.get("usdinr_change_pct"),
            brent_crude=vals.get("brent_crude"),
            brent_change_pct=vals.get("brent_crude_change_pct"),
            gold_usd=vals.get("gold_usd"),
            gold_change_pct=vals.get("gold_change_pct"),
            us10y_yield=vals.get("us10y_yield"),
            us10y_change_bps=vals.get("us10y_change_bps"),
            dxy=vals.get("dxy"),
            dxy_change_pct=vals.get("dxy_change_pct"),
            fii_net_cr=fii_net,
            dii_net_cr=dii_net,
            fii_date=fii_date,
            fii_streak_days=streak,
            gift_nifty=nse_ms.get("gift_nifty"),
            gift_nifty_change_pct=nse_ms.get("gift_nifty_change_pct"),
            nifty_advances=nse_ms.get("nifty_advances"),
            nifty_declines=nse_ms.get("nifty_declines"),
            market_status=nse_ms.get("market_status"),
            market_status_message=nse_ms.get("market_status_message"),
            regime=regime,
            source="nse+yfinance" if (nse_fii or nse_ms) else "yfinance",
        )
        with self._lock:
            self._macro_cache = (now, snap)
        return snap

    def get_news(self, symbol: Optional[str] = None, limit: int = 12) -> List[NewsItem]:
        if self.data_mode == "demo":
            items = get_demo_news(symbol)
            self.store.log_news(items)
            return items[:limit]

        sym_key = symbol.upper() if symbol else None
        cache_key = (sym_key, limit)
        now = time.monotonic()
        with self._lock:
            cached = self._news_cache.get(cache_key)
            if cached and (now - cached[0]) < _NEWS_TTL_SEC:
                return cached[1]

        items: List[NewsItem] = []
        # 1. Local India RSS feeds (no API key needed, bounded 6s httpx timeout)
        try:
            import feedparser  # type: ignore
            import httpx  # type: ignore

            headers = {"User-Agent": "Mozilla/5.0 (compatible; IndiaAdvisoryDesk/0.1)"}
            with httpx.Client(timeout=6.0, follow_redirects=True, headers=headers) as client:
                for source, url in INDIA_RSS_FEEDS.items():
                    try:
                        resp = client.get(url)
                        if resp.status_code != 200:
                            continue
                        feed = feedparser.parse(resp.text)
                        for entry in getattr(feed, "entries", [])[:15]:
                            title = str(entry.get("title", "")).strip()
                            if not title:
                                continue
                            if sym_key and sym_key not in title.upper():
                                continue
                            raw_sum = re.sub(r"<[^>]+>", "", str(entry.get("summary", "")))
                            # Unescape twice to handle double-encoded entities like &amp;nbsp;
                            summary = html.unescape(html.unescape(raw_sum)).replace("\xa0", " ")[:300].strip()
                            pub = str(entry.get("published", ""))
                            if hasattr(entry, "published_parsed") and entry.published_parsed:
                                try:
                                    pub = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc).isoformat()
                                except Exception:
                                    pass
                            items.append(
                                NewsItem(
                                    title=title,
                                    source=source,
                                    scope="INDIA_LOCAL",
                                    published=pub,
                                    url=str(entry.get("link", "")),
                                    sentiment_score=score_headline_sentiment(f"{title} {summary}"),
                                    summary=summary,
                                    symbol=sym_key,
                                )
                            )
                    except Exception:
                        continue
        except Exception:
            pass

        # 1b. NSE corporate filings for requested symbol (or compact fetch for top tickers)
        if sym_key:
            try:
                items.extend(
                    nse_client.get_announcements(
                        sym_key, days_back=30, limit=5, sentiment_fn=score_headline_sentiment
                    )
                )
            except Exception:
                pass

        # 2. Optional global news via NewsAPI (only if user adds NEWSAPI_KEY)
        news_key = os.environ.get("NEWSAPI_KEY", "").strip()
        if news_key:
            try:
                import httpx  # type: ignore

                query = f"{sym_key} India stock" if sym_key else "India stock market global macro Fed crude"
                with httpx.Client(timeout=8.0) as client:
                    resp = client.get(
                        "https://newsapi.org/v2/everything",
                        params={
                            "q": query,
                            "language": "en",
                            "sortBy": "publishedAt",
                            "pageSize": min(limit, 20),
                            "apiKey": news_key,
                        },
                    )
                    resp.raise_for_status()
                    for art in resp.json().get("articles", []):
                        title = str(art.get("title", "")).strip()
                        if not title or "[Removed]" in title:
                            continue
                        summary = str(art.get("description") or "")[:300]
                        items.append(
                            NewsItem(
                                title=title,
                                source=str(art.get("source", {}).get("name", "NewsAPI")),
                                scope="GLOBAL",
                                published=str(art.get("publishedAt", "")),
                                url=str(art.get("url", "")),
                                sentiment_score=score_headline_sentiment(f"{title} {summary}"),
                                summary=summary,
                                symbol=sym_key,
                            )
                        )
            except Exception:
                pass

        items.sort(key=lambda x: x.published, reverse=True)
        dedup: List[NewsItem] = []
        seen = set()
        for item in items:
            key = item.title[:60].lower()
            if key not in seen:
                seen.add(key)
                dedup.append(item)
        result = dedup[:limit]
        self.store.log_news(result)
        with self._lock:
            self._news_cache[cache_key] = (now, result)
        return result
