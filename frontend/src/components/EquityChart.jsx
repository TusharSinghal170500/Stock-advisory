import React from 'react'

export function EquityChart({ curve = [] }) {
  if (!curve || curve.length < 5) {
    return (
      <div className="flex h-36 items-center justify-center rounded-lg border border-line bg-ink text-xs text-slate-500">
        No equity curve available.
      </div>
    )
  }

  const W = 540
  const H = 140
  const padL = 10
  const padR = 54
  const padT = 12
  const padB = 20
  const plotW = W - padL - padR
  const plotH = H - padT - padB

  const vals = curve.map((p) => p.equity)
  const minV = Math.min(...vals) * 0.99
  const maxV = Math.max(...vals) * 1.01
  const span = Math.max(maxV - minV, 1)
  const x = (i) => padL + (i / Math.max(curve.length - 1, 1)) * plotW
  const y = (v) => padT + (1 - (v - minV) / span) * plotH

  const d = curve
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${x(i).toFixed(1)} ${y(p.equity).toFixed(1)}`)
    .join(' ')
  const positive = vals[vals.length - 1] >= vals[0]
  const stroke = positive ? '#34d399' : '#fb7185'

  return (
    <div className="rounded-lg border border-line bg-ink p-3">
      <div className="mb-1 flex items-center justify-between text-xs text-slate-400">
        <span>Backtest Equity Curve (₹1,00,000 start, after Indian costs)</span>
        <span className={positive ? 'text-emerald-300 tabular-nums' : 'text-rose-300 tabular-nums'}>
          ₹{vals[vals.length - 1].toLocaleString('en-IN', { maximumFractionDigits: 0 })}
        </span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-36 w-full">
        <line x1={padL} x2={W - padR} y1={y(vals[0])} y2={y(vals[0])} stroke="#334155" strokeDasharray="3 3" />
        <path d={d} fill="none" stroke={stroke} strokeWidth="1.8" />
        <text x={W - padR + 6} y={y(maxV) + 10} fill="#64748b" fontSize="9" className="tabular-nums">
          {(maxV / 1000).toFixed(0)}k
        </text>
        <text x={W - padR + 6} y={y(minV)} fill="#64748b" fontSize="9" className="tabular-nums">
          {(minV / 1000).toFixed(0)}k
        </text>
        <text x={padL} y={H - 4} fill="#64748b" fontSize="9">{curve[0].date}</text>
        <text x={W - padR - 54} y={H - 4} fill="#64748b" fontSize="9">{curve[curve.length - 1].date}</text>
      </svg>
    </div>
  )
}
