import React, { useState } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import { ActionBadge, GateStatusPill } from './ActionBadge.jsx'
import { api, fmtINR, fmtPct } from '../lib/api.js'

export function WatchlistTab({ cards = [], onSelectCard, onRefresh }) {
  const [symbol, setSymbol] = useState('')
  const [sector, setSector] = useState('General')
  const [template, setTemplate] = useState('NON_FINANCIAL')
  const [filter, setFilter] = useState('ALL')
  const [err, setErr] = useState('')

  const filtered = filter === 'ALL' ? cards : cards.filter((c) => c.action === filter)

  async function handleAdd(e) {
    e.preventDefault()
    setErr('')
    if (!symbol.trim()) return
    try {
      await api.addWatchlistItem({ symbol: symbol.trim().toUpperCase(), sector, template })
      setSymbol('')
      onRefresh()
    } catch (error) {
      setErr(error.message)
    }
  }

  async function handleRemove(sym, e) {
    e.stopPropagation()
    await api.removeWatchlistItem(sym)
    onRefresh()
  }

  return (
    <div className="space-y-4">
      <form onSubmit={handleAdd} className="flex flex-wrap items-end gap-3 rounded-xl border border-line bg-panel p-4">
        <div>
          <label className="block text-[11px] uppercase tracking-wider text-slate-400">Add Symbol</label>
          <input
            value={symbol}
            onChange={(e) => setSymbol(e.target.value)}
            placeholder="e.g. TATAMOTORS"
            className="mt-1 w-40 rounded-lg border border-line bg-ink px-3 py-1.5 text-sm text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-[11px] uppercase tracking-wider text-slate-400">Sector</label>
          <input
            value={sector}
            onChange={(e) => setSector(e.target.value)}
            className="mt-1 w-36 rounded-lg border border-line bg-ink px-3 py-1.5 text-sm text-white focus:border-sky-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="block text-[11px] uppercase tracking-wider text-slate-400">Model</label>
          <select
            value={template}
            onChange={(e) => setTemplate(e.target.value)}
            className="mt-1 rounded-lg border border-line bg-ink px-3 py-1.5 text-sm text-white focus:border-sky-500 focus:outline-none"
          >
            <option value="NON_FINANCIAL">Non-Financial</option>
            <option value="BANK_NBFC">Bank / NBFC</option>
          </select>
        </div>
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-1.5 text-sm font-semibold text-ink hover:bg-sky-400"
        >
          <Plus className="h-4 w-4" /> Add to Watchlist
        </button>
        {err && <span className="text-xs text-rose-400">{err}</span>}
      </form>

      <div className="flex flex-wrap gap-2">
        {['ALL', 'BUY', 'ADD', 'TRIM', 'SELL', 'HOLD', 'WAIT', 'AVOID'].map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`rounded-lg border px-2.5 py-1 text-xs font-medium ${
              filter === f ? 'border-sky-400 bg-sky-500/20 text-sky-200' : 'border-line bg-panel text-slate-400 hover:text-white'
            }`}
          >
            {f}
          </button>
        ))}
      </div>

      <div className="overflow-x-auto rounded-xl border border-line bg-panel">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-xs uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">Stock</th>
              <th className="px-4 py-3">LTP</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3 text-right">Qty</th>
              <th className="px-4 py-3">Entry Zone</th>
              <th className="px-4 py-3 text-right">Stop / T1</th>
              <th className="px-4 py-3">6 Gates</th>
              <th className="px-4 py-3 text-right">Win %</th>
              <th className="px-4 py-3 text-right">Score</th>
              <th className="px-2 py-3" />
            </tr>
          </thead>
          <tbody className="divide-y divide-line/60">
            {filtered.map((c) => (
              <tr
                key={c.symbol}
                onClick={() => onSelectCard(c)}
                className="cursor-pointer transition hover:bg-card"
              >
                <td className="px-4 py-3">
                  <div className="font-bold text-white">{c.symbol}</div>
                  <div className="text-xs text-slate-400">{c.sector}</div>
                </td>
                <td className="px-4 py-3 tabular-nums">
                  <div className="text-white">{fmtINR(c.ltp, 2)}</div>
                  <div className={`text-xs ${c.day_change_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                    {fmtPct(c.day_change_pct)}
                  </div>
                </td>
                <td className="px-4 py-3"><ActionBadge action={c.action} /></td>
                <td className="px-4 py-3 text-right tabular-nums font-semibold text-white">
                  {c.sizing.suggested_qty > 0 ? `${c.sizing.suggested_qty}` : '—'}
                </td>
                <td className="px-4 py-3 tabular-nums text-xs text-slate-300">
                  {fmtINR(c.sizing.entry_low, 0)}–{fmtINR(c.sizing.entry_high, 0)}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-xs">
                  <div className="text-rose-300">{fmtINR(c.sizing.stop_loss, 0)}</div>
                  <div className="text-emerald-300">{fmtINR(c.sizing.target_1, 0)}</div>
                </td>
                <td className="px-4 py-3">
                  <div className="flex gap-1">
                    {c.gates.map((g, i) => (
                      <GateStatusPill key={i} status={g.status === 'PASS' ? 'PASS' : g.status === 'FAIL' ? 'FAIL' : 'WARN'} />
                    ))}
                  </div>
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-xs text-slate-300">
                  {c.backtest.win_rate_pct}%
                </td>
                <td className={`px-4 py-3 text-right tabular-nums font-semibold ${c.composite_score >= 25 ? 'text-emerald-300' : c.composite_score <= -20 ? 'text-rose-300' : 'text-slate-200'}`}>
                  {c.composite_score > 0 ? '+' : ''}{c.composite_score}
                </td>
                <td className="px-2 py-3 text-right">
                  <button
                    onClick={(e) => handleRemove(c.symbol, e)}
                    className="rounded p-1.5 text-slate-500 hover:bg-slate-800 hover:text-rose-400"
                    title="Remove from watchlist"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
