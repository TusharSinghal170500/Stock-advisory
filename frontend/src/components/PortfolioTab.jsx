import React, { useState } from 'react'
import { Upload, AlertTriangle } from 'lucide-react'
import { ActionBadge } from './ActionBadge.jsx'
import { api, fmtINR, fmtPct } from '../lib/api.js'

const SAMPLE_CSV = `symbol,exchange,sector,quantity,avg_price
HDFCBANK,NSE,Banking,45,1610.00
TCS,NSE,IT,25,3780.00
RELIANCE,NSE,Energy & Telecom,40,1265.00`

export function PortfolioTab({ portfolio, onRefresh }) {
  const [csvText, setCsvText] = useState('')
  const [msg, setMsg] = useState('')

  async function handleImport(e) {
    e.preventDefault()
    setMsg('')
    try {
      const res = await api.importPortfolioCsv(csvText)
      setMsg(`Imported ${res.imported_count} holdings into local read-only portfolio CSV.`)
      setCsvText('')
      onRefresh()
    } catch (error) {
      setMsg(`Error: ${error.message}`)
    }
  }

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-line bg-panel p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-xs uppercase tracking-wider text-slate-400">Active Source (Read-Only)</div>
          <div className="text-lg font-bold text-white">{portfolio.broker}</div>
        </div>
        <div className="flex gap-6 text-sm tabular-nums">
          <div>
            <div className="text-xs text-slate-400">Cash</div>
            <div className="font-semibold text-emerald-300">{fmtINR(portfolio.available_cash)}</div>
          </div>
          <div>
            <div className="text-xs text-slate-400">Total Capital</div>
            <div className="font-semibold text-white">{fmtINR(portfolio.total_capital)}</div>
          </div>
        </div>
      </div>

      <div className="overflow-x-auto rounded-xl border border-line bg-panel">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-xs uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">Symbol</th>
              <th className="px-4 py-3 text-right">Qty</th>
              <th className="px-4 py-3 text-right">Avg</th>
              <th className="px-4 py-3 text-right">LTP</th>
              <th className="px-4 py-3 text-right">P&L</th>
              <th className="px-4 py-3 text-right">Alloc %</th>
              <th className="px-4 py-3">Advice</th>
              <th className="px-4 py-3">Stop</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line/60">
            {(portfolio.holdings || []).map((h) => (
              <tr key={h.symbol} className="hover:bg-card">
                <td className="px-4 py-3">
                  <div className="font-bold text-white">{h.symbol}</div>
                  <div className="text-xs text-slate-400">{h.sector}</div>
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-white">{h.quantity}</td>
                <td className="px-4 py-3 text-right tabular-nums text-slate-300">{fmtINR(h.avg_price, 2)}</td>
                <td className="px-4 py-3 text-right tabular-nums text-white">{fmtINR(h.ltp, 2)}</td>
                <td className={`px-4 py-3 text-right tabular-nums ${h.pnl >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                  <div>{fmtINR(h.pnl)}</div>
                  <div className="text-xs">{fmtPct(h.pnl_pct)}</div>
                </td>
                <td className="px-4 py-3 text-right tabular-nums">
                  <span className={`inline-flex items-center gap-1 ${h.over_limit ? 'text-amber-300 font-semibold' : 'text-slate-300'}`}>
                    {h.over_limit && <AlertTriangle className="h-3.5 w-3.5" />}
                    {h.allocation_pct}%
                  </span>
                </td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <ActionBadge action={h.action} />
                    {h.suggested_qty > 0 && <span className="text-xs text-slate-400">{h.suggested_qty} sh</span>}
                  </div>
                </td>
                <td className="px-4 py-3 tabular-nums text-xs text-rose-300">
                  {h.stop_loss ? fmtINR(h.stop_loss, 0) : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Update manual CSV */}
      <form onSubmit={handleImport} className="rounded-xl border border-line bg-panel p-5 space-y-3">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-white">
          <Upload className="h-4 w-4 text-sky-400" />
          Update Manual Portfolio CSV (until you connect Fyers / Zerodha)
        </h3>
        <textarea
          rows={4}
          value={csvText}
          onChange={(e) => setCsvText(e.target.value)}
          placeholder={SAMPLE_CSV}
          className="w-full rounded-lg border border-line bg-ink p-3 font-mono text-xs text-slate-200 placeholder-slate-600 focus:border-sky-500 focus:outline-none"
        />
        <div className="flex items-center gap-3">
          <button
            type="submit"
            className="rounded-lg bg-sky-500 px-3.5 py-1.5 text-sm font-semibold text-ink hover:bg-sky-400"
          >
            Import CSV
          </button>
          {msg && <span className="text-xs text-slate-300">{msg}</span>}
        </div>
      </form>
    </div>
  )
}
