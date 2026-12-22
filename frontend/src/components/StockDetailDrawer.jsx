import React from 'react'
import { X, ShieldAlert, TrendingUp, Newspaper, BarChart3 } from 'lucide-react'
import { ActionBadge, GateStatusPill } from './ActionBadge.jsx'
import { PriceChart } from './PriceChart.jsx'
import { EquityChart } from './EquityChart.jsx'
import { fmtINR, fmtPct } from '../lib/api.js'

export function StockDetailDrawer({ card, onClose }) {
  if (!card) return null
  const { sizing, technical, fundamentals, backtest, gates = [], news = [] } = card

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm">
      <div className="h-full w-full max-w-3xl overflow-y-auto border-l border-line bg-panel p-6 shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between border-b border-line pb-4">
          <div>
            <div className="flex items-center gap-3">
              <h2 className="text-2xl font-bold tracking-tight text-white">{card.symbol}</h2>
              <ActionBadge action={card.action} />
              <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                {card.template === 'BANK_NBFC' ? 'Bank / NBFC' : 'Non-Financial'}
              </span>
            </div>
            <p className="mt-1 text-sm text-slate-400">
              {card.name} • {card.sector} • {card.exchange}
            </p>
            <p className="mt-2 text-sm font-medium text-sky-300">{card.headline}</p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg border border-line p-2 text-slate-400 hover:bg-card hover:text-white"
            aria-label="Close detail view"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Price + Sizing summary */}
        <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-line bg-card p-3">
            <div className="text-xs text-slate-400">LTP</div>
            <div className="mt-1 text-lg font-bold tabular-nums text-white">{fmtINR(card.ltp, 2)}</div>
            <div className={`text-xs tabular-nums ${card.day_change_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
              {fmtPct(card.day_change_pct)} today
            </div>
          </div>
          <div className="rounded-lg border border-line bg-card p-3">
            <div className="text-xs text-slate-400">Suggested Qty</div>
            <div className="mt-1 text-lg font-bold tabular-nums text-white">{sizing.suggested_qty} sh</div>
            <div className="text-xs tabular-nums text-slate-400">{fmtINR(sizing.order_value)}</div>
          </div>
          <div className="rounded-lg border border-line bg-card p-3">
            <div className="text-xs text-slate-400">Stop / Target 1</div>
            <div className="mt-1 text-sm font-semibold tabular-nums text-rose-300">{fmtINR(sizing.stop_loss, 0)}</div>
            <div className="text-xs tabular-nums text-emerald-300">T1 {fmtINR(sizing.target_1, 0)} • T2 {fmtINR(sizing.target_2, 0)}</div>
          </div>
          <div className="rounded-lg border border-line bg-card p-3">
            <div className="text-xs text-slate-400">Composite / Conf</div>
            <div className="mt-1 text-lg font-bold tabular-nums text-white">
              {card.composite_score > 0 ? '+' : ''}{card.composite_score}
            </div>
            <div className="text-xs text-slate-400">{card.confidence}% confidence</div>
          </div>
        </div>

        {/* Chart */}
        <div className="mt-5">
          <PriceChart series={card.price_series} zones={technical.zones} sizing={sizing} />
        </div>

        {/* 6-Gate Checklist */}
        <div className="mt-6">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-300">
            <ShieldAlert className="h-4 w-4 text-sky-400" />
            6-Gate Confluence Checklist
          </h3>
          <div className="space-y-2">
            {gates.map((g, i) => (
              <div key={i} className="rounded-lg border border-line bg-card p-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <GateStatusPill status={g.status} />
                    <span className="text-sm font-medium text-slate-100">{g.gate}</span>
                  </div>
                  <span className="text-xs tabular-nums text-slate-400">
                    {g.score > 0 ? '+' : ''}{g.score}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-300">{g.summary}</p>
                {g.details && g.details.length > 0 && (
                  <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-xs text-slate-400">
                    {g.details.slice(0, 4).map((d, idx) => (
                      <li key={idx}>{d}</li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* Chart Patterns & Technicals */}
        <div className="mt-6">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-300">
            <TrendingUp className="h-4 w-4 text-emerald-400" />
            Detected Chart Patterns & Indicators
          </h3>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs">
            {[
              ['Weekly / Daily', `${technical.trend_weekly} / ${technical.trend_daily}`],
              ['RSI(14)', technical.rsi14 ?? '—'],
              ['ADX(14)', technical.adx14 ?? '—'],
              ['ATR(14)', technical.atr14 ? fmtINR(technical.atr14, 2) : '—'],
              ['Rel Volume', technical.relative_volume ? `${technical.relative_volume}x` : '—'],
              ['From 52W High', fmtPct(technical.dist_52w_high_pct)],
              ['RSI Divergence', technical.rsi_divergence],
              ['200 DMA', technical.sma200 ? fmtINR(technical.sma200, 0) : '< 200 bars'],
            ].map(([k, v]) => (
              <div key={k} className="rounded border border-line bg-card px-2.5 py-2">
                <div className="text-slate-400">{k}</div>
                <div className="mt-0.5 font-semibold tabular-nums text-slate-100">{v}</div>
              </div>
            ))}
          </div>

          {technical.patterns && technical.patterns.length > 0 ? (
            <div className="mt-3 space-y-2">
              {technical.patterns.map((p, i) => (
                <div key={i} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-ink px-3 py-2 text-xs">
                  <div>
                    <span className="font-semibold text-white">{p.name}</span>
                    <span className="ml-2 text-slate-400">({p.category} • {p.confirmed ? 'confirmed' : 'forming'})</span>
                    <p className="text-slate-400">{p.description}</p>
                  </div>
                  <div className="text-right tabular-nums">
                    <div className={p.direction === 'BULLISH' ? 'text-emerald-300' : p.direction === 'BEARISH' ? 'text-rose-300' : 'text-slate-300'}>
                      {p.direction} ({p.confidence}%)
                    </div>
                    <div className="text-slate-500">
                      Trig {fmtINR(p.trigger_price, 0)} • Inv {fmtINR(p.invalidation_price, 0)} • Tgt {fmtINR(p.target_price, 0)}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-3 text-xs text-slate-500">No active classical/candlestick pattern near S/R on the latest closed bar.</p>
          )}
        </div>

        {/* Fundamentals */}
        <div className="mt-6">
          <h3 className="mb-3 flex flex-wrap items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-300">
            <BarChart3 className="h-4 w-4 text-amber-400" />
            Fundamentals — Grade {fundamentals.quality_grade} ({fundamentals.score > 0 ? '+' : ''}{fundamentals.score}/100)
            <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] font-medium normal-case tracking-normal text-sky-300">
              source: {fundamentals.source}
            </span>
          </h3>
          <div className="overflow-x-auto rounded-lg border border-line bg-card">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-slate-400">
                <tr>
                  <th className="px-3 py-2">Metric</th>
                  <th className="px-3 py-2">Value</th>
                  <th className="px-3 py-2 text-right">Score</th>
                  <th className="px-3 py-2">Note</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {(fundamentals.metrics_breakdown || []).map((row, idx) => (
                  <tr key={idx}>
                    <td className="px-3 py-2 font-medium text-slate-200">{row.metric}</td>
                    <td className="px-3 py-2 tabular-nums text-slate-300">{row.value}</td>
                    <td className={`px-3 py-2 text-right tabular-nums ${row.score > 0 ? 'text-emerald-300' : row.score < 0 ? 'text-rose-300' : 'text-slate-400'}`}>
                      {row.score > 0 ? '+' : ''}{row.score}/{row.max_score}
                    </td>
                    <td className="px-3 py-2 text-slate-400">{row.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {fundamentals.justified_pbv && (
            <p className="mt-2 text-xs text-slate-400">
              Bank Gordon Growth justified P/BV: <strong className="text-slate-200">{fundamentals.justified_pbv}x</strong>
            </p>
          )}
        </div>

        {/* Historical Backtest */}
        <div className="mt-6">
          <h3 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">
            Historical Edge Validation (After Indian Delivery Costs)
          </h3>
          <div className="mb-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-5">
            {[
              ['Trades', backtest.total_trades],
              ['Win Rate', `${backtest.win_rate_pct}%`],
              ['Net Ret', fmtPct(backtest.net_return_pct)],
              ['Sharpe (Daily)', backtest.sharpe_ratio],
              ['Max DD', `-${backtest.max_drawdown_pct}%`],
              ['OOS (30%) Ret', backtest.walk_forward_oos_return_pct !== null ? fmtPct(backtest.walk_forward_oos_return_pct) : '—'],
              ['OOS Win Rate', backtest.walk_forward_oos_win_rate_pct !== null ? `${backtest.walk_forward_oos_win_rate_pct}%` : '—'],
              ['Expectancy', fmtPct(backtest.expectancy_pct)],
              ['Profit Factor', backtest.profit_factor],
              ['Costs Paid', fmtINR(backtest.total_costs_paid)],
            ].map(([k, v]) => (
              <div key={k} className="rounded border border-line bg-card px-2.5 py-2">
                <div className="text-slate-400">{k}</div>
                <div className="mt-0.5 font-semibold tabular-nums text-slate-100">{v}</div>
              </div>
            ))}
          </div>
          <EquityChart curve={backtest.equity_curve} />
        </div>

        {/* News */}
        <div className="mt-6">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-300">
            <Newspaper className="h-4 w-4 text-sky-400" />
            Local India & Global News Context
          </h3>
          <div className="space-y-2">
            {news.map((n, idx) => (
              <div key={idx} className="rounded-lg border border-line bg-card p-3 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-300">
                    {n.scope.replace('_', ' ')}
                  </span>
                  <span className="text-slate-500">{n.source}</span>
                </div>
                <p className="mt-1.5 font-medium text-slate-100">{n.title}</p>
                {n.summary && <p className="mt-1 text-slate-400">{n.summary}</p>}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
