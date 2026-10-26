import {
  ResponsiveContainer, BarChart, Bar, Cell,
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
} from 'recharts'
import { fmtCompact, fmtInt } from '../lib/format'

/**
 * Set-level analytics for the glance strip. Purely client-side: everything
 * is computed from the papers already on screen, so the backend stays
 * untouched. Loaded lazily -- recharts is heavy and most visits stop at
 * the strip itself.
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

// Must stay equal to MAX_CLUSTERS in backend/app/insights.py and the
// CLUSTER_VARS length in GlanceStrip.jsx.
const CLUSTER_COUNT = 8

function shortName(name, max = 16) {
  return name.length > max ? `${name.slice(0, max - 1)}…` : name
}

export default function GlanceCharts({ rows, papers }) {
  if (!rows?.length) return null

  // --cluster-1..8 exists to match MAX_CLUSTERS=8 on the server and
  // CLUSTER_VARS in GlanceStrip. `% 7` here would hand the eighth field the
  // first field's colour.
  const fieldData = rows.map((row, index) => ({
    name: shortName(row.name),
    papers: row.papers.length,
    fill: row.isOther ? 'var(--ink-3)' : `var(--cluster-${(index % CLUSTER_COUNT) + 1})`,
  }))

  const byYear = new Map()
  for (const paper of papers || []) {
    if (!paper.year) continue
    if (!byYear.has(paper.year)) byYear.set(paper.year, { year: paper.year, citations: 0, papers: 0 })
    const entry = byYear.get(paper.year)
    entry.citations += paper.cited_by_count || 0
    entry.papers += 1
  }
  const yearData = [...byYear.values()].sort((a, b) => a.year - b.year)
  const maxCites = Math.max(0, ...yearData.map((d) => d.citations))

  return (
    <>
      <div className="min-w-0 p-3 bg-surface border border-rule rounded-md" role="group" aria-label="Papers by research field">
        <h3 className="micro mb-2">Papers by field</h3>
        <ResponsiveContainer width="100%" height={160}>
          <BarChart data={fieldData} margin={{ top: 4, right: 4, left: -24, bottom: 0 }} accessibilityLayer>
            <CartesianGrid stroke="var(--rule)" vertical={false} strokeDasharray="3 3" />
            <XAxis
              dataKey="name"
              tick={{ fill: 'var(--ink-3)', fontSize: 10 }}
              tickLine={false}
              axisLine={{ stroke: 'var(--rule)' }}
              interval={fieldData.length <= 8 ? 0 : 'preserveStartEnd'}
              angle={-20}
              textAnchor="end"
              height={44}
            />
            <YAxis
              tick={{ fill: 'var(--ink-3)', fontSize: 10 }}
              tickLine={false}
              axisLine={false}
              allowDecimals={false}
            />
            <Tooltip
              contentStyle={tooltipStyle}
              itemStyle={{ color: 'var(--ink-2)' }}
              labelStyle={{ color: 'var(--foreground)', fontWeight: 600 }}
              cursor={{ fill: 'var(--accent-wash)' }}
              formatter={(v) => fmtInt(v)}
            />
            <Bar dataKey="papers" radius={[4, 4, 0, 0]} maxBarSize={36}>
              {fieldData.map((entry, i) => (
                <Cell key={i} fill={entry.fill} fillOpacity={0.85} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="min-w-0 p-3 bg-surface border border-rule rounded-md" role="group" aria-label="Citations over time">
        <h3 className="micro mb-2">Citations over time</h3>
        {yearData.length === 0 ? (
          <p className="text-sm text-ink-3 py-6 text-center">No publication years.</p>
        ) : (
        <ResponsiveContainer width="100%" height={160}>
          <LineChart data={yearData} margin={{ top: 4, right: 8, left: -12, bottom: 0 }} accessibilityLayer>
            <CartesianGrid stroke="var(--rule)" vertical={false} strokeDasharray="3 3" />
            <XAxis
              dataKey="year"
              tick={{ fill: 'var(--ink-3)', fontSize: 10 }}
              tickLine={false}
              axisLine={{ stroke: 'var(--rule)' }}
              angle={-30}
              textAnchor="end"
              height={40}
              interval="preserveStartEnd"
            />
            <YAxis
              tick={{ fill: 'var(--ink-3)', fontSize: 10 }}
              tickLine={false}
              axisLine={false}
              domain={[0, Math.max(1, maxCites)]}
              tickFormatter={(v) => fmtCompact(v)}
            />
            <Tooltip
              contentStyle={tooltipStyle}
              itemStyle={{ color: 'var(--ink-2)' }}
              labelStyle={{ color: 'var(--foreground)', fontWeight: 600 }}
              cursor={{ stroke: 'var(--rule-strong)' }}
              formatter={(v) => fmtCompact(v)}
            />
            <Line
              type="monotone"
              dataKey="citations"
              stroke="var(--accent)"
              strokeWidth={2}
              dot={{ r: 2.5, fill: 'var(--accent)', strokeWidth: 0 }}
              activeDot={{ r: 4, fill: 'var(--accent-hover)', strokeWidth: 0 }}
            />
          </LineChart>
        </ResponsiveContainer>
        )}
        {yearData.length > 0 && maxCites === 0 && (
          <p className="text-xs text-ink-3 mt-2 text-center">No citation data for this set.</p>
        )}
      </div>
    </>
  )
}
