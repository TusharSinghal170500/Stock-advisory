"""Thread-safe SQLite store with WAL mode and properly keyed historical tables."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.models import AdviceCard, Candle, FundamentalMetrics, NewsItem


class AdvisoryStore:
    """Stores incremental OHLCV, point-in-time fundamentals, FII/DII, news, and journal."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS ohlcv_cache (
                    symbol TEXT NOT NULL,
                    exchange TEXT NOT NULL,
                    interval TEXT NOT NULL,
                    date TEXT NOT NULL,
                    open REAL NOT NULL,
                    high REAL NOT NULL,
                    low REAL NOT NULL,
                    close REAL NOT NULL,
                    volume REAL NOT NULL,
                    delivery_pct REAL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (symbol, exchange, interval, date)
                );

                CREATE TABLE IF NOT EXISTS fundamentals_snapshots (
                    symbol TEXT NOT NULL,
                    as_of_date TEXT NOT NULL,
                    template TEXT NOT NULL,
                    source TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY (symbol, as_of_date)
                );

                CREATE TABLE IF NOT EXISTS fii_dii_history (
                    date TEXT PRIMARY KEY,
                    fii_net_cr REAL NOT NULL,
                    dii_net_cr REAL NOT NULL,
                    source TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS news_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    source TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    published TEXT NOT NULL,
                    url TEXT NOT NULL,
                    sentiment_score REAL NOT NULL,
                    symbol TEXT,
                    logged_at TEXT NOT NULL,
                    UNIQUE(title, published, source)
                );

                CREATE TABLE IF NOT EXISTS advice_journal (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    exchange TEXT NOT NULL,
                    action TEXT NOT NULL,
                    ltp REAL NOT NULL,
                    suggested_qty INTEGER NOT NULL,
                    entry_low REAL NOT NULL,
                    entry_high REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    target_1 REAL NOT NULL,
                    target_2 REAL NOT NULL,
                    confidence INTEGER NOT NULL,
                    composite_score REAL NOT NULL,
                    data_source TEXT NOT NULL,
                    headline TEXT NOT NULL,
                    outcome TEXT,
                    outcome_price REAL,
                    outcome_pnl_pct REAL,
                    outcome_notes TEXT
                );
                """
            )

    def upsert_ohlcv(
        self,
        symbol: str,
        exchange: str,
        interval: str,
        candles: List[Candle],
    ) -> int:
        if not candles:
            return 0
        now = datetime.now(timezone.utc).isoformat()
        rows = [
            (
                symbol.upper(),
                exchange.upper(),
                interval.lower(),
                c.date,
                c.open,
                c.high,
                c.low,
                c.close,
                c.volume,
                c.delivery_pct,
                now,
            )
            for c in candles
        ]
        with self._lock, self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO ohlcv_cache
                    (symbol, exchange, interval, date, open, high, low, close, volume, delivery_pct, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(symbol, exchange, interval, date) DO UPDATE SET
                    open=excluded.open,
                    high=excluded.high,
                    low=excluded.low,
                    close=excluded.close,
                    volume=excluded.volume,
                    delivery_pct=COALESCE(excluded.delivery_pct, ohlcv_cache.delivery_pct),
                    updated_at=excluded.updated_at
                """,
                rows,
            )
        return len(rows)

    def get_ohlcv(
        self,
        symbol: str,
        exchange: str = "NSE",
        interval: str = "1d",
        limit: int = 500,
    ) -> List[Candle]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT date, open, high, low, close, volume, delivery_pct
                FROM ohlcv_cache
                WHERE symbol = ? AND exchange = ? AND interval = ?
                ORDER BY date DESC
                LIMIT ?
                """,
                (symbol.upper(), exchange.upper(), interval.lower(), limit),
            ).fetchall()
        rows = list(reversed(rows))
        return [
            Candle(
                date=r["date"],
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=float(r["volume"]),
                delivery_pct=float(r["delivery_pct"]) if r["delivery_pct"] is not None else None,
            )
            for r in rows
        ]

    def save_fundamentals(self, metrics: FundamentalMetrics) -> None:
        as_of = metrics.as_of_date or datetime.now(timezone.utc).date().isoformat()
        payload = json.dumps(metrics.__dict__)
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO fundamentals_snapshots (symbol, as_of_date, template, source, payload_json)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(symbol, as_of_date) DO UPDATE SET
                    template=excluded.template,
                    source=excluded.source,
                    payload_json=excluded.payload_json
                """,
                (metrics.symbol.upper(), as_of, metrics.template, metrics.source, payload),
            )

    def get_latest_fundamentals(
        self,
        symbol: str,
        max_age_date: Optional[str] = None,
        exclude_sources: Tuple[str, ...] = ("demo", "unavailable"),
    ) -> Optional[FundamentalMetrics]:
        """Load the most recent cached FundamentalMetrics snapshot (optionally >= max_age_date)."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT as_of_date, source, payload_json
                FROM fundamentals_snapshots
                WHERE symbol = ?
                ORDER BY as_of_date DESC
                LIMIT 1
                """,
                (symbol.upper(),),
            ).fetchone()
        if not row:
            return None
        if row["source"] in exclude_sources:
            return None
        if max_age_date and row["as_of_date"] < max_age_date:
            return None
        try:
            data = json.loads(row["payload_json"])
            return FundamentalMetrics(**data)
        except Exception:
            return None

    def upsert_fii_dii(self, iso_date: str, fii_net_cr: float, dii_net_cr: float, source: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO fii_dii_history (date, fii_net_cr, dii_net_cr, source, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(date) DO UPDATE SET
                    fii_net_cr=excluded.fii_net_cr,
                    dii_net_cr=excluded.dii_net_cr,
                    source=excluded.source,
                    updated_at=excluded.updated_at
                """,
                (iso_date, fii_net_cr, dii_net_cr, source, now),
            )

    def get_fii_dii_history(self, days: int = 10) -> List[Dict[str, Any]]:
        """Always sorted strictly chronologically by ISO YYYY-MM-DD (newest first)."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT date, fii_net_cr, dii_net_cr, source
                FROM fii_dii_history
                ORDER BY date DESC
                LIMIT ?
                """,
                (days,),
            ).fetchall()
        return [dict(r) for r in rows]

    def log_news(self, items: List[NewsItem]) -> None:
        if not items:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO news_log
                    (title, source, scope, published, url, sentiment_score, symbol, logged_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        i.title,
                        i.source,
                        i.scope,
                        i.published,
                        i.url,
                        i.sentiment_score,
                        i.symbol,
                        now,
                    )
                    for i in items
                ],
            )

    def log_advice(self, card: AdviceCard) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO advice_journal (
                    created_at, symbol, exchange, action, ltp, suggested_qty,
                    entry_low, entry_high, stop_loss, target_1, target_2,
                    confidence, composite_score, data_source, headline
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    card.symbol,
                    card.exchange,
                    card.action,
                    card.ltp,
                    card.sizing.suggested_qty,
                    card.sizing.entry_low,
                    card.sizing.entry_high,
                    card.sizing.stop_loss,
                    card.sizing.target_1,
                    card.sizing.target_2,
                    card.confidence,
                    card.composite_score,
                    card.data_source,
                    card.headline,
                ),
            )
            return int(cur.lastrowid)

    def list_journal(self, limit: int = 50, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if symbol:
                rows = conn.execute(
                    "SELECT * FROM advice_journal WHERE symbol = ? ORDER BY id DESC LIMIT ?",
                    (symbol.upper(), limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM advice_journal ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(r) for r in rows]

    def record_outcome(
        self,
        entry_id: int,
        outcome: str,
        outcome_price: float,
        notes: str = "",
    ) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT ltp, action FROM advice_journal WHERE id = ?", (entry_id,)
            ).fetchone()
            if not row:
                return False
            base = float(row["ltp"])
            pct = ((outcome_price - base) / base * 100.0) if base > 0 else 0.0
            if row["action"] in ("SELL", "TRIM"):
                pct = -pct
            conn.execute(
                """
                UPDATE advice_journal
                SET outcome = ?, outcome_price = ?, outcome_pnl_pct = ?, outcome_notes = ?
                WHERE id = ?
                """,
                (outcome.upper(), outcome_price, round(pct, 2), notes, entry_id),
            )
            return True
