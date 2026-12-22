"""Core domain models shared across data, analysis, backtesting, API, and CLI."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class Candle:
    date: str  # YYYY-MM-DD (or ISO timestamp for intraday)
    open: float
    high: float
    low: float
    close: float
    volume: float
    delivery_pct: Optional[float] = None


@dataclass(frozen=True)
class Quote:
    symbol: str
    exchange: str
    ltp: float
    open: float
    high: float
    low: float
    prev_close: float
    volume: float
    change: float
    change_pct: float
    source: str = "demo"
    timestamp: str = ""


@dataclass(frozen=True)
class Holding:
    symbol: str
    exchange: str
    sector: str
    quantity: int
    avg_price: float
    ltp: float = 0.0
    source: str = "csv"

    @property
    def invested(self) -> float:
        return self.avg_price * self.quantity

    @property
    def market_value(self) -> float:
        return self.ltp * self.quantity

    @property
    def pnl(self) -> float:
        return (self.ltp - self.avg_price) * self.quantity

    @property
    def pnl_pct(self) -> float:
        return ((self.ltp - self.avg_price) / self.avg_price * 100.0) if self.avg_price > 0 else 0.0


@dataclass(frozen=True)
class Funds:
    available_cash: float
    total_capital: float
    invested_value: float
    source: str = "csv"


@dataclass(frozen=True)
class SupportResistanceZone:
    kind: str  # SUPPORT | RESISTANCE
    price: float
    low: float
    high: float
    touches: int
    strength: str  # WEAK | MODERATE | STRONG


@dataclass(frozen=True)
class PatternSignal:
    name: str
    category: str  # CLASSICAL | CANDLESTICK | STRUCTURE
    direction: str  # BULLISH | BEARISH | NEUTRAL
    confidence: int  # 0..100
    confirmed: bool
    trigger_price: float
    invalidation_price: float
    target_price: float
    detected_on: str
    description: str


@dataclass(frozen=True)
class TechnicalSummary:
    symbol: str
    ltp: float
    trend_daily: str  # UPTREND | DOWNTREND | RANGE
    trend_weekly: str  # UPTREND | DOWNTREND | RANGE
    score: float  # -100..+100
    ema20: Optional[float]
    ema50: Optional[float]
    sma200: Optional[float]
    rsi14: Optional[float]
    macd: Optional[float]
    macd_signal: Optional[float]
    macd_hist: Optional[float]
    adx14: Optional[float]
    atr14: Optional[float]
    bb_upper: Optional[float]
    bb_middle: Optional[float]
    bb_lower: Optional[float]
    relative_volume: Optional[float]
    dist_52w_high_pct: Optional[float]
    rsi_divergence: str  # BULLISH | BEARISH | NONE
    zones: List[SupportResistanceZone] = field(default_factory=list)
    patterns: List[PatternSignal] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class FundamentalMetrics:
    symbol: str
    template: str = "NON_FINANCIAL"  # NON_FINANCIAL | BANK_NBFC
    as_of_date: str = ""
    source: str = "demo"
    # Common
    roe_pct: Optional[float] = None
    revenue_growth_3y_pct: Optional[float] = None
    eps_growth_3y_pct: Optional[float] = None
    latest_qtr_yoy_profit_pct: Optional[float] = None
    promoter_holding_pct: Optional[float] = None
    promoter_change_qoq_pct: Optional[float] = None
    promoter_pledge_pct: Optional[float] = None
    pe_ratio: Optional[float] = None
    pe_5y_median: Optional[float] = None
    pb_ratio: Optional[float] = None
    pb_5y_median: Optional[float] = None
    valuation_percentile_5y: Optional[float] = None
    dividend_yield_pct: Optional[float] = None
    # Non-financial
    roce_pct: Optional[float] = None
    opm_pct: Optional[float] = None
    opm_trend: Optional[str] = None  # EXPANDING | STABLE | COMPRESSING
    ocf_to_pat: Optional[float] = None
    debt_to_equity: Optional[float] = None
    interest_coverage: Optional[float] = None
    ev_ebitda: Optional[float] = None
    ev_ebitda_5y_median: Optional[float] = None
    fcf_positive_years_of_5: Optional[int] = None
    # Bank / NBFC
    roa_pct: Optional[float] = None
    nim_pct: Optional[float] = None
    gnpa_pct: Optional[float] = None
    nnpa_pct: Optional[float] = None
    casa_pct: Optional[float] = None
    car_pct: Optional[float] = None
    cost_of_equity_pct: float = 12.5
    retention_ratio: float = 0.78
    # Events
    days_to_earnings: Optional[int] = None


@dataclass(frozen=True)
class FundamentalScore:
    symbol: str
    template: str
    score: float  # Strictly -100..+100
    quality_grade: str  # A | B | C | D
    valuation_status: str  # ATTRACTIVE | FAIR | EXPENSIVE | UNKNOWN
    justified_pbv: Optional[float] = None
    red_flags: List[str] = field(default_factory=list)
    strengths: List[str] = field(default_factory=list)
    metrics_breakdown: List[Dict[str, Any]] = field(default_factory=list)
    source: str = "demo"


@dataclass(frozen=True)
class NewsItem:
    title: str
    source: str
    scope: str  # INDIA_LOCAL | GLOBAL | CORPORATE_FILING
    published: str
    url: str
    sentiment_score: float  # -100..+100
    summary: str = ""
    symbol: Optional[str] = None


@dataclass(frozen=True)
class MacroSnapshot:
    as_of: str
    nifty50: Optional[float] = None
    nifty50_change_pct: Optional[float] = None
    india_vix: Optional[float] = None
    usdinr: Optional[float] = None
    usdinr_change_pct: Optional[float] = None
    brent_crude: Optional[float] = None
    brent_change_pct: Optional[float] = None
    gold_usd: Optional[float] = None
    gold_change_pct: Optional[float] = None
    us10y_yield: Optional[float] = None
    us10y_change_bps: Optional[float] = None
    dxy: Optional[float] = None
    dxy_change_pct: Optional[float] = None
    fii_net_cr: Optional[float] = None
    dii_net_cr: Optional[float] = None
    fii_date: Optional[str] = None
    fii_streak_days: int = 0
    gift_nifty: Optional[float] = None
    gift_nifty_change_pct: Optional[float] = None
    nifty_advances: Optional[int] = None
    nifty_declines: Optional[int] = None
    market_status: Optional[str] = None
    market_status_message: Optional[str] = None
    regime: str = "NEUTRAL"  # RISK_ON | NEUTRAL | CAUTIOUS | RISK_OFF
    source: str = "demo"


@dataclass(frozen=True)
class BacktestTrade:
    entry_date: str
    exit_date: str
    entry_price: float
    exit_price: float
    quantity: int
    gross_pnl: float
    total_costs: float
    net_pnl: float
    return_pct: float
    exit_reason: str
    hold_days: int


@dataclass(frozen=True)
class BacktestStats:
    symbol: str
    strategy_name: str
    total_trades: int
    win_rate_pct: float
    net_return_pct: float
    buy_hold_return_pct: float
    cagr_pct: float
    max_drawdown_pct: float
    sharpe_ratio: float
    profit_factor: float
    expectancy_pct: float
    avg_hold_days: float
    total_costs_paid: float
    walk_forward_oos_return_pct: Optional[float]
    walk_forward_oos_win_rate_pct: Optional[float]
    edge_verified: bool
    equity_curve: List[Dict[str, Any]] = field(default_factory=list)
    trades: List[BacktestTrade] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class GateResult:
    gate: str
    status: str  # PASS | WARN | FAIL
    score: float  # -100..+100
    summary: str
    details: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class SizingPlan:
    action: str  # BUY | ADD | HOLD | TRIM | SELL | WAIT | AVOID
    suggested_qty: int
    order_value: float
    allocation_pct_after: float
    sector_pct_after: float
    max_rupee_risk: float
    risk_pct_of_capital: float
    vix_multiplier: float
    entry_low: float
    entry_high: float
    stop_loss: float
    target_1: float
    target_2: float
    reward_risk_ratio: float
    current_qty: int
    current_avg_price: float
    current_pnl_pct: float
    reasons: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class AdviceCard:
    symbol: str
    exchange: str
    name: str
    sector: str
    template: str
    as_of: str
    data_source: str
    ltp: float
    day_change_pct: float
    action: str  # BUY | ADD | HOLD | TRIM | SELL | WAIT | AVOID
    confidence: int  # 0..100
    composite_score: float  # -100..+100
    timing_window: str
    headline: str
    rationale: List[str]
    gates: List[GateResult]
    sizing: SizingPlan
    technical: TechnicalSummary
    fundamentals: FundamentalScore
    backtest: BacktestStats
    news: List[NewsItem]
    price_series: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
