"""Automated unit & safety-invariant tests for india-advisory-desk."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.analysis.advisor import evaluate_stock
from backend.analysis.backtest import run_confluence_backtest
from backend.analysis.fundamentals_scorer import compute_justified_pbv, score_fundamentals
from backend.analysis.indicators import adx_series, atr_series, ema_series, rsi_series, sma_series
from backend.analysis.patterns import analyse_technicals, detect_classical_patterns
from backend.analysis.sizing import build_sizing_plan
from backend.brokers.base import ReadOnlyBroker
from backend.brokers.csv_broker import CsvReadOnlyBroker
from backend.brokers.fyers_readonly import FyersReadOnlyBroker
from backend.brokers.zerodha_readonly import ZerodhaReadOnlyBroker
from backend.config import AppConfig, IndianCostSchedule, RiskConfig, WatchlistItem
from datetime import date

from backend.data.demo_fixtures import get_demo_fundamentals, get_demo_macro, get_demo_news, get_demo_ohlcv
from backend.data.nse import (
    parse_announcements,
    parse_board_meetings,
    parse_fii_dii,
    parse_large_deals,
    parse_market_and_indices,
)
from backend.data.screener import parse_screener_html
from backend.models import Candle, FundamentalMetrics, Holding
from backend.service import AdvisoryService
from backend.storage import AdvisoryStore


FORBIDDEN_ORDER_METHODS = {
    "place_order",
    "modify_order",
    "cancel_order",
    "execute_order",
    "submit_order",
}


class TestReadOnlySafetyInvariant(unittest.TestCase):
    def test_no_broker_or_service_exposes_order_execution(self):
        for cls in (ReadOnlyBroker, CsvReadOnlyBroker, FyersReadOnlyBroker, ZerodhaReadOnlyBroker, AdvisoryService):
            public_attrs = set(dir(cls))
            overlap = public_attrs & FORBIDDEN_ORDER_METHODS
            self.assertEqual(overlap, set(), f"{cls.__name__} must not expose {overlap}")


class TestIndicators(unittest.TestCase):
    def test_rsi_all_gains_returns_100(self):
        vals = [100.0 + i for i in range(30)]
        rsi = rsi_series(vals, 14)
        self.assertEqual(rsi[-1], 100.0)

    def test_rsi_all_losses_returns_0(self):
        vals = [200.0 - i for i in range(30)]
        rsi = rsi_series(vals, 14)
        self.assertEqual(rsi[-1], 0.0)

    def test_sma_and_ema_and_atr_and_adx(self):
        candles = get_demo_ohlcv("HDFCBANK", days=260)
        closes = [c.close for c in candles]
        self.assertIsNone(sma_series(closes[:50], 200)[-1])
        self.assertIsNotNone(sma_series(closes, 200)[-1])
        self.assertIsNotNone(ema_series(closes, 20)[-1])
        self.assertGreater(atr_series(candles, 14)[-1], 0.0)
        adx = adx_series(candles, 14)[-1]
        self.assertIsNotNone(adx)
        self.assertGreaterEqual(adx, 0.0)
        self.assertLessEqual(adx, 100.0)


class TestPatterns(unittest.TestCase):
    def test_detects_double_bottom_structure(self):
        # Construct clean W shape ending just above neckline
        prices = []
        for i in range(25):
            prices.append(120.0 - i * 0.8)  # down to 100.8
        for i in range(15):
            prices.append(100.0 + i * 1.2)  # neckline ~116.8
        for i in range(15):
            prices.append(116.8 - i * 1.1)  # second low ~101.4
        for i in range(14):
            prices.append(101.4 + i * 1.3)  # breakout > 118.3
        candles = [
            Candle(
                date=f"2026-01-{(i % 28) + 1:02d}",
                open=p * 0.995,
                high=p * 1.01,
                low=p * 0.99,
                close=p,
                volume=3_000_000 if i > 60 else 1_000_000,
            )
            for i, p in enumerate(prices)
        ]
        patterns = detect_classical_patterns(candles, rel_vol=2.0)
        names = {p.name for p in patterns}
        self.assertIn("Double Bottom", names)


class TestFundamentals(unittest.TestCase):
    def test_bank_justified_pbv_formula_accurate(self):
        # ROE=16%, retention=0.75 -> g=12%, Ke=14%: (0.16 - 0.12) / (0.14 - 0.12) = 2.00
        pbv = compute_justified_pbv(roe_pct=16.0, cost_of_equity_pct=14.0, retention_ratio=0.75)
        self.assertEqual(pbv, 2.0)

    def test_weak_fundamentals_score_negative(self):
        weak = FundamentalMetrics(
            symbol="BADCO",
            template="NON_FINANCIAL",
            source="test",
            roe_pct=3.0,
            roce_pct=4.0,
            ocf_to_pat=0.2,
            debt_to_equity=2.5,
            revenue_growth_3y_pct=-2.0,
            eps_growth_3y_pct=-8.0,
            promoter_pledge_pct=40.0,
            pe_ratio=60.0,
            pe_5y_median=20.0,
        )
        scored = score_fundamentals(weak, max_pledge_pct=15.0)
        self.assertLess(scored.score, -50.0)
        self.assertEqual(scored.quality_grade, "D")
        self.assertTrue(any("pledge" in r.lower() for r in scored.red_flags))

    def test_scale_always_within_minus100_to_plus100(self):
        for sym, tmpl in (("HDFCBANK", "BANK_NBFC"), ("TCS", "NON_FINANCIAL")):
            s = score_fundamentals(get_demo_fundamentals(sym, tmpl))
            self.assertGreaterEqual(s.score, -100.0)
            self.assertLessEqual(s.score, 100.0)


class TestBacktest(unittest.TestCase):
    def test_backtest_charges_costs_and_returns_finite_metrics(self):
        candles = get_demo_ohlcv("HDFCBANK", days=320)
        costs = IndianCostSchedule()
        stats = run_confluence_backtest("HDFCBANK", candles, costs=costs, initial_capital=100_000.0)
        self.assertGreater(stats.total_trades, 0)
        self.assertGreater(stats.total_costs_paid, 0.0)
        self.assertLess(stats.profit_factor, 100.0)
        self.assertIsNotNone(stats.walk_forward_oos_return_pct)
        self.assertGreaterEqual(stats.max_drawdown_pct, 0.0)


class TestSizingAndAdvisor(unittest.TestCase):
    def test_vix_scaling_and_concentration_caps(self):
        candles = get_demo_ohlcv("HDFCBANK", days=260)
        tech = analyse_technicals("HDFCBANK", candles)
        risk = RiskConfig(total_capital=500_000.0, available_cash=200_000.0, max_single_stock_pct=20.0)
        plan_low = build_sizing_plan("BUY", "HDFCBANK", "Banking", tech, risk, 200_000.0, 500_000.0, {}, {}, vix=12.0)
        plan_high = build_sizing_plan("BUY", "HDFCBANK", "Banking", tech, risk, 200_000.0, 500_000.0, {}, {}, vix=28.0)
        self.assertGreaterEqual(plan_low.suggested_qty, plan_high.suggested_qty)
        self.assertLessEqual(plan_low.allocation_pct_after, 20.5)

    def test_earnings_blackout_blocks_fresh_buy(self):
        cfg = AppConfig(data_mode="demo")
        item = WatchlistItem(symbol="INFY", sector="IT", template="NON_FINANCIAL")
        candles = get_demo_ohlcv("INFY", days=260)
        metrics = get_demo_fundamentals("INFY", "NON_FINANCIAL")  # days_to_earnings=2
        card = evaluate_stock(
            item=item,
            candles=candles,
            metrics=metrics,
            macro=get_demo_macro(),
            news=get_demo_news("INFY"),
            config=cfg,
            available_cash=200_000.0,
            total_capital=500_000.0,
            holdings_by_symbol={},
            sector_exposure={},
        )
        self.assertEqual(card.gates[0].status, "FAIL")
        self.assertEqual(card.action, "WAIT")

    def test_red_flag_avoids_stock(self):
        cfg = AppConfig(data_mode="demo")
        item = WatchlistItem(symbol="BADCO", sector="Industrial", template="NON_FINANCIAL")
        candles = get_demo_ohlcv("TCS", days=260)
        bad_metrics = FundamentalMetrics(
            symbol="BADCO",
            template="NON_FINANCIAL",
            source="test",
            roe_pct=2.0,
            roce_pct=3.0,
            ocf_to_pat=0.1,
            debt_to_equity=2.8,
            promoter_pledge_pct=48.0,
        )
        card = evaluate_stock(
            item=item,
            candles=candles,
            metrics=bad_metrics,
            macro=get_demo_macro(),
            news=[],
            config=cfg,
            available_cash=200_000.0,
            total_capital=500_000.0,
            holdings_by_symbol={},
            sector_exposure={},
        )
        self.assertEqual(card.action, "AVOID")


class TestStorageAndCsvBroker(unittest.TestCase):
    def test_sqlite_ohlcv_isolated_by_exchange_and_interval(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = AdvisoryStore(Path(tmp) / "test.db")
            nse_d = [Candle("2026-01-01", 100, 105, 99, 104, 1000)]
            bse_d = [Candle("2026-01-01", 200, 205, 199, 204, 2000)]
            store.upsert_ohlcv("TEST", "NSE", "1d", nse_d)
            store.upsert_ohlcv("TEST", "BSE", "1d", bse_d)
            self.assertEqual(store.get_ohlcv("TEST", "NSE", "1d")[0].close, 104.0)
            self.assertEqual(store.get_ohlcv("TEST", "BSE", "1d")[0].close, 204.0)
            self.assertEqual(store.get_ohlcv("TEST", "NSE", "1h"), [])

    def test_fii_dii_sorted_chronologically_not_alphabetically(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = AdvisoryStore(Path(tmp) / "test.db")
            store.upsert_fii_dii("2026-05-02", 100.0, 50.0, "test")
            store.upsert_fii_dii("2026-04-30", -200.0, 150.0, "test")
            store.upsert_fii_dii("2026-05-10", 300.0, 250.0, "test")
            hist = store.get_fii_dii_history(days=3)
            self.assertEqual([r["date"] for r in hist], ["2026-05-10", "2026-05-02", "2026-04-30"])

    def test_csv_broker_import_and_read_only_holding_math(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "portfolio.csv"
            broker = CsvReadOnlyBroker(csv_path, available_cash=50_000.0, total_capital=150_000.0)
            broker.replace_csv("symbol,exchange,sector,quantity,avg_price\nINFY,NSE,IT,10,1500\n")
            holdings = broker.get_holdings()
            self.assertEqual(len(holdings), 1)
            self.assertEqual(holdings[0].symbol, "INFY")
            self.assertEqual(holdings[0].invested, 15_000.0)
            self.assertEqual(broker.get_funds().available_cash, 50_000.0)


class TestScreenerParser(unittest.TestCase):
    def test_parses_non_financial_and_pe_chart_percentile(self):
        html = """
        <ul id="top-ratios">
          <li><span class="name">Current Price</span><span class="number">1,200</span></li>
          <li><span class="name">Stock P/E</span><span class="number">20.0</span></li>
          <li><span class="name">Book Value</span><span class="number">600</span></li>
          <li><span class="name">Dividend Yield</span><span class="number">0.80</span></li>
          <li><span class="name">ROCE</span><span class="number">18.5</span></li>
          <li><span class="name">ROE</span><span class="number">16.2</span></li>
        </ul>
        <table class="ranges-table">
          <tr><th>Compounded Sales Growth</th></tr>
          <tr><td>3 Years:</td><td>14%</td></tr>
        </table>
        <table class="ranges-table">
          <tr><th>Compounded Profit Growth</th></tr>
          <tr><td>3 Years:</td><td>19%</td></tr>
        </table>
        <section id="profit-loss"><table>
          <thead><tr><th></th><th>Mar 2023</th><th>Mar 2024</th><th>Mar 2025</th><th>Mar 2026</th><th>TTM</th></tr></thead>
          <tbody>
            <tr><td>Operating Profit</td><td>100</td><td>120</td><td>140</td><td>160</td><td>170</td></tr>
            <tr><td>OPM %</td><td>15%</td><td>16%</td><td>17%</td><td>20%</td><td>21%</td></tr>
            <tr><td>Interest</td><td>10</td><td>10</td><td>10</td><td>8</td><td>8</td></tr>
            <tr><td>Net Profit</td><td>60</td><td>75</td><td>90</td><td>100</td><td>110</td></tr>
            <tr><td>EPS in Rs</td><td>10</td><td>12</td><td>15</td><td>18</td><td>19</td></tr>
          </tbody>
        </table></section>
        <section id="balance-sheet"><table>
          <thead><tr><th></th><th>Mar 2025</th><th>Mar 2026</th></tr></thead>
          <tbody>
            <tr><td>Equity Capital</td><td>100</td><td>100</td></tr>
            <tr><td>Reserves</td><td>400</td><td>400</td></tr>
            <tr><td>Borrowings</td><td>150</td><td>100</td></tr>
            <tr><td>Total Assets</td><td>900</td><td>1000</td></tr>
          </tbody>
        </table></section>
        <section id="cash-flow"><table>
          <thead><tr><th></th><th>Mar 2022</th><th>Mar 2023</th><th>Mar 2024</th><th>Mar 2025</th><th>Mar 2026</th></tr></thead>
          <tbody>
            <tr><td>Cash from Operating Activity</td><td>50</td><td>60</td><td>80</td><td>95</td><td>110</td></tr>
            <tr><td>Free Cash Flow</td><td>10</td><td>-5</td><td>20</td><td>30</td><td>45</td></tr>
          </tbody>
        </table></section>
        <section id="shareholding"><table>
          <thead><tr><th></th><th>Jun 2026</th><th>Sep 2026</th></tr></thead>
          <tbody><tr><td>Promoters +</td><td>50.1%</td><td>50.4%</td></tr></tbody>
        </table></section>
        """
        chart = {
            "datasets": [
                {"metric": "Median PE", "values": [["2026-12-21", "25.0"]]},
                {
                    "metric": "Price to Earning",
                    "values": [["2022-01-01", 18.0], ["2023-01-01", 20.0], ["2024-01-01", 24.0], ["2025-01-01", 28.0]],
                },
            ]
        }
        m = parse_screener_html("TESTCO", html, template="NON_FINANCIAL", pe_chart_json=chart)
        self.assertEqual(m.source, "screener")
        self.assertEqual(m.roce_pct, 18.5)
        self.assertEqual(m.pb_ratio, 2.0)
        self.assertEqual(m.debt_to_equity, 0.2)
        self.assertEqual(m.interest_coverage, 20.0)
        self.assertEqual(m.ocf_to_pat, 1.1)
        self.assertEqual(m.fcf_positive_years_of_5, 4)
        self.assertEqual(m.opm_trend, "EXPANDING")
        self.assertEqual(m.revenue_growth_3y_pct, 14.0)
        self.assertEqual(m.promoter_holding_pct, 50.4)
        self.assertEqual(m.promoter_change_qoq_pct, 0.3)
        self.assertEqual(m.pe_5y_median, 25.0)
        self.assertEqual(m.valuation_percentile_5y, 50.0)

    def test_parses_bank_gnpa_nnpa_and_roa(self):
        html = """
        <ul id="top-ratios">
          <li><span class="name">Current Price</span><span class="number">900</span></li>
          <li><span class="name">Stock P/E</span><span class="number">16.5</span></li>
          <li><span class="name">Book Value</span><span class="number">400</span></li>
          <li><span class="name">ROE</span><span class="number">14.2</span></li>
        </ul>
        <section id="profit-loss"><table>
          <thead><tr><th></th><th>Mar 2025</th><th>Mar 2026</th><th>TTM</th></tr></thead>
          <tbody><tr><td>Net Profit</td><td>50000</td><td>60000</td><td>62000</td></tr></tbody>
        </table></section>
        <section id="balance-sheet"><table>
          <thead><tr><th></th><th>Mar 2025</th><th>Mar 2026</th></tr></thead>
          <tbody><tr><td>Total Assets</td><td>2800000</td><td>3000000</td></tr></tbody>
        </table></section>
        <section id="quarters"><table>
          <thead><tr><th></th><th>Sep 2025</th><th>Dec 2025</th><th>Mar 2026</th><th>Jun 2026</th><th>Sep 2026</th></tr></thead>
          <tbody>
            <tr><td>Net Profit</td><td>14000</td><td>14500</td><td>15000</td><td>15500</td><td>16800</td></tr>
            <tr><td>Gross NPA %</td><td>1.40%</td><td>1.38%</td><td>1.35%</td><td>1.32%</td><td>1.29%</td></tr>
            <tr><td>Net NPA %</td><td>0.45%</td><td>0.43%</td><td>0.40%</td><td>0.38%</td><td>0.35%</td></tr>
          </tbody>
        </table></section>
        """
        m = parse_screener_html("HDFCBANK", html, template="BANK_NBFC")
        self.assertEqual(m.roa_pct, 2.0)
        self.assertEqual(m.gnpa_pct, 1.29)
        self.assertEqual(m.nnpa_pct, 0.35)
        self.assertEqual(m.latest_qtr_yoy_profit_pct, 20.0)
        self.assertIsNone(m.debt_to_equity)
        self.assertEqual(m.pb_ratio, 2.25)


class TestNseParsers(unittest.TestCase):
    def test_parses_fii_dii_into_iso_date(self):
        rows = [
            {"category": "DII", "date": "21-Dec-2026", "netValue": "7654.64"},
            {"category": "FII/FPI", "date": "21-Dec-2026", "netValue": "-9429.67"},
        ]
        iso, fii, dii = parse_fii_dii(rows)
        self.assertEqual(iso, "2026-12-21")
        self.assertEqual(fii, -9429.67)
        self.assertEqual(dii, 7654.64)

    def test_parses_board_meetings_results_only(self):
        rows = [
            {"bm_symbol": "TCS", "bm_date": "24-Dec-2026", "bm_purpose": "Financial Results"},
            {"bm_symbol": "INFY", "bm_date": "25-Dec-2026", "bm_purpose": "Dividend"},
            {"bm_symbol": "OLD", "bm_date": "10-Dec-2026", "bm_purpose": "Financial Results"},
        ]
        res = parse_board_meetings(rows, today=date(2026, 12, 22))
        self.assertEqual(res, {"TCS": 2})

    def test_parses_announcements_market_status_and_large_deals(self):
        anns = parse_announcements(
            [{"desc": "Order Win", "an_dt": "20-Dec-2026 10:15:00", "attchmntText": "Won major contract"}],
            "RELIANCE",
        )
        self.assertEqual(anns[0].scope, "CORPORATE_FILING")
        self.assertEqual(anns[0].symbol, "RELIANCE")

        ms = parse_market_and_indices(
            {
                "marketState": [{"market": "Capital Market", "marketStatus": "Closed", "index": "NIFTY 50", "last": 25465.2, "percentChange": -0.38}],
                "giftnifty": {"LASTPRICE": 25488, "PERCHANGE": -0.63},
            },
            {"data": [{"index": "NIFTY 50", "advances": 15, "declines": 35}, {"index": "INDIA VIX", "last": 13.34}]},
        )
        self.assertEqual(ms["gift_nifty"], 25488.0)
        self.assertEqual(ms["nifty_advances"], 15)
        self.assertEqual(ms["india_vix"], 13.34)

        deals = parse_large_deals(
            {
                "as_on_date": "21-Dec-2026",
                "BULK_DEALS_DATA": [{"symbol": "OTHER", "buySell": "BUY", "qty": "100000", "watp": "100", "clientName": "X"}],
                "BLOCK_DEALS_DATA": [{"symbol": "TCS", "buySell": "SELL", "qty": "10000", "watp": "2500", "clientName": "Y"}],
            },
            watchlist_symbols={"TCS"},
        )
        self.assertEqual(deals["deals"][0]["symbol"], "TCS")
        self.assertTrue(deals["deals"][0]["in_watchlist"])


if __name__ == "__main__":
    unittest.main()
