import React from 'react'
import { ShieldCheck, Lock } from 'lucide-react'

export function BrokersTab({ brokers }) {
  if (!brokers) return null
  return (
    <div className="space-y-5">
      <div className="flex items-start gap-3 rounded-xl border border-emerald-500/35 bg-emerald-500/10 p-4">
        <ShieldCheck className="mt-0.5 h-5 w-5 text-emerald-300 shrink-0" />
        <div>
          <h2 className="text-sm font-semibold text-emerald-200">
            Read-Only Architecture Enforced
          </h2>
          <p className="mt-1 text-xs text-emerald-100/80">
            Order execution methods (<code className="rounded bg-black/30 px-1">place_order</code>,{' '}
            <code className="rounded bg-black/30 px-1">modify_order</code>,{' '}
            <code className="rounded bg-black/30 px-1">cancel_order</code>) do not exist in this codebase.
            Automated tests verify that brokers can only read funds, holdings, quotes, and historical candles.
          </p>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {(brokers.adapters || []).map((a) => (
          <div key={a.id} className="rounded-xl border border-line bg-panel p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold text-white">{a.name}</span>
              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                  a.status === 'ACTIVE' || a.status === 'CONNECTED'
                    ? 'bg-emerald-500/20 text-emerald-300'
                    : 'bg-slate-700/60 text-slate-300'
                }`}
              >
                {a.status}
              </span>
            </div>
            <p className="mt-2 text-xs text-slate-400">{a.notes}</p>
            <div className="mt-4 inline-flex items-center gap-1 text-[11px] text-slate-400">
              <Lock className="h-3 w-3" /> Read-only scope
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
