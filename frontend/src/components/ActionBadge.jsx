import React from 'react'

const STYLES = {
  BUY: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
  ADD: 'bg-teal-500/15 text-teal-300 border-teal-500/35',
  HOLD: 'bg-sky-500/15 text-sky-300 border-sky-500/35',
  TRIM: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  SELL: 'bg-rose-500/15 text-rose-300 border-rose-500/35',
  WAIT: 'bg-slate-500/15 text-slate-300 border-slate-500/35',
  AVOID: 'bg-red-600/20 text-red-300 border-red-500/40',
}

export function ActionBadge({ action }) {
  const cls = STYLES[action] || STYLES.WAIT
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-semibold tracking-wide ${cls}`}>
      {action}
    </span>
  )
}

export function GateStatusPill({ status }) {
  const cls =
    status === 'PASS'
      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
      : status === 'FAIL'
        ? 'bg-rose-500/15 text-rose-300 border-rose-500/30'
        : 'bg-amber-500/15 text-amber-300 border-amber-500/30'
  return (
    <span className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-semibold ${cls}`}>
      {status}
    </span>
  )
}
