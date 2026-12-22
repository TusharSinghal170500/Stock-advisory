"""
Strictly READ-ONLY broker interface.

Architectural safety invariant:
  No class in this package may ever expose order-placement, modification,
  or cancellation methods (`place_order`, `modify_order`, `cancel_order`, etc.).
  Automated tests enforce this invariant.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List

from backend.models import Candle, Funds, Holding, Quote


class ReadOnlyBroker(ABC):
    """Read-only contract for portfolio analysis and market data retrieval."""

    is_read_only: bool = True

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable adapter name."""

    @property
    @abstractmethod
    def is_connected(self) -> bool:
        """True when credentials/data source are ready for reads."""

    @abstractmethod
    def get_funds(self) -> Funds:
        """Fetch available cash and total capital summary."""

    @abstractmethod
    def get_holdings(self) -> List[Holding]:
        """Fetch current equity delivery holdings."""

    @abstractmethod
    def get_quotes(self, symbols: List[str], exchange: str = "NSE") -> Dict[str, Quote]:
        """Fetch latest quotes keyed by uppercase ticker symbol."""

    @abstractmethod
    def get_historical_ohlcv(
        self,
        symbol: str,
        exchange: str = "NSE",
        days: int = 365,
        interval: str = "1d",
    ) -> List[Candle]:
        """Fetch historical OHLCV candles ordered oldest -> newest."""
