"""
Read-only Zerodha Kite Connect adapter scaffold (connect later).

When wiring up:
  1. Install: pip install kiteconnect
  2. Set KITE_API_KEY and KITE_API_SECRET in .env (or OS keychain)
  3. Request READ-ONLY permissions where supported; cache NFO/NSE instruments dump daily
  4. Implement ONLY funds, holdings, quotes, historical_data
  5. Never add order-placement methods.
"""

from __future__ import annotations

import os
from typing import Dict, List

from backend.brokers.base import ReadOnlyBroker
from backend.models import Candle, Funds, Holding, Quote


class ZerodhaReadOnlyBroker(ReadOnlyBroker):
    """Scaffold for Zerodha Kite Connect read-only integration (no order execution)."""

    def __init__(self, api_key: str | None = None, access_token: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("KITE_API_KEY", "")
        self.access_token = access_token or os.environ.get("KITE_ACCESS_TOKEN", "")

    @property
    def name(self) -> str:
        return "Zerodha Kite (Read-Only)"

    @property
    def is_connected(self) -> bool:
        return bool(self.api_key and self.access_token)

    def get_funds(self) -> Funds:
        raise NotImplementedError("Zerodha read-only adapter not connected yet.")

    def get_holdings(self) -> List[Holding]:
        raise NotImplementedError("Zerodha read-only adapter not connected yet.")

    def get_quotes(self, symbols: List[str], exchange: str = "NSE") -> Dict[str, Quote]:
        raise NotImplementedError("Zerodha read-only adapter not connected yet.")

    def get_historical_ohlcv(
        self,
        symbol: str,
        exchange: str = "NSE",
        days: int = 365,
        interval: str = "1d",
    ) -> List[Candle]:
        raise NotImplementedError("Zerodha read-only adapter not connected yet.")
