import React from 'react'

export function PriceChart({ series = [], zones = [], sizing }) {
  if (!series || series.length < 5) {
    return (
      <div className="flex h-60 items-center justify-center rounded-lg border border-line bg-ink text-sm text-slate-500">
        Insufficient candle history to render chart.
      </div>
    )
  }

  const W = 720
  const H = 260
  const padL = 12
  const padR = 64
  const padT = 16
  const padB = 24
  const plotW = W - padL - padR
  const plotH = H - padT - padB

  const refPrices = []
  series.forEach((d) => {
    refPrices.push(d.low, d.high)
    if (d.ema20) refPrices.push(d.ema20)
    if (d.ema50) refPrices.push(d.ema50)
  })
  if (sizing) {
    if (sizing.stop_loss > 0) refPrices.push(sizing.stop_loss)
    if (sizing.target_1 > 0) refPrices.push(sizing.target_1)
  }
  const minP = Math.min(...refPrices) * 0.985
  const maxP = Math.max(...refPrices) * 1.015
  const span = Math.max(maxP - minP, 1)

  const x = (i) => padL + (i / Math.max(series.length - 1, 1)) * plotW
  const y = (p) => padT + (1 - (p - minP) / span) * plotH

  const linePath = (key) => {
    let d = ''
    series.forEach((pt, i) => {
      const val = pt[key]
      if (val === null || val === undefined) return
      d += `${d ? 'L' : 'M'} ${x(i).toFixed(1)} ${y(val).toFixed(1)} `
    })
    return d
  }

  const closePath = linePath('close')
  const areaPath = `${closePath} L ${x(series.length - 1).toFixed(1)} ${(padT + plotH).toFixed(1)} L ${x(0).toFixed(1)} ${(padT + plotH).toFixed(1)} Z`

  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => minP + span * t)

  return (
    <div className="rounded-lg border border-line bg-ink p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
        <span className="font-medium text-slate-200">Price, EMAs, S/R Zones & Entry/Stop/T1</span>
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex items-center gap-1"><span className="h-0.5 w-3 bg-sky-400" /> Close</span>
          <span className="flex items-center gap-1"><span className="h-0.5 w-3 bg-amber-400" /> EMA20</span>
          <span className="flex items-center gap-1"><span className="h-0.5 w-3 bg-violet-400" /> EMA50</span>
          <span className="flex items-center gap-1"><span className="h-0.5 w-3 bg-rose-400" /> Stop</span>
          <span className="flex items-center gap-1"><span className="h-0.5 w-3 bg-emerald-400" /> T1</span>
        </div>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-64 w-full">
        <defs>
          <linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={padL} x2={W - padR} y1={y(t)} y2={y(t)} stroke="#1e293b" strokeDasharray="3 3" />
            <text x={W - padR + 6} y={y(t) + 3} fill="#64748b" fontSize="10" className="tabular-nums">
              {t.toFixed(0)}
            </text>
          </g>
        ))}

        {/* Entry band */}
        {sizing && sizing.entry_low > 0 && sizing.entry_high > 0 && (
          <rect
            x={padL}
            y={y(sizing.entry_high)}
            width={plotW}
            height={Math.max(2, y(sizing.entry_low) - y(sizing.entry_high))}
            fill="#38bdf8"
            fillOpacity="0.10"
          />
        )}

        {/* S/R zones */}
        {zones.slice(0, 4).map((z, i) => (
          <line
            key={i}
            x1={padL}
            x2={W - padR}
            y1={y(z.price)}
            y2={y(z.price)}
            stroke={z.kind === 'SUPPORT' ? '#10b981' : '#f59e0b'}
            strokeOpacity="0.35"
            strokeDasharray="5 5"
          />
        ))}

        {/* Stop & Target 1 */}
        {sizing && sizing.stop_loss > 0 && (
          <line
            x1={padL}
            x2={W - padR}
            y1={y(sizing.stop_loss)}
            y2={y(sizing.stop_loss)}
            stroke="#fb7185"
            strokeWidth="1.2"
            strokeDasharray="4 3"
          />
        )}
        {sizing && sizing.target_1 > 0 && (
          <line
            x1={padL}
            x2={W - padR}
            y1={y(sizing.target_1)}
            y2={y(sizing.target_1)}
            stroke="#34d399"
            strokeWidth="1.2"
            strokeDasharray="4 3"
          />
        )}

        <path d={areaPath} fill="url(#priceFill)" />
        <path d={closePath} fill="none" stroke="#38bdf8" strokeWidth="1.8" />
        <path d={linePath('ema20')} fill="none" stroke="#fbbf24" strokeWidth="1.2" strokeOpacity="0.9" />
        <path d={linePath('ema50')} fill="none" stroke="#a78bfa" strokeWidth="1.2" strokeOpacity="0.9" />

        <text x={padL} y={H - 6} fill="#64748b" fontSize="10">{series[0].date}</text>
        <text x={W - padR - 56} y={H - 6} fill="#64748b" fontSize="10">{series[series.length - 1].date}</text>
      </svg>
    </div>
  )
}
