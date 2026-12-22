import React from 'react'
import { ExternalLink, CheckCircle2, AlertCircle, Activity } from 'lucide-react'

function fmtNum(v, digits = 2) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  return Number(v).toLocaleString('en-IN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

export function LiveMarketTile({ liveMarket, autoRefreshSec, onAutoRefreshChange }) {
  if (!liveMarket) return null
  const isOpen = String(liveMarket.status || '').toLowerCase() === 'open'
  const indices = (liveMarket.indices || []).filter(Boolean)
  const freshness = liveMarket.freshness || []

  return (
    <div className="rounded-xl border border-line bg-panel p-5 space-y-4">
      {/* Header row: status, official exchange timestamp, auto-refresh */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-sky-400" />
            <h2 className="text-sm font-semibold text-white">Live Market Pulse (NSE &amp; BSE)</h2>
          </div>
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
              isOpen
                ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                : 'border-slate-600 bg-slate-800/80 text-slate-300'
            }`}
          >
            <span className={`h-1.5 w-1.5 rounded-full ${isOpen ? 'bg-emerald-400 animate-pulse' : 'bg-slate-400'}`} />
            {liveMarket.status || 'UNKNOWN'}
          </span>
          {liveMarket.trade_date && (
            <span className="text-xs text-slate-400">
              Exchange as of <strong className="text-slate-200">{liveMarket.trade_date}</strong>
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs text-slate-400">
          <span>Fetched: <span className="tabular-nums text-slate-300">{liveMarket.fetched_at_ist}</span></span>
          <label className="inline-flex items-center gap-1.5">
            <span>Auto:</span>
            <select
              value={autoRefreshSec}
              onChange={(e) => onAutoRefreshChange(Number(e.target.value))}
              className="rounded border border-line bg-ink px-2 py-0.5 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
            >
              <option value={0}>Off</option>
              <option value={60}>1m</option>
              <option value={300}>5m</option>
            </select>
          </label>
        </div>
      </div>

      {/* NSE & BSE Index Movement Cards */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {indices.map((idx) => {
          const isVix = idx.name === 'INDIA VIX'
          const chg = Number(idx.change_pct || 0)
          const up = isVix ? chg <= 0 : chg >= 0
          const hasRange = idx.high !== null && idx.low !== null && idx.high > idx.low && idx.last !== null
          const posPct = hasRange ? Math.max(0, Math.min(100, ((idx.last - idx.low) / (idx.high - idx.low)) * 100)) : 50

          return (
            <a
              key={idx.name}
              href={idx.verify_url}
              target="_blank"
              rel="noreferrer"
              className="group rounded-lg border border-line bg-card p-3 transition hover:border-sky-500/50"
              title={`Cross-check ${idx.name} on ${idx.exchange}`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  {idx.name}
                </span>
                <span className="flex items-center gap-1 text-[10px] text-slate-500">
                  {idx.exchange}
                  <ExternalLink className="h-2.5 w-2.5 opacity-60 group-hover:text-sky-400" />
                </span>
              </div>

              <div className="mt-1.5 text-lg font-bold tabular-nums text-white">
                {fmtNum(idx.last, 2)}
              </div>

              <div className={`mt-0.5 flex items-center gap-1.5 text-xs font-medium tabular-nums ${up ? 'text-emerald-300' : 'text-rose-300'}`}>
                <span>
                  {idx.change !== null && idx.change !== undefined
                    ? `${idx.change > 0 ? '+' : ''}${fmtNum(idx.change, 2)}`
                    : ''}
                </span>
                <span>
                  {idx.change_pct !== null && idx.change_pct !== undefined
                    ? `(${idx.change_pct > 0 ? '+' : ''}${Number(idx.change_pct).toFixed(2)}%)`
                    : '—'}
                </span>
              </div>

              {hasRange && (
                <div className="mt-2">
                  <div className="relative h-1.5 w-full rounded-full bg-slate-800">
                    <div
                      className={`absolute top-0 h-1.5 w-1.5 -translate-x-1/2 rounded-full ${up ? 'bg-emerald-400' : 'bg-rose-400'}`}
                      style={{ left: `${posPct}%` }}
                    />
                  </div>
                  <div className="mt-0.5 flex justify-between text-[10px] tabular-nums text-slate-500">
                    <span>L {fmtNum(idx.low, 0)}</span>
                    <span>H {fmtNum(idx.high, 0)}</span>
                  </div>
                </div>
              )}

              {idx.advances !== null && idx.advances !== undefined && (
                <div className="mt-1.5 text-[10px] tabular-nums text-slate-400">
                  <span className="text-emerald-400">{idx.advances} Adv</span>
                  <span className="mx-1 text-slate-600">/</span>
                  <span className="text-rose-400">{idx.declines} Dec</span>
                </div>
              )}
            </a>
          )
        })}
      </div>

      {/* Data freshness & cross-check bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
        <div className="flex flex-wrap items-center gap-2">
          {freshness.map((f) => (
            <span
              key={f.label}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] ${
                f.ok
                  ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200'
                  : 'border-amber-500/30 bg-amber-500/10 text-amber-200'
              }`}
            >
              {f.ok ? <CheckCircle2 className="h-3 w-3" /> : <AlertCircle className="h-3 w-3" />}
              <span className="font-medium">{f.label}:</span>
              <span className="tabular-nums opacity-90">{f.as_of}</span>
            </span>
          ))}
        </div>
        <div className="flex items-center gap-3 text-[11px] text-slate-400">
          <span>Cross-check:</span>
          <a href="https://www.nseindia.com/" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sky-400 hover:underline">
            NSE <ExternalLink className="h-3 w-3" />
          </a>
          <a href="https://www.bseindia.com/" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sky-400 hover:underline">
            BSE <ExternalLink className="h-3 w-3" />
          </a>
          <a href="https://www.screener.in/" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sky-400 hover:underline">
            Screener <ExternalLink className="h-3 w-3" />
          </a>
        </div>
      </div>
    </div>
  )
}
