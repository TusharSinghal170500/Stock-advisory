"""Shared runtime service container powering FastAPI, stdlib dev server, and CLI."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from backend.analysis.advisor import evaluate_watchlist
from backend.brokers.base import ReadOnlyBroker
from backend.brokers.csv_broker import CsvReadOnlyBroker
from backend.brokers.fyers_readonly import FyersReadOnlyBroker
from backend.brokers.zerodha_readonly import ZerodhaReadOnlyBroker
from backend.config import AppConfig, WatchlistItem, load_config, save_watchlist
from backend.data.fundamentals import FundamentalsService
from backend.data.market_data import MarketDataService
from backend.data.news_macro import NewsMacroService, score_headline_sentiment
from backend.data.nse import nse_client
from backend.models import AdviceCard
from backend.storage import AdvisoryStore


def _build_broker(config: AppConfig) -> ReadOnlyBroker:
    key = config.active_broker.lower()
    if key == "fyers":
        b = FyersReadOnlyBroker()
        if b.is_connected:
            return b
    elif key == "zerodha":
        b = ZerodhaReadOnlyBroker()
        if b.is_connected:
            return b
    return CsvReadOnlyBroker(
        csv_path=config.portfolio_csv_path,
        available_cash=config.risk.available_cash,
        total_capital=config.risk.total_capital,
    )


class AdvisoryService:
    """Strictly read-only advisory orchestrator (zero order-execution methods)."""

    def __init__(self, config: AppConfig | None = None) -> None:
        self.config = config or load_config()
        self.store = AdvisoryStore(self.config.db_path)
        self.broker = _build_broker(self.config)
        self.market = MarketDataService(self.store, self.broker, self.config.data_mode)
        self.fundamentals = FundamentalsService(self.store, self.config.data_mode)
        self.news_macro = NewsMacroService(self.store, self.config.data_mode)

    def _run_evaluation(self):
        funds = self.broker.get_funds()
        raw_holdings = self.broker.get_holdings()
        return evaluate_watchlist(
            config=self.config,
            market=self.market,
            fundamentals=self.fundamentals,
            news_macro=self.news_macro,
            raw_holdings=raw_holdings,
            available_cash=funds.available_cash,
        )

    def get_health(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "mode": "READ_ONLY",
            "order_execution_enabled": False,
            "data_mode": self.config.data_mode,
            "broker": self.broker.name,
            "broker_connected": self.broker.is_connected,
            "watchlist_count": len(self.config.watchlist),
        }

    def get_dashboard(self) -> Dict[str, Any]:
        cards, macro, holdings, total_capital = self._run_evaluation()
        invested = sum(h.invested for h in holdings)
        mkt_val = sum(h.market_value for h in holdings)
        pnl = mkt_val - invested
        pnl_pct = (pnl / invested * 100.0) if invested > 0 else 0.0
        cash = self.broker.get_funds().available_cash

        sector_map: Dict[str, float] = {}
        for h in holdings:
            sector_map[h.sector] = sector_map.get(h.sector, 0.0) + h.market_value
        sectors = [
            {
                "sector": s,
                "value": round(v, 2),
                "pct": round((v / total_capital * 100.0) if total_capital > 0 else 0.0, 1),
                "limit_pct": self.config.risk.max_sector_pct,
                "over_limit": ((v / total_capital * 100.0) if total_capital > 0 else 0.0)
                > self.config.risk.max_sector_pct,
            }
            for s, v in sorted(sector_map.items(), key=lambda kv: -kv[1])
        ]

        counts: Dict[str, int] = {}
        for c in cards:
            counts[c.action] = counts.get(c.action, 0) + 1

        news = [asdict(n) for n in self.news_macro.get_news(symbol=None, limit=10)]
        nse_deals = (
            nse_client.get_large_deals({w.symbol for w in self.config.watchlist}, limit=8)
            if self.config.data_mode == "live"
            else {"as_on_date": None, "bulk_count": 0, "block_count": 0, "deals": []}
        )

        # In live mode, attach recent NSE corporate filings to each card's news list
        cards_out = [c.to_dict() for c in cards]
        if self.config.data_mode == "live":
            filings_preview = []
            for item in self.config.watchlist[:3]:
                filings_preview.extend(
                    nse_client.get_announcements(
                        item.symbol, days_back=30, limit=2, sentiment_fn=score_headline_sentiment
                    )
                )
            for d_dict in cards_out:
                sym = d_dict["symbol"]
                ann = nse_client.get_announcements(
                    sym, days_back=30, limit=3, sentiment_fn=score_headline_sentiment
                )
                if ann:
                    d_dict["news"] = [asdict(a) for a in ann] + d_dict["news"][:4]
            if filings_preview:
                news = [asdict(f) for f in filings_preview] + news

        return {
            "meta": self.get_health(),
            "macro": asdict(macro),
            "live_market": self._build_live_market_tile(macro, cards),
            "nse_deals": nse_deals,
            "portfolio_summary": {
                "total_capital": round(total_capital, 2),
                "available_cash": round(cash, 2),
                "invested_cost": round(invested, 2),
                "market_value": round(mkt_val, 2),
                "unrealized_pnl": round(pnl, 2),
                "unrealized_pnl_pct": round(pnl_pct, 2),
                "holdings_count": len(holdings),
                "sectors": sectors,
            },
            "action_counts": counts,
            "cards": cards_out,
            "news": news,
            "risk_rules": {
                "max_risk_per_trade_pct": self.config.risk.max_risk_per_trade_pct,
                "max_single_stock_pct": self.config.risk.max_single_stock_pct,
                "max_sector_pct": self.config.risk.max_sector_pct,
                "earnings_blackout_days": self.config.risk.earnings_blackout_days,
                "min_reward_risk_ratio": self.config.risk.min_reward_risk_ratio,
            },
        }

    def get_advice_list(self) -> List[Dict[str, Any]]:
        cards, _, _, _ = self._run_evaluation()
        return [c.to_dict() for c in cards]

    def get_advice_detail(self, symbol: str) -> Optional[Dict[str, Any]]:
        sym = symbol.upper()
        cards, _, _, _ = self._run_evaluation()
        for c in cards:
            if c.symbol == sym:
                return c.to_dict()
        return None

    def get_portfolio(self) -> Dict[str, Any]:
        cards, _, holdings, total_capital = self._run_evaluation()
        card_map = {c.symbol: c for c in cards}
        rows = []
        for h in holdings:
            c = card_map.get(h.symbol)
            alloc_pct = (h.market_value / total_capital * 100.0) if total_capital > 0 else 0.0
            rows.append(
                {
                    "symbol": h.symbol,
                    "exchange": h.exchange,
                    "sector": h.sector,
                    "quantity": h.quantity,
                    "avg_price": round(h.avg_price, 2),
                    "ltp": round(h.ltp, 2),
                    "invested": round(h.invested, 2),
                    "market_value": round(h.market_value, 2),
                    "pnl": round(h.pnl, 2),
                    "pnl_pct": round(h.pnl_pct, 2),
                    "allocation_pct": round(alloc_pct, 1),
                    "over_limit": alloc_pct > self.config.risk.max_single_stock_pct,
                    "action": c.action if c else "HOLD",
                    "suggested_qty": c.sizing.suggested_qty if c else 0,
                    "stop_loss": c.sizing.stop_loss if c else None,
                    "headline": c.headline if c else "",
                }
            )
        return {
            "broker": self.broker.name,
            "is_read_only": True,
            "total_capital": round(total_capital, 2),
            "available_cash": round(self.broker.get_funds().available_cash, 2),
            "holdings": rows,
        }

    def get_watchlist(self) -> List[Dict[str, Any]]:
        return [asdict(w) for w in self.config.watchlist]

    def add_watchlist_item(self, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
        sym = str(payload.get("symbol", "")).strip().upper()
        if not sym or not sym.replace("-", "").replace("&", "").isalnum():
            raise ValueError("Invalid NSE/BSE symbol.")
        existing = [w for w in self.config.watchlist if w.symbol != sym]
        tmpl = str(payload.get("template", "NON_FINANCIAL")).upper()
        if tmpl not in ("NON_FINANCIAL", "BANK_NBFC"):
            tmpl = "NON_FINANCIAL"
        existing.append(
            WatchlistItem(
                symbol=sym,
                exchange=str(payload.get("exchange", "NSE")).upper(),
                name=str(payload.get("name", sym)).strip() or sym,
                sector=str(payload.get("sector", "General")).strip() or "General",
                template=tmpl,
                horizon=str(payload.get("horizon", "swing")).lower(),
                conviction=str(payload.get("conviction", "medium")).lower(),
                notes=str(payload.get("notes", "")).strip(),
            )
        )
        self.config.watchlist = existing
        save_watchlist(self.config.watchlist_path, existing)
        return self.get_watchlist()

    def remove_watchlist_item(self, symbol: str) -> List[Dict[str, Any]]:
        sym = symbol.upper()
        self.config.watchlist = [w for w in self.config.watchlist if w.symbol != sym]
        save_watchlist(self.config.watchlist_path, self.config.watchlist)
        return self.get_watchlist()

    def import_portfolio_csv(self, csv_text: str) -> Dict[str, Any]:
        if not isinstance(self.broker, CsvReadOnlyBroker):
            raise ValueError("CSV import only applies when active broker is Manual CSV.")
        parsed = self.broker.replace_csv(csv_text)
        return {"imported_count": len(parsed), "portfolio": self.get_portfolio()}

    def snapshot_journal(self) -> List[int]:
        cards, _, _, _ = self._run_evaluation()
        return [self.store.log_advice(c) for c in cards]

    def get_journal(self, limit: int = 50, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        return self.store.list_journal(limit=limit, symbol=symbol)

    def get_news(self, scope: Optional[str] = None, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        items = self.news_macro.get_news(symbol=symbol, limit=30)
        if self.config.data_mode == "live" and not symbol:
            filings = []
            for w in self.config.watchlist:
                filings.extend(
                    nse_client.get_announcements(
                        w.symbol, days_back=30, limit=2, sentiment_fn=score_headline_sentiment
                    )
                )
            items = filings + items
        if scope and scope.upper() in ("INDIA_LOCAL", "GLOBAL", "CORPORATE_FILING"):
            items = [i for i in items if i.scope == scope.upper()]
        return [asdict(i) for i in items]

    def get_nse_feed(self) -> Dict[str, Any]:
        watch = {w.symbol for w in self.config.watchlist}
        if self.config.data_mode != "live":
            return {
                "mode": "demo",
                "fii_dii_history": self.store.get_fii_dii_history(days=10),
                "earnings_upcoming": {},
                "large_deals": {"as_on_date": None, "bulk_count": 0, "block_count": 0, "deals": []},
            }
        macro = self.news_macro.get_macro_snapshot()
        earnings = nse_client.get_upcoming_earnings_map()
        watch_earnings = {s: earnings[s] for s in watch if s in earnings}
        return {
            "mode": "live",
            "market_status": macro.market_status,
            "market_status_message": macro.market_status_message,
            "gift_nifty": macro.gift_nifty,
            "gift_nifty_change_pct": macro.gift_nifty_change_pct,
            "nifty_advances": macro.nifty_advances,
            "nifty_declines": macro.nifty_declines,
            "fii_dii_history": [r for r in self.store.get_fii_dii_history(days=10) if r.get("source") != "demo"],
            "earnings_upcoming": watch_earnings,
            "large_deals": nse_client.get_large_deals(watch, limit=15),
        }

    def _build_sensex_entry(self) -> Optional[Dict[str, Any]]:
        if self.config.data_mode != "live":
            return {
                "name": "SENSEX",
                "exchange": "BSE",
                "last": 82750.0,
                "change": 210.5,
                "change_pct": 0.25,
                "open": 82600.0,
                "high": 82910.0,
                "low": 82480.0,
                "advances": None,
                "declines": None,
                "source": "demo",
                "verify_url": "https://www.bseindia.com/sensex/code/16/",
            }
        candles = self.market.get_ohlcv("^BSESN", exchange="BSE", days=5)
        if len(candles) >= 2:
            last, prev = candles[-1], candles[-2]
            chg = round(last.close - prev.close, 2)
            pct = round((chg / prev.close) * 100.0, 2) if prev.close > 0 else 0.0
            return {
                "name": "SENSEX",
                "exchange": "BSE",
                "last": round(last.close, 2),
                "change": chg,
                "change_pct": pct,
                "open": round(last.open, 2),
                "high": round(last.high, 2),
                "low": round(last.low, 2),
                "advances": None,
                "declines": None,
                "date": last.date,
                "source": "yfinance (^BSESN)",
                "verify_url": "https://www.bseindia.com/sensex/code/16/",
            }
        return None

    def _build_live_market_tile(self, macro, cards) -> Dict[str, Any]:
        ist = timezone(timedelta(hours=5, minutes=30))
        fetched_ist = datetime.now(ist).strftime("%d %b %Y, %H:%M:%S IST")
        if self.config.data_mode != "live":
            return {
                "status": "DEMO",
                "status_message": "Simulated offline dataset",
                "trade_date": macro.as_of,
                "fetched_at_ist": fetched_ist,
                "indices": [
                    {
                        "name": "NIFTY 50",
                        "exchange": "NSE",
                        "last": macro.nifty50,
                        "change": 158.0,
                        "change_pct": macro.nifty50_change_pct,
                        "open": 24710.0,
                        "high": 24860.0,
                        "low": 24680.0,
                        "advances": 32,
                        "declines": 18,
                        "source": "demo",
                        "verify_url": "https://www.nseindia.com/market-data/live-market-indices",
                    },
                    self._build_sensex_entry(),
                ],
                "freshness": [
                    {"label": "Market Data", "source": "demo", "as_of": macro.as_of, "ok": False},
                ],
            }

        nse_ms = nse_client.get_market_snapshot()
        indices = list(nse_ms.get("indices", []))
        sensex = self._build_sensex_entry()
        if sensex:
            # Place SENSEX right next to NIFTY 50
            insert_at = 1 if (indices and indices[0]["name"] == "NIFTY 50") else 0
            indices.insert(insert_at, sensex)
        if nse_ms.get("gift_nifty") is not None:
            indices.append(
                {
                    "name": "GIFT NIFTY",
                    "exchange": "NSE IX",
                    "last": nse_ms.get("gift_nifty"),
                    "change": nse_ms.get("gift_nifty_change"),
                    "change_pct": nse_ms.get("gift_nifty_change_pct"),
                    "open": None,
                    "high": None,
                    "low": None,
                    "advances": None,
                    "declines": None,
                    "source": "NSE",
                    "verify_url": "https://www.nseindia.com/",
                }
            )

        # Derive freshness stamps straight from the actual returned cards
        latest_price_dates = sorted(
            {c.price_series[-1]["date"] for c in cards if c.price_series}
        )
        screener_count = sum(1 for c in cards if "screener" in (c.fundamentals.source or ""))
        latest_candle = latest_price_dates[-1] if latest_price_dates else "unavailable"
        return {
            "status": nse_ms.get("market_status") or "UNKNOWN",
            "status_message": nse_ms.get("market_status_message") or "",
            "trade_date": nse_ms.get("market_trade_date") or macro.as_of,
            "fetched_at_ist": fetched_ist,
            "indices": indices,
            "freshness": [
                {
                    "label": "NSE Indices & Status",
                    "source": "nseindia.com",
                    "as_of": nse_ms.get("market_trade_date") or "unavailable",
                    "ok": bool(nse_ms.get("indices")),
                },
                {
                    "label": "NSE FII / DII Flow",
                    "source": "nseindia.com",
                    "as_of": macro.fii_date or "unavailable",
                    "ok": macro.fii_net_cr is not None,
                },
                {
                    "label": "Stock Candles (OHLCV)",
                    "source": "yfinance (.NS/.BO)",
                    "as_of": latest_candle,
                    "ok": bool(latest_price_dates),
                },
                {
                    "label": "Fundamentals",
                    "source": "screener.in",
                    "as_of": f"{screener_count}/{len(cards)} live",
                    "ok": screener_count > 0,
                },
            ],
        }

    def get_broker_status(self) -> Dict[str, Any]:
        return {
            "active": self.config.active_broker,
            "data_mode": self.config.data_mode,
            "read_only_enforced": True,
            "adapters": [
                {
                    "id": "csv",
                    "name": "Manual CSV Portfolio",
                    "status": "ACTIVE" if isinstance(self.broker, CsvReadOnlyBroker) else "READY",
                    "read_only": True,
                    "notes": f"Reads {self.config.portfolio_csv_path.name}. Upload or edit CSV anytime.",
                },
                {
                    "id": "fyers",
                    "name": "Fyers v3 (Read-Only)",
                    "status": "CONNECTED" if FyersReadOnlyBroker().is_connected else "NOT_CONNECTED",
                    "read_only": True,
                    "notes": "Free live quotes, historical OHLCV & holdings. Add FYERS_APP_ID / FYERS_ACCESS_TOKEN later.",
                },
                {
                    "id": "zerodha",
                    "name": "Zerodha Kite (Read-Only)",
                    "status": "CONNECTED" if ZerodhaReadOnlyBroker().is_connected else "NOT_CONNECTED",
                    "read_only": True,
                    "notes": "Holdings, positions, funds & history. Add KITE_API_KEY / KITE_ACCESS_TOKEN later.",
                },
            ],
        }
