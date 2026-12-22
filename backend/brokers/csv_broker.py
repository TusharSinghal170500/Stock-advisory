"""Manual CSV/JSON read-only portfolio adapter (used before connecting a live broker)."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Dict, List, Optional

from backend.brokers.base import ReadOnlyBroker
from backend.models import Candle, Funds, Holding, Quote


class CsvReadOnlyBroker(ReadOnlyBroker):
    """Loads holdings from a local CSV file. Strictly read-only."""

    def __init__(
        self,
        csv_path: Path,
        available_cash: float = 0.0,
        total_capital: float = 0.0,
    ) -> None:
        self.csv_path = Path(csv_path)
        self._available_cash = available_cash
        self._total_capital = total_capital

    @property
    def name(self) -> str:
        return "Manual CSV (Read-Only)"

    @property
    def is_connected(self) -> bool:
        return self.csv_path.exists()

    def load_raw_holdings(self) -> List[Holding]:
        if not self.csv_path.exists():
            return []
        text = self.csv_path.read_text(encoding="utf-8")
        return self._parse_csv_text(text)

    @staticmethod
    def _parse_csv_text(text: str) -> List[Holding]:
        reader = csv.DictReader(io.StringIO(text.strip()))
        holdings: List[Holding] = []
        for row in reader:
            sym = (row.get("symbol") or row.get("Symbol") or "").strip().upper()
            if not sym:
                continue
            qty_raw = row.get("quantity") or row.get("qty") or row.get("Qty") or "0"
            avg_raw = row.get("avg_price") or row.get("avg") or row.get("Average Price") or "0"
            sector = (row.get("sector") or row.get("Sector") or "General").strip()
            exchange = (row.get("exchange") or row.get("Exchange") or "NSE").strip().upper()
            try:
                qty = int(float(qty_raw))
                avg = float(avg_raw)
            except ValueError:
                continue
            if qty <= 0:
                continue
            holdings.append(
                Holding(
                    symbol=sym,
                    exchange=exchange,
                    sector=sector,
                    quantity=qty,
                    avg_price=avg,
                    ltp=avg,
                    source="csv",
                )
            )
        return holdings

    def replace_csv(self, text: str) -> List[Holding]:
        """Validate and atomically update the local manual portfolio CSV."""
        parsed = self._parse_csv_text(text)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["symbol", "exchange", "sector", "quantity", "avg_price"])
        for h in parsed:
            writer.writerow([h.symbol, h.exchange, h.sector, h.quantity, f"{h.avg_price:.2f}"])
        tmp = self.csv_path.with_suffix(".csv.tmp")
        tmp.write_text(out.getvalue(), encoding="utf-8")
        tmp.replace(self.csv_path)
        return parsed

    def get_funds(self) -> Funds:
        holdings = self.load_raw_holdings()
        invested = sum(h.invested for h in holdings)
        total = self._total_capital if self._total_capital > 0 else invested + self._available_cash
        return Funds(
            available_cash=self._available_cash,
            total_capital=total,
            invested_value=invested,
            source="csv",
        )

    def get_holdings(self) -> List[Holding]:
        return self.load_raw_holdings()

    def get_quotes(self, symbols: List[str], exchange: str = "NSE") -> Dict[str, Quote]:
        # Manual CSV has no live quotes; market_data layer falls back to yfinance / demo fixtures.
        return {}

    def get_historical_ohlcv(
        self,
        symbol: str,
        exchange: str = "NSE",
        days: int = 365,
        interval: str = "1d",
    ) -> List[Candle]:
        return []


def enrich_holdings_with_quotes(
    holdings: List[Holding],
    quotes: Dict[str, Quote],
    sector_map: Optional[Dict[str, str]] = None,
) -> List[Holding]:
    enriched: List[Holding] = []
    for h in holdings:
        q = quotes.get(h.symbol.upper())
        ltp = q.ltp if q and q.ltp > 0 else h.ltp
        sector = (sector_map or {}).get(h.symbol.upper(), h.sector)
        enriched.append(
            Holding(
                symbol=h.symbol,
                exchange=h.exchange,
                sector=sector,
                quantity=h.quantity,
                avg_price=h.avg_price,
                ltp=ltp,
                source=h.source,
            )
        )
    return enriched
