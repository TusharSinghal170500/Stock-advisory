import React from 'react'
import { ArrowUpRight, AlertTriangle } from 'lucide-react'
import { ActionBadge } from './ActionBadge.jsx'
import { LiveMarketTile } from './LiveMarketTile.jsx'
import { fmtINR, fmtPct } from '../lib/api.js'

export function OverviewTab({ dashboard, onSelectCard, autoRefreshSec, onAutoRefreshChange }) {
  const { macro, live_market: liveMarket, nse_deals: nseDeals, portfolio_summary: ps, cards = [], news = [], action_counts = {} } = dashboard
  const actionable = cards.filter((c) => ['BUY', 'ADD', 'TRIM', 'SELL'].includes(c.action))

  return (
    <div className="space-y-6">
      {/* Live NSE & BSE Market Movements + Freshness Tile */}
      <LiveMarketTile
        liveMarket={liveMarket}
        autoRefreshSec={autoRefreshSec}
        onAutoRefreshChange={onAutoRefreshChange}
      />

      {/* Macro strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {[
          ['Regime', macro.regime, macro.regime === 'RISK_ON' ? 'text-emerald-300' : macro.regime === 'RISK_OFF' ? 'text-rose-300' : 'text-amber-300'],
          ['NIFTY 50', macro.nifty50 ? `${macro.nifty50.toLocaleString('en-IN')} (${fmtPct(macro.nifty50_change_pct)})` : '—', (macro.nifty50_change_pct || 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'],
          ['GIFT NIFTY', macro.gift_nifty ? `${macro.gift_nifty.toLocaleString('en-IN')} (${fmtPct(macro.gift_nifty_change_pct)})` : '—', (macro.gift_nifty_change_pct || 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'],
          ['India VIX', macro.india_vix ?? '—', (macro.india_vix || 0) > 20 ? 'text-amber-300' : 'text-emerald-300'],
          ['Breadth (N50)', macro.nifty_advances !== null && macro.nifty_advances !== undefined ? `${macro.nifty_advances} Adv / ${macro.nifty_declines} Dec` : '—', (macro.nifty_advances || 0) >= (macro.nifty_declines || 0) ? 'text-emerald-300' : 'text-rose-300'],
          ['FII Net', macro.fii_net_cr !== null && macro.fii_net_cr !== undefined ? `₹${macro.fii_net_cr > 0 ? '+' : ''}${Math.round(macro.fii_net_cr).toLocaleString('en-IN')}Cr` : '—', (macro.fii_net_cr || 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'],
          ['DII Net', macro.dii_net_cr !== null && macro.dii_net_cr !== undefined ? `₹${macro.dii_net_cr > 0 ? '+' : ''}${Math.round(macro.dii_net_cr).toLocaleString('en-IN')}Cr` : '—', (macro.dii_net_cr || 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'],
          ['USD / INR', macro.usdinr ?? '—', 'text-white'],
          ['Brent ($)', macro.brent_crude ?? '—', 'text-white'],
          ['US 10Y', macro.us10y_yield ? `${macro.us10y_yield}%` : '—', 'text-white'],
        ].map(([label, val, color]) => (
          <div key={label} className="rounded-lg border border-line bg-card px-3 py-2.5">
            <div className="text-[11px] uppercase tracking-wider text-slate-400">{label}</div>
            <div className={`mt-1 text-sm font-semibold tabular-nums ${color}`}>{val}</div>
          </div>
        ))}
      </div>

      {/* Portfolio summary + Sector Concentration */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="rounded-xl border border-line bg-panel p-5 lg:col-span-2">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div>
              <div className="text-xs text-slate-400">Total Capital</div>
              <div className="mt-1 text-xl font-bold tabular-nums text-white">{fmtINR(ps.total_capital)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Available Cash</div>
              <div className="mt-1 text-xl font-bold tabular-nums text-emerald-300">{fmtINR(ps.available_cash)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Invested Value</div>
              <div className="mt-1 text-xl font-bold tabular-nums text-white">{fmtINR(ps.market_value)}</div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Unrealized P&L</div>
              <div className={`mt-1 text-xl font-bold tabular-nums ${ps.unrealized_pnl >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                {fmtINR(ps.unrealized_pnl)}
              </div>
              <div className={`text-xs tabular-nums ${ps.unrealized_pnl >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                {fmtPct(ps.unrealized_pnl_pct)}
              </div>
            </div>
          </div>

          {/* Action summary pills */}
          <div className="mt-5 flex flex-wrap gap-2 border-t border-line pt-4">
            {['BUY', 'ADD', 'TRIM', 'SELL', 'HOLD', 'WAIT', 'AVOID'].map((act) => (
              <div key={act} className="flex items-center gap-1.5 rounded-lg border border-line bg-card px-2.5 py-1 text-xs">
                <ActionBadge action={act} />
                <span className="tabular-nums font-semibold text-white">{action_counts[act] || 0}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-line bg-panel p-5">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">Sector Exposure</h3>
          <div className="mt-3 space-y-3">
            {(ps.sectors || []).map((s) => (
              <div key={s.sector}>
                <div className="flex items-center justify-between text-xs">
                  <span className="text-slate-200 flex items-center gap-1">
                    {s.sector}
                    {s.over_limit && <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />}
                  </span>
                  <span className="tabular-nums text-slate-400">
                    {s.pct}% / {s.limit_pct}% cap
                  </span>
                </div>
                <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className={`h-full rounded-full ${s.over_limit ? 'bg-amber-400' : 'bg-sky-400'}`}
                    style={{ width: `${Math.min(100, s.pct)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Actionable Advice Cards */}
      <div>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-300">
          Actionable Opportunities & Alerts ({actionable.length})
        </h2>
        {actionable.length === 0 ? (
          <div className="rounded-xl border border-line bg-panel p-6 text-sm text-slate-400">
            No forced trades today — all watchlist stocks are currently HOLD / WAIT.
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {actionable.map((c) => (
              <button
                key={c.symbol}
                onClick={() => onSelectCard(c)}
                className="group rounded-xl border border-line bg-panel p-4 text-left transition hover:border-sky-500/50 hover:bg-card"
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="text-lg font-bold text-white">{c.symbol}</span>
                    <ActionBadge action={c.action} />
                  </div>
                  <ArrowUpRight className="h-4 w-4 text-slate-500 transition group-hover:text-sky-400" />
                </div>
                <div className="mt-1 text-xs text-slate-400">{c.sector} • {fmtINR(c.ltp, 2)} ({fmtPct(c.day_change_pct)})</div>
                <p className="mt-2 text-sm font-medium text-slate-100">{c.headline}</p>
                <div className="mt-3 grid grid-cols-3 gap-2 border-t border-line pt-3 text-xs tabular-nums">
                  <div>
                    <div className="text-slate-500">Qty</div>
                    <div className="font-semibold text-white">{c.sizing.suggested_qty} sh</div>
                  </div>
                  <div>
                    <div className="text-slate-500">Stop</div>
                    <div className="font-semibold text-rose-300">{fmtINR(c.sizing.stop_loss, 0)}</div>
                  </div>
                  <div>
                    <div className="text-slate-500">Target 1</div>
                    <div className="font-semibold text-emerald-300">{fmtINR(c.sizing.target_1, 0)}</div>
                  </div>
                </div>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* NSE Live Bulk & Block Deals */}
      {nseDeals && nseDeals.deals && nseDeals.deals.length > 0 && (
        <div className="rounded-xl border border-line bg-panel p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              NSE Bulk & Block Deals {nseDeals.as_on_date ? `(${nseDeals.as_on_date})` : ''}
            </h3>
            <span className="text-[11px] text-slate-500">
              {nseDeals.bulk_count} bulk • {nseDeals.block_count} block today
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-line text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Symbol</th>
                  <th className="py-2 pr-3">Side</th>
                  <th className="py-2 pr-3">Client</th>
                  <th className="py-2 pr-3 text-right">Qty</th>
                  <th className="py-2 text-right">Value (Cr)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/50">
                {nseDeals.deals.map((d, idx) => (
                  <tr key={idx}>
                    <td className="py-2 pr-3 text-slate-400">{d.kind}</td>
                    <td className="py-2 pr-3 font-semibold text-white">
                      {d.symbol}
                      {d.in_watchlist && (
                        <span className="ml-1.5 rounded bg-sky-500/20 px-1 py-0.5 text-[9px] text-sky-300">WATCH</span>
                      )}
                    </td>
                    <td className={`py-2 pr-3 font-semibold ${d.side === 'BUY' ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {d.side}
                    </td>
                    <td className="py-2 pr-3 text-slate-300 truncate max-w-xs">{d.client}</td>
                    <td className="py-2 pr-3 text-right tabular-nums text-slate-300">
                      {d.qty.toLocaleString('en-IN')}
                    </td>
                    <td className="py-2 text-right tabular-nums font-semibold text-slate-100">
                      ₹{d.value_cr.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Latest News Preview */}
      <div className="rounded-xl border border-line bg-panel p-5">
        <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
          Latest Local India & Global News Signals
        </h3>
        <div className="divide-y divide-line/60">
          {news.slice(0, 5).map((n, i) => (
            <div key={i} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
              <div className="flex items-center gap-2">
                <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-300">
                  {n.scope === 'INDIA_LOCAL' ? 'INDIA' : n.scope === 'GLOBAL' ? 'GLOBAL' : 'FILING'}
                </span>
                <span className="text-slate-200">{n.title}</span>
              </div>
              <span className={`text-xs tabular-nums font-medium ${n.sentiment_score > 0 ? 'text-emerald-400' : n.sentiment_score < 0 ? 'text-rose-400' : 'text-slate-400'}`}>
                {n.sentiment_score > 0 ? '+' : ''}{n.sentiment_score}
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
