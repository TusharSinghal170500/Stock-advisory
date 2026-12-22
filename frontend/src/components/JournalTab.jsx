import React, { useState } from 'react'
import { BookmarkPlus } from 'lucide-react'
import { ActionBadge } from './ActionBadge.jsx'
import { api, fmtINR } from '../lib/api.js'

export function JournalTab({ entries = [], onRefresh }) {
  const [msg, setMsg] = useState('')

  async function handleSnapshot() {
    const res = await api.snapshotJournal()
    setMsg(`Logged ${res.saved_count} recommendation(s) to SQLite journal.`)
    onRefresh()
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-panel p-4">
        <div>
          <h2 className="text-sm font-semibold text-white">Recommendation & Outcome Journal</h2>
          <p className="text-xs text-slate-400">
            Save daily advisory snapshots to measure real hit rate over time with zero look-ahead bias.
          </p>
        </div>
        <button
          onClick={handleSnapshot}
          className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3.5 py-1.5 text-sm font-semibold text-ink hover:bg-sky-400"
        >
          <BookmarkPlus className="h-4 w-4" /> Save Snapshot
        </button>
      </div>
      {msg && <p className="text-xs text-emerald-300">{msg}</p>}

      <div className="overflow-x-auto rounded-xl border border-line bg-panel">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-line uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Symbol</th>
              <th className="px-4 py-3">Action</th>
              <th className="px-4 py-3 text-right">LTP</th>
              <th className="px-4 py-3 text-right">Qty</th>
              <th className="px-4 py-3 text-right">Stop</th>
              <th className="px-4 py-3 text-right">T1</th>
              <th className="px-4 py-3">Outcome</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line/60">
            {entries.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                  No snapshots logged yet. Click &ldquo;Save Snapshot&rdquo; to record today&rsquo;s watchlist advice.
                </td>
              </tr>
            ) : (
              entries.map((row) => (
                <tr key={row.id}>
                  <td className="px-4 py-3 tabular-nums text-slate-400">{row.created_at.slice(0, 10)}</td>
                  <td className="px-4 py-3 font-bold text-white">{row.symbol}</td>
                  <td className="px-4 py-3"><ActionBadge action={row.action} /></td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-200">{fmtINR(row.ltp, 2)}</td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-200">{row.suggested_qty}</td>
                  <td className="px-4 py-3 text-right tabular-nums text-rose-300">{fmtINR(row.stop_loss, 0)}</td>
                  <td className="px-4 py-3 text-right tabular-nums text-emerald-300">{fmtINR(row.target_1, 0)}</td>
                  <td className="px-4 py-3 text-slate-400">{row.outcome || 'OPEN'}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
