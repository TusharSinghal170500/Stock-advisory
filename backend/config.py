"""Typed configuration loader for india-advisory-desk (stdlib JSON + env)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"
DATA_DIR = ROOT_DIR / "data"


@dataclass(frozen=True)
class WatchlistItem:
    symbol: str
    exchange: str = "NSE"
    name: str = ""
    sector: str = "General"
    template: str = "NON_FINANCIAL"  # NON_FINANCIAL | BANK_NBFC
    horizon: str = "swing"  # swing | positional | long_term
    conviction: str = "medium"  # low | medium | high
    notes: str = ""


@dataclass(frozen=True)
class IndianCostSchedule:
    """Realistic Indian equity delivery cost assumptions (all in percent)."""

    brokerage_pct: float = 0.0
    stt_delivery_buy_pct: float = 0.1
    stt_delivery_sell_pct: float = 0.1
    exchange_txn_pct: float = 0.00297
    sebi_turnover_pct: float = 0.0001
    gst_on_charges_pct: float = 18.0
    stamp_duty_buy_pct: float = 0.015
    slippage_pct_per_side: float = 0.05

    def side_cost_pct(self, is_buy: bool) -> float:
        """Total effective one-side friction as % of trade value."""
        brokerage = self.brokerage_pct
        exch = self.exchange_txn_pct
        sebi = self.sebi_turnover_pct
        gst = (brokerage + exch + sebi) * (self.gst_on_charges_pct / 100.0)
        stt = self.stt_delivery_buy_pct if is_buy else self.stt_delivery_sell_pct
        stamp = self.stamp_duty_buy_pct if is_buy else 0.0
        return brokerage + exch + sebi + gst + stt + stamp + self.slippage_pct_per_side


@dataclass(frozen=True)
class RiskConfig:
    total_capital: float = 500_000.0
    available_cash: float = 185_000.0
    max_risk_per_trade_pct: float = 1.5
    max_single_stock_pct: float = 20.0
    max_sector_pct: float = 35.0
    min_reward_risk_ratio: float = 2.0
    atr_stop_multiplier: float = 2.0
    target1_r_multiple: float = 2.0
    target2_r_multiple: float = 3.5
    earnings_blackout_days: int = 3
    min_fundamental_score: float = 15.0
    max_pledge_pct: float = 15.0
    max_valuation_percentile: float = 90.0
    min_backtest_trades: int = 5
    vix_normal: float = 1.0
    vix_elevated: float = 0.85
    vix_high: float = 0.65
    vix_extreme: float = 0.50
    costs: IndianCostSchedule = field(default_factory=IndianCostSchedule)

    def vix_scale(self, vix: float | None) -> float:
        if vix is None or vix <= 0:
            return self.vix_normal
        if vix < 15.0:
            return self.vix_normal
        if vix < 20.0:
            return self.vix_elevated
        if vix < 25.0:
            return self.vix_high
        return self.vix_extreme


@dataclass
class AppConfig:
    data_mode: str = "demo"
    active_broker: str = "csv"
    db_path: Path = DATA_DIR / "advisory.db"
    watchlist_path: Path = CONFIG_DIR / "watchlist.json"
    risk_path: Path = CONFIG_DIR / "risk.json"
    portfolio_csv_path: Path = CONFIG_DIR / "portfolio.csv"
    watchlist: List[WatchlistItem] = field(default_factory=list)
    risk: RiskConfig = field(default_factory=RiskConfig)


def load_watchlist(path: Path) -> List[WatchlistItem]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("watchlist", []) if isinstance(raw, dict) else raw
    result: List[WatchlistItem] = []
    for entry in items:
        symbol = str(entry.get("symbol", "")).strip().upper()
        if not symbol:
            continue
        result.append(
            WatchlistItem(
                symbol=symbol,
                exchange=str(entry.get("exchange", "NSE")).strip().upper(),
                name=str(entry.get("name", symbol)).strip(),
                sector=str(entry.get("sector", "General")).strip(),
                template=str(entry.get("template", "NON_FINANCIAL")).strip().upper(),
                horizon=str(entry.get("horizon", "swing")).strip().lower(),
                conviction=str(entry.get("conviction", "medium")).strip().lower(),
                notes=str(entry.get("notes", "")).strip(),
            )
        )
    return result


def save_watchlist(path: Path, items: List[WatchlistItem]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "watchlist": [
            {
                "symbol": i.symbol,
                "exchange": i.exchange,
                "name": i.name,
                "sector": i.sector,
                "template": i.template,
                "horizon": i.horizon,
                "conviction": i.conviction,
                "notes": i.notes,
            }
            for i in items
        ]
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def load_risk_config(path: Path) -> RiskConfig:
    if not path.exists():
        return RiskConfig()
    data: Dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    vix = data.get("vix_scaling", {})
    cost_raw = data.get("india_costs", {})
    costs = IndianCostSchedule(
        brokerage_pct=float(cost_raw.get("brokerage_pct", 0.0)),
        stt_delivery_buy_pct=float(cost_raw.get("stt_delivery_buy_pct", 0.1)),
        stt_delivery_sell_pct=float(cost_raw.get("stt_delivery_sell_pct", 0.1)),
        exchange_txn_pct=float(cost_raw.get("exchange_txn_pct", 0.00297)),
        sebi_turnover_pct=float(cost_raw.get("sebi_turnover_pct", 0.0001)),
        gst_on_charges_pct=float(cost_raw.get("gst_on_charges_pct", 18.0)),
        stamp_duty_buy_pct=float(cost_raw.get("stamp_duty_buy_pct", 0.015)),
        slippage_pct_per_side=float(cost_raw.get("slippage_pct_per_side", 0.05)),
    )
    return RiskConfig(
        total_capital=float(data.get("total_capital", 500_000.0)),
        available_cash=float(data.get("available_cash", 185_000.0)),
        max_risk_per_trade_pct=float(data.get("max_risk_per_trade_pct", 1.5)),
        max_single_stock_pct=float(data.get("max_single_stock_pct", 20.0)),
        max_sector_pct=float(data.get("max_sector_pct", 35.0)),
        min_reward_risk_ratio=float(data.get("min_reward_risk_ratio", 2.0)),
        atr_stop_multiplier=float(data.get("atr_stop_multiplier", 2.0)),
        target1_r_multiple=float(data.get("target1_r_multiple", 2.0)),
        target2_r_multiple=float(data.get("target2_r_multiple", 3.5)),
        earnings_blackout_days=int(data.get("earnings_blackout_days", 3)),
        min_fundamental_score=float(data.get("min_fundamental_score", 15.0)),
        max_pledge_pct=float(data.get("max_pledge_pct", 15.0)),
        max_valuation_percentile=float(data.get("max_valuation_percentile", 90.0)),
        min_backtest_trades=int(data.get("min_backtest_trades", 5)),
        vix_normal=float(vix.get("normal_below_15", 1.0)),
        vix_elevated=float(vix.get("elevated_15_to_20", 0.85)),
        vix_high=float(vix.get("high_20_to_25", 0.65)),
        vix_extreme=float(vix.get("extreme_above_25", 0.50)),
        costs=costs,
    )


def _load_dotenv_file(env_path: Path) -> None:
    """Minimal stdlib .env loader (never overrides explicit environment variables)."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        # Strip inline comment for unquoted values
        if value and value[0] not in ("'", '"') and " #" in value:
            value = value.split(" #", 1)[0].strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def load_config() -> AppConfig:
    _load_dotenv_file(ROOT_DIR / ".env")
    watchlist_path = Path(os.environ.get("WATCHLIST_PATH", CONFIG_DIR / "watchlist.json"))
    risk_path = Path(os.environ.get("RISK_CONFIG_PATH", CONFIG_DIR / "risk.json"))
    portfolio_csv_path = Path(os.environ.get("PORTFOLIO_CSV_PATH", CONFIG_DIR / "portfolio.csv"))
    db_path = Path(os.environ.get("ADVISORY_DB_PATH", DATA_DIR / "advisory.db"))
    return AppConfig(
        data_mode=os.environ.get("DATA_MODE", "demo").strip().lower(),
        active_broker=os.environ.get("ACTIVE_BROKER", "csv").strip().lower(),
        db_path=db_path,
        watchlist_path=watchlist_path,
        risk_path=risk_path,
        portfolio_csv_path=portfolio_csv_path,
        watchlist=load_watchlist(watchlist_path),
        risk=load_risk_config(risk_path),
    )
