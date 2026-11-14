import {
  ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip,
} from 'recharts'
import { fmtCompact, fmtInt } from '../lib/format'

/**
 * Secondary views for the glance strip, computed client-side from the papers
 * already on screen. Lazy-loaded: recharts is heavy and most visits stop at
 * the constellation itself.
 */

const tooltipStyle = {
  background: 'var(--popover)',
  border: '1px solid var(--rule-strong)',
  borderRadius: 'var(--radius-md)',
  boxShadow: 'var(--elev-pop)',
  color: 'var(--foreground)',
  fontSize: 12,
  padding: '6px 10px',
}

const axis = { tick: { fill: 'var(--ink-3)', fontSize: 10 }, tickLine: false }

export default function GlanceCharts({ rows, papers }) {
  if (!rows?.length) return null

  const years = (papers || []).map((p) => p.year).filter(Boolean)
  if (!years.length) {
    return <p className="col-span-full text-sm text-ink-3 py-6 text-center">No publication years.</p>
  }
  const min = Math.min(...years)
  const max = Math.max(...years)

  // One entry per year, zero-filled, so the river never jumps across gaps.
  const data = []
  const index = new Map()
  for (let y = min; y <= max; y++) {
    const entry = { year: y, citations: 0, papers: 0 }
    rows.forEach((_, i) => { entry[`r${i}`] = 0 })
    index.set(y, entry)
    data.push(entry)
  }
  rows.forEach((row, i) => {
    for (const p of row.papers) {
      const entry = p.year && index.get(p.year)
      if (!entry) continue
      entry[`r${i}`] += 1
      entry.papers += 1
      entry.citations += p.cited_by_count || 0
    }
  })
  const anyCites = data.some((d) => d.citations > 0)

  return (
    <>
      <div className="min-w-0 p-3 bg-surface border border-rule rounded-md" role="group" aria-label="Field river: how the mix of fields shifts by year">
        <h3 className="micro mb-1">Field river</h3>
        <p className="text-xs text-ink-3 mb-2">How the mix of fields shifts year by year.</p>
        <ResponsiveContainer width="100%" height={180}>
          <AreaChart data={data} stackOffset="wiggle" margin={{ top: 4, right: 4, left: 4, bottom: 0 }} accessibilityLayer>
            <XAxis dataKey="year" {...axis} axisLine={{ stroke: 'var(--rule)' }} interval="preserveStartEnd" minTickGap={18} />
            <YAxis hide />
            <Tooltip
              contentStyle={tooltipStyle}
              itemStyle={{ color: 'var(--ink-2)', padding: 0 }}
              labelStyle={{ color: 'var(--foreground)', fontWeight: 600 }}
              formatter={(v, name) => (v ? [fmtInt(v), name] : [null, null])}
            />
            {rows.map((row, i) => (
              <Area
                key={row.name}
                type="monotone"
                dataKey={`r${i}`}
                name={row.name}
                stackId="river"
                stroke={row.color}
                strokeWidth={1}
                fill={row.color}
                fillOpacity={0.55}
                isAnimationActive
              />
            ))}
          </AreaChart>
        </ResponsiveContainer>
      </div>

      <div className="min-w-0 p-3 bg-surface border border-rule rounded-md" role="group" aria-label="Citation gravity by publication year">
        <h3 className="micro mb-1">Citation gravity</h3>
        <p className="text-xs text-ink-3 mb-2">Citations held by papers from each year.</p>
        {anyCites ? (
          <ResponsiveContainer width="100%" height={180}>
            <AreaChart data={data} margin={{ top: 4, right: 8, left: -12, bottom: 0 }} accessibilityLayer>
              <defs>
                <linearGradient id="gravity" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--accent)" stopOpacity={0.45} />
                  <stop offset="100%" stopColor="var(--accent)" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="var(--rule)" vertical={false} strokeDasharray="3 3" />
              <XAxis dataKey="year" {...axis} axisLine={{ stroke: 'var(--rule)' }} interval="preserveStartEnd" minTickGap={18} />
              <YAxis {...axis} axisLine={false} tickFormatter={(v) => fmtCompact(v)} />
              <Tooltip
                contentStyle={tooltipStyle}
                itemStyle={{ color: 'var(--ink-2)' }}
                labelStyle={{ color: 'var(--foreground)', fontWeight: 600 }}
                cursor={{ stroke: 'var(--rule-strong)' }}
                formatter={(v, name) => [fmtCompact(v), name === 'citations' ? 'citations' : 'papers']}
              />
              <Area type="monotone" dataKey="citations" stroke="var(--accent)" strokeWidth={2} fill="url(#gravity)" />
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <p className="text-sm text-ink-3 py-6 text-center">No citation data for this set.</p>
        )}
      </div>
    </>
  )
}
