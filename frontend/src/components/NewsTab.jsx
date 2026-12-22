import React, { useState } from 'react'

export function NewsTab({ news = [] }) {
  const [scope, setScope] = useState('ALL')
  const filtered = scope === 'ALL' ? news : news.filter((n) => n.scope === scope)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {[
          ['ALL', 'All Feeds'],
          ['INDIA_LOCAL', 'India Local'],
          ['GLOBAL', 'Global Macro / News'],
          ['CORPORATE_FILING', 'NSE Filings'],
        ].map(([k, label]) => (
          <button
            key={k}
            onClick={() => setScope(k)}
            className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
              scope === k ? 'border-sky-400 bg-sky-500/20 text-sky-200' : 'border-line bg-panel text-slate-400 hover:text-white'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="grid gap-3">
        {filtered.map((n, i) => (
          <div key={i} className="rounded-xl border border-line bg-panel p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2">
                <span className="rounded bg-slate-800 px-2 py-0.5 font-medium text-slate-300">
                  {n.scope.replace('_', ' ')}
                </span>
                {n.symbol && (
                  <span className="rounded bg-sky-500/15 px-2 py-0.5 font-semibold text-sky-300">
                    {n.symbol}
                  </span>
                )}
                <span className="text-slate-500">{n.source}</span>
              </div>
              <span className={`font-semibold tabular-nums ${n.sentiment_score > 0 ? 'text-emerald-300' : n.sentiment_score < 0 ? 'text-rose-300' : 'text-slate-400'}`}>
                Sentiment {n.sentiment_score > 0 ? '+' : ''}{n.sentiment_score}
              </span>
            </div>
            <h3 className="mt-2 text-sm font-semibold text-white">{n.title}</h3>
            {n.summary && <p className="mt-1 text-xs text-slate-400">{n.summary}</p>}
          </div>
        ))}
      </div>
    </div>
  )
}
