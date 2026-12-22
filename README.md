# India Advisory Desk (Read-Only)

A clean, **strictly read-only** Indian stock market advisory framework powered by live **NSE**, **BSE (`^BSESN`)**, **Screener.in**, **`yfinance`**, and **Indian financial RSS feeds** — with a modern **React + Vite + Tailwind** dashboard.

## Highlights
- **Strictly Read-Only by Design**: Zero `place_order`, `modify_order`, or `cancel_order` methods exist anywhere (enforced by automated unit test).
- **Live Indian Market Pulse (NSE & BSE)**: Real-time/EOD movements for `NIFTY 50`, `SENSEX (BSE)`, `NIFTY BANK`, `NIFTY MIDCAP 100`, `NIFTY IT`, `NIFTY PHARMA`, `INDIA VIX`, and `GIFT NIFTY`, with day-range bars, advance/decline breadth, official exchange timestamps, data freshness pills, and 1-click cross-check links to NSE/BSE/Screener.
- **Live NSE Institutional Feed (`backend/data/nse.py`)**: FII/DII daily cash flows (persisted chronologically in SQLite), Bulk & Block deals, date-filtered corporate filings (PDF links), and upcoming Financial Results dates (`days_to_earnings` for earnings blackout).
- **Live Screener.in Fundamentals (`backend/data/screener.py`)**: ROCE, ROE, OPM % & trend, OCF/PAT, D/E, Interest Coverage, 3Y sales/EPS CAGR, FCF positive years (of 5), Promoter holding & QoQ change, Bank ROA & standalone Gross/Net NPA %, and 5-year P/E median & valuation percentile — merged cleanly with `yfinance` gap-fill and same-day SQLite snapshots.
- **Chart Patterns & Technicals (`backend/analysis/`)**: Exact Wilder RSI/ATR/ADX, EMA 20/50, SMA 200, MACD, Bollinger Bands, relative volume, RSI divergence, ISO weekly + daily structure, clustered S/R zones, Double Bottom/Top, Ascending/Descending Triangle, Bull Flag, and S/R-validated candlesticks.
- **Sector-Aware Fundamentals Scorer**: Separate `NON_FINANCIAL` and `BANK_NBFC` rubrics strictly normalized to `-100..+100`, corrected Gordon Growth justified P/BV, and hard red flags.
- **Honest Next-Bar-Open Backtester**: Real Indian delivery friction (STT, exchange txn, SEBI fee, GST, stamp duty, slippage), daily-equity annualized Sharpe, drawdown, expectancy, and independent last-30% walk-forward out-of-sample check.
- **6-Gate Portfolio-Aware Advisor**: Outputs `BUY` / `ADD` / `HOLD` / `TRIM` / `SELL` / `WAIT` / `AVOID` with entry zone, stop-loss, Target 1/2, and exact share quantity capped by risk %, India VIX scaling, single-stock %, sector %, and available cash.
- **Advice Journal & Local/Global News**: Logs daily snapshots to SQLite for outcome tracking; aggregates 5 Indian RSS feeds (`ET Markets`, `MoneyControl`, `Business Standard`, `LiveMint Markets`, `Hindu BL`), NSE corporate filings, and optional global news (`NEWSAPI_KEY`).

> **Disclaimer**: Built for personal research and decision support only. Not registered investment advice. Always review signals and place orders manually in your broker app.

## Quick Start

### 1. Backend Setup (Python 3.9+)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt    # or just: pip install yfinance feedparser httpx
cp .env.example .env               # set DATA_MODE=live (or DATA_MODE=demo for offline mode)
```

### 2. Run Tests & CLI Scan
```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m backend.cli scan
.venv/bin/python -m backend.cli stock HDFCBANK
.venv/bin/python -m backend.cli portfolio
```

### 3. Start Backend API (localhost only)
```bash
# Zero-extra-framework stdlib server:
.venv/bin/python -m backend.dev_server

# Or FastAPI/uvicorn (if installed from requirements.txt):
uvicorn backend.api:app --host 127.0.0.1 --port 8765 --reload
```

### 4. Start React Dashboard
```bash
cd frontend
npm install
npm run dev
```
Open `http://127.0.0.1:5173/`. (Proxies `/api` to `http://127.0.0.1:8765`.)

## Personalize Your Watchlist & Portfolio
- **Watchlist**: edit `config/watchlist.json` or use the **Watchlist Advisor** tab.
- **Capital & Risk Rules**: edit `config/risk.json` (`total_capital`, `available_cash`, risk %, stock/sector caps).
- **Holdings**: edit `config/portfolio.csv` or paste into the **Portfolio → Import CSV** box (`symbol,exchange,sector,quantity,avg_price`).
- **Read-Only Broker Integration (future)**: implement read methods in `backend/brokers/fyers_readonly.py` or `backend/brokers/zerodha_readonly.py` and set `ACTIVE_BROKER=fyers` or `zerodha`.
- **Global News (optional)**: add `NEWSAPI_KEY` to `.env`.
