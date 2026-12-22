"""
Read-only Fyers v3 broker adapter scaffold (connect later).

When wiring up:
  1. Install: pip install fyers-apiv3
  2. Set FYERS_APP_ID and FYERS_SECRET_KEY in .env (or OS keychain)
  3. Complete OAuth2 with a random per-session `state` CSRF nonce
  4. Implement ONLY read endpoints (funds, holdings, quotes, history — date_format="0" for epoch!)
  5. Never add order-placement methods.
"""

from __future__ import annotations

import os
from typing import Dict, List

from backend.brokers.base import ReadOnlyBroker
from backend.models import Candle, Funds, Holding, Quote


class FyersReadOnlyBroker(ReadOnlyBroker):
    """Scaffold for Fyers v3 read-only integration (no order execution)."""

    def __init__(self, app_id: str | None = None, access_token: str | None = None) -> None:
        self.app_id = app_id or os.environ.get("FYERS_APP_ID", "")
        self.access_token = access_token or os.environ.get("FYERS_ACCESS_TOKEN", "")

    @property
    def name(self) -> str:
        return "Fyers v3 (Read-Only)"

    @property
    def is_connected(self) -> bool:
        return bool(self.app_id and self.access_token)

    def get_funds(self) -> Funds:
        raise NotImplementedError("Fyers read-only adapter not connected yet.")

    def get_holdings(self) -> List[Holding]:
        raise NotImplementedError("Fyers read-only adapter not connected yet.")

    def get_quotes(self, symbols: List[str], exchange: str = "NSE") -> Dict[str, Quote]:
        raise NotImplementedError("Fyers read-only adapter not connected yet.")

    def get_historical_ohlcv(
        self,
        symbol: str,
        exchange: str = "NSE",
        days: int = 365,
        interval: str = "1d",
    ) -> List[Candle]:
        raise NotImplementedError("Fyers read-only adapter not connected yet.")
