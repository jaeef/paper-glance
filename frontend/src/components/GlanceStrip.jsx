import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { BarChart3, Crown, Flame, Sparkles, X } from 'lucide-react'
import { useMeasure } from '../lib/hooks'
import { fmtInt, fmtCompact } from '../lib/format'
import { Badge } from './ui/badge'
import { Disclosure } from './ui/controls'

const GlanceCharts = lazy(() => import('./GlanceCharts'))

const AXIS_H = 22
const PAD_R = 12
const MIN_ROW_H = 38
const MAX_ROW_H = 92
// Six named fields, then everything else in one row, so no paper ever falls
// off the chart (the old strip sliced to eight rows and silently dropped the rest).
const NAMED_ROWS = 6
const RECENT_YEARS = 3

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v))
const short = (s, n) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)

function niceTicks(min, max, count = 7) {
  const span = Math.max(1, max - min)
  const raw = span / count
  const mag = Math.pow(10, Math.floor(Math.log10(raw)))
  const step = Math.max(1, [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) || mag * 10)
  const ticks = []
  for (let t = Math.ceil(min / step) * step; t <= max; t += step) ticks.push(Math.round(t))
  return ticks
}

/** Smooth closed area through (x, y) points, Catmull-Rom converted to Bézier. */
function ridgePath(points, base) {
  if (points.length === 0) return ''
  const p = points
  let d = `M${p[0][0]},${base} L${p[0][0]},${p[0][1]}`
  for (let i = 0; i < p.length - 1; i++) {
    const a = p[i - 1] || p[i]
    const b = p[i]
    const c = p[i + 1]
    const e = p[i + 2] || c
    const c1y = Math.min(base, b[1] + (c[1] - a[1]) / 6)
    const c2y = Math.min(base, c[1] - (e[1] - b[1]) / 6)
    d += ` C${b[0] + (c[0] - a[0]) / 6},${c1y} ${c[0] - (e[0] - b[0]) / 6},${c2y} ${c[0]},${c[1]}`
  }
  return `${d} L${p[p.length - 1][0]},${base} Z`
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/**
 * Time axis that adapts to the set. A literature spread over decades reads by
 * year; a fast field like LLMs, where nearly everything is from the last two
 * years, needs quarters or months or it collapses into a few blobs. The axis
 * is trimmed to the first and last occupied bin.
 */
export function makeTimeline(papers) {
  const years = papers.map((p) => p.year).filter(Boolean)
  if (!years.length) return null
  const y0 = Math.min(...years)
  const span = Math.max(...years) - y0 + 1
  const bpy = span <= 3 ? 12 : span <= 8 ? 4 : 1
  const absOf = (p) => {
    if (!p.year) return null
    const m = /^(\d{4})-(\d{2})/.exec(p.publication_date || '')
    // A bare year, or the YYYY-01-01 placeholder many sources emit for one,
    // has no position inside the year: centre it rather than pile it on January.
    const known = m && Number(m[1]) === p.year && !(p.publication_date || '').startsWith(`${p.year}-01-01`)
    const month = known ? Number(m[2]) - 1 : 5.5
    return Math.floor((p.year - y0 + month / 12) * bpy)
  }
  const abs = papers.map(absOf).filter((b) => b != null)
  const first = Math.min(...abs)
  const nBins = Math.max(...abs) - first + 1
  const binOf = (p) => {
    const b = absOf(p)
    return b == null ? null : b - first
  }
  const yearAt = (b) => y0 + Math.floor((b + first) / bpy)
  const label = (b) => {
    const a = b + first
    if (bpy === 1) return `${yearAt(b)}`
    return bpy === 4 ? `Q${(a % 4) + 1} ${yearAt(b)}` : `${MONTHS[a % 12]} ${yearAt(b)}`
  }
  const isYearStart = (b) => (b + first) % bpy === 0
  const recentBins = bpy === 1 ? RECENT_YEARS : Math.max(1, Math.round(nBins / 3))
  const cutBin = nBins - recentBins > 0 ? nBins - recentBins : null
  const unit = bpy === 1 ? 'year' : bpy === 4 ? 'quarter' : 'month'
  return { bpy, nBins, binOf, label, yearAt, isYearStart, cutBin, unit }
}

/** Group papers into chart rows, with momentum and the row's most-cited paper. */
function buildRows(papers, tl) {
  const named = new Map()
  const none = []
  for (const paper of papers) {
    const key = (paper.subfield || '').trim()
    if (!key) none.push(paper)
    else {
      if (!named.has(key)) named.set(key, [])
      named.get(key).push(paper)
    }
  }
  const cites = (group) => group.reduce((s, p) => s + (p.cited_by_count || 0), 0)
  const sorted = [...named.entries()].sort(
    (a, b) => b[1].length - a[1].length || cites(b[1]) - cites(a[1]),
  )
  const rows = sorted.slice(0, NAMED_ROWS).map(([name, group], i) => ({
    name, papers: group, color: `var(--cluster-${i + 1})`, kind: 'field',
  }))
  const rest = sorted.slice(NAMED_ROWS)
  if (rest.length) {
    rows.push({
      name: rest.length === 1 ? rest[0][0] : `${rest.length} other fields`,
      papers: rest.flatMap(([, g]) => g),
      color: 'var(--cluster-8)',
      kind: rest.length === 1 ? 'field' : 'other',
    })
  }
  if (none.length) rows.push({ name: 'Unclassified', papers: none, color: 'var(--ink-3)', kind: 'none' })

  // Momentum: does this row hold a bigger share of the last few years than of
  // the years before? Shares, not counts, so a growing search corpus does not
  // make every field look like it is rising.
  const cut = tl?.cutBin ?? null
  const isRecent = (p) => tl.binOf(p) >= cut
  const dated = papers.filter((p) => p.year)
  const recentTotal = cut == null ? 0 : dated.filter(isRecent).length
  const olderTotal = dated.length - recentTotal

  for (const row of rows) {
    row.citations = cites(row.papers)
    row.landmark = row.papers.reduce(
      (best, p) => ((p.cited_by_count || 0) > (best?.cited_by_count || 0) ? p : best),
      null,
    )
    row.trend = null
    if (row.kind === 'none' || recentTotal < 5 || olderTotal < 5) continue
    const recent = row.papers.filter((p) => p.year && isRecent(p)).length
    const older = row.papers.filter((p) => p.year && !isRecent(p)).length
    const shareR = recent / recentTotal
    const shareO = older / olderTotal
    if (recent >= 3 && (shareO === 0 || shareR > shareO * 1.3)) {
      row.trend = { dir: 'up', ratio: shareO === 0 ? Infinity : shareR / shareO }
    } else if (older >= 3 && shareR < shareO * 0.7) {
      row.trend = { dir: 'down', ratio: shareR / shareO }
    }
  }
  return { rows, cut }
}

function trendText(trend) {
  if (!trend) return null
  if (trend.dir === 'up') return trend.ratio === Infinity ? '▲ new' : `▲ ${trend.ratio.toFixed(1)}×`
  return trend.ratio === 0 ? "▼ quiet" : `▼ ${trend.ratio.toFixed(1)}×`
}

/**
 * Field constellation.
 *
 * One row per field. Each row carries a ridge (the field's own publication arc)
 * and a packed swarm of papers: x = year, size = citations. Nothing overlaps,
 * so 75 papers in one year read as 75, not one. Dragging across years or
 * clicking a field turns the chart into a lens that filters the table.
 */
export default function GlanceStrip({ papers, glance, selectedId, onSelect, onLens }) {
  const [wrapRef, width] = useMeasure()
  const svgRef = useRef(null)
  const [hover, setHover] = useState(null)
  const [chartsOpen, setChartsOpen] = useState(false)
  const [focus, setFocus] = useState(null) // row name
  const [range, setRange] = useState(null) // [from, to]
  const drag = useRef(null)

  const tl = useMemo(() => makeTimeline(papers || []), [papers])
  const { rows, cut } = useMemo(() => buildRows(papers || [], tl), [papers, tl])
  const inRange = (p) => {
    const b = p.year ? tl.binOf(p) : null
    return b != null && b >= range[0] && b <= range[1]
  }

  // A new result set starts with a clear lens.
  useEffect(() => {
    setFocus(null)
    setRange(null)
  }, [papers])

  const lensIds = useMemo(() => {
    if (!focus && !range) return null
    const pool = focus ? rows.find((r) => r.name === focus)?.papers || [] : papers || []
    const ids = new Set()
    for (const p of pool) {
      if (range && !inRange(p)) continue
      ids.add(p.id)
    }
    return ids
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus, range, rows, papers])

  const lensLabel = [
    focus,
    range && (range[0] === range[1] ? tl.label(range[0]) : `${tl.label(range[0])} – ${tl.label(range[1])}`),
  ]
    .filter(Boolean)
    .join(' · ')

  useEffect(() => {
    onLens?.(lensIds ? { ids: lensIds, label: lensLabel } : null)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lensIds])

  const maxCitations = useMemo(
    () => Math.max(0, ...(papers || []).map((p) => p.cited_by_count || 0)),
    [papers],
  )

  if (!papers?.length || !glance || width === 0) {
    return (
      <section className="mb-2 px-3 pt-2.5 pb-3 bg-surface border border-rule rounded-lg" ref={wrapRef}>
        <h2 className="text-md font-bold tracking-tight text-ink mb-2">The shape of this set</h2>
        <p className="text-sm text-ink-3">
          {papers?.length
            ? 'Measuring…'
            : 'Search to see which fields dominate, which are rising, and where citations concentrate.'}
        </p>
      </section>
    )
  }

  // Honest about dot size: if most records have no count, size means nothing.
  const citedCount = glance.papers_with_citations ?? 0
  const citationBlind =
    citedCount < (glance.paper_count || 1) * 0.5 ||
    maxCitations === 0 ||
    new Set(papers.map((p) => p.cited_by_count || 0)).size <= 1

  // ---------- geometry ----------
  const hasYears = tl != null
  const LABEL_W = width < 520 ? 116 : 196
  const innerW = Math.max(80, width - LABEL_W - PAD_R)
  const cols = hasYears ? tl.nBins : 1
  const colW = innerW / cols
  const xFor = (b) => LABEL_W + (b + 0.5) * colW

  const cellsByRow = rows.map((row) => {
    const byBin = new Map()
    for (const p of row.papers) {
      const b = p.year ? tl.binOf(p) : null
      if (b == null) continue
      if (!byBin.has(b)) byBin.set(b, [])
      byBin.get(b).push(p)
    }
    return byBin
  })
  const maxInCell = Math.max(1, ...cellsByRow.flatMap((m) => [...m.values()].map((g) => g.length)))
  // Aim for at most ~4 lines per busiest cell, then clamp to readable dot sizes.
  const cell = clamp(colW / Math.ceil(maxInCell / 4), 5.5, 15)
  const perLine = Math.max(1, Math.floor(colW / cell))
  const rMin = Math.max(1.4, cell * 0.2)
  const rMax = cell * 0.62
  const rFor = (p) => {
    if (citationBlind) return cell * 0.36
    if (p.cited_by_count == null) return rMin
    return rMin + Math.sqrt(p.cited_by_count / maxCitations) * (rMax - rMin)
  }

  let top = 0
  const layout = rows.map((row, ri) => {
    const byBin = cellsByRow[ri]
    const lines = Math.max(1, ...[...byBin.values()].map((g) => Math.ceil(g.length / perLine)))
    const gap = Math.min(cell, (MAX_ROW_H - 14) / lines)
    const h = Math.max(MIN_ROW_H, lines * gap + 16)
    const mid = top + h / 2
    const dots = []
    for (const [bin, group] of byBin) {
      const ordered = [...group].sort((a, b) => (b.cited_by_count || 0) - (a.cited_by_count || 0))
      ordered.forEach((p, k) => {
        const line = Math.floor(k / perLine)
        const inLine = Math.min(perLine, ordered.length - line * perLine)
        const pos = k % perLine
        const offset = (line % 2 ? -1 : 1) * Math.ceil(line / 2) * gap
        dots.push({ p, cx: xFor(bin) + (pos - (inLine - 1) / 2) * cell, cy: mid + offset })
      })
    }
    const base = top + h - 2
    const peak = Math.max(1, ...[...byBin.values()].map((g) => g.length))
    const pts = []
    for (let b = 0; b < cols; b++) {
      pts.push([xFor(b), base - ((byBin.get(b)?.length || 0) / peak) * (h - 6)])
    }
    const out = { row, top, h, mid, dots, ridge: hasYears && cols > 1 ? ridgePath(pts, base) : '' }
    top += h
    return out
  })
  const plotH = top
  const height = plotH + AXIS_H
  // Yearly axis: nice year ticks at bin centres. Finer axes: a line at each
  // year boundary, labelled with the year.
  const ticks = !hasYears
    ? []
    : tl.bpy === 1
      ? niceTicks(tl.yearAt(0), tl.yearAt(cols - 1)).map((y) => ({ x: xFor(y - tl.yearAt(0)), label: y }))
      : Array.from({ length: cols }, (_, b) => b)
          .filter((b) => tl.isYearStart(b))
          .map((b) => ({ x: LABEL_W + b * colW, label: tl.yearAt(b), edge: true }))

  // ---------- insights ----------
  const lead = rows.find((r) => r.kind === 'field')
  const rising = rows
    .filter((r) => r.trend?.dir === 'up')
    .sort((a, b) => b.trend.ratio - a.trend.ratio)[0]
  const landmark = citationBlind
    ? null
    : papers.reduce((b, p) => ((p.cited_by_count || 0) > (b?.cited_by_count || 0) ? p : b), null)
  let busiest = null
  if (hasYears) {
    const perBin = new Map()
    for (const p of papers) {
      const b = p.year ? tl.binOf(p) : null
      if (b != null) perBin.set(b, (perBin.get(b) || 0) + 1)
    }
    const [b, n] = [...perBin.entries()].sort((x, y) => y[1] - x[1])[0]
    busiest = [tl.label(b), n]
  }

  // ---------- brush ----------
  const yearAt = (clientX) => {
    const rect = svgRef.current.getBoundingClientRect()
    return clamp(Math.floor((clientX - rect.left - LABEL_W) / colW), 0, cols - 1)
  }
  const onPointerDown = (e) => {
    if (!hasYears || e.button !== 0) return
    const y = yearAt(e.clientX)
    drag.current = { start: y, moved: false }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  const onPointerMove = (e) => {
    if (!drag.current) return
    const y = yearAt(e.clientX)
    if (y !== drag.current.start) drag.current.moved = true
    if (drag.current.moved) setRange([Math.min(drag.current.start, y), Math.max(drag.current.start, y)])
  }
  const onPointerUp = () => {
    if (!drag.current) return
    const { start, moved } = drag.current
    drag.current = null
    // A plain click picks one year; clicking that same year again clears it.
    if (!moved) setRange((r) => (r && r[0] === start && r[1] === start ? null : [start, start]))
  }

  const inLens = (p, row) => (!focus || focus === row.name) && (!range || inRange(p))

  const summary =
    `Field constellation. ${glance.paper_count} papers` +
    (hasYears ? ` from ${tl.label(0)} to ${tl.label(cols - 1)}, by ${tl.unit}` : '') +
    `. ${rows.length} rows. Largest: ${rows[0]?.name} with ${rows[0]?.papers.length} papers.`

  let dotIndex = 0

  return (
    <section
      className="mb-3 px-4 pt-3.5 pb-4 bg-surface border border-rule rounded-lg"
      aria-labelledby="glance-heading"
      ref={wrapRef}
    >
      <div className="flex items-baseline gap-3 mb-2 flex-wrap">
        <h2 id="glance-heading" className="text-md font-bold tracking-tight text-ink">
          The shape of this set
        </h2>
        <span className="text-xs text-ink-3">
          {citationBlind ? 'dot = paper' : 'dot = paper · size = citations'} · by {tl?.unit || 'year'} · drag
          across time or click a field to filter
        </span>
        <Disclosure open={chartsOpen} onClick={() => setChartsOpen((v) => !v)} icon={BarChart3}>
          Charts
        </Disclosure>
        {citationBlind && (
          <Badge
            tone="warn"
            title={`Only ${citedCount} of ${glance.paper_count} records have a citation count. arXiv preprints usually carry no DOI, so Crossref cannot supply one.`}
          >
            citation data for {citedCount}/{glance.paper_count} only
          </Badge>
        )}
      </div>

      {/* Auto-generated readings of the set. Arithmetic only, no inference. */}
      <ul className="flex flex-wrap gap-1.5 mb-3" aria-label="Insights">
        {lead && (
          <li className="insight">
            <Crown size={12} aria-hidden style={{ color: lead.color }} />
            <b>{lead.name}</b> leads with {lead.papers.length} papers
          </li>
        )}
        {rising && (
          <li className="insight">
            <Flame size={12} aria-hidden className="text-ok" />
            <b>{rising.name}</b>{' '}
            {rising.trend.ratio === Infinity
              ? `appears only since ${tl.label(cut)}`
              : `is rising: ${(rising.trend.ratio).toFixed(1)}× its share since ${tl.label(cut)}`}
          </li>
        )}
        {busiest && (
          <li className="insight">
            <Sparkles size={12} aria-hidden className="text-primary" />
            Busiest {tl.unit} <b>{busiest[0]}</b> ({busiest[1]} papers)
          </li>
        )}
        {landmark && (
          <li className="insight">
            <button
              type="button"
              className="inline-flex items-center gap-1.5 text-left hover:underline"
              onClick={() => onSelect(landmark)}
              title={landmark.title || 'Untitled'}
            >
              <Crown size={12} aria-hidden className="text-warn" />
              Most cited: <b>{short(landmark.title || 'Untitled', 46)}</b> ({fmtCompact(landmark.cited_by_count)})
            </button>
          </li>
        )}
      </ul>

      {!hasYears ? (
        <p className="text-sm text-ink-3 py-4">No publication years reported; timeline unavailable.</p>
      ) : (
        <div style={{ position: 'relative' }}>
          <svg
            ref={svgRef}
            className="stripsvg"
            width={width}
            height={height}
            viewBox={`0 0 ${width} ${height}`}
            role="group"
            aria-label={summary}
            style={{ touchAction: 'none', userSelect: 'none' }}
          >
            {/* Brush surface: drag across years to select a range. */}
            <rect
              x={LABEL_W} y={0} width={innerW} height={plotH}
              fill="transparent"
              style={{ cursor: 'crosshair' }}
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              onPointerCancel={() => { drag.current = null }}
            />

            {ticks.map((tick) => (
              <g key={tick.label} pointerEvents="none">
                <line
                  x1={tick.x} y1={0} x2={tick.x} y2={plotH}
                  stroke={tick.edge ? 'var(--rule-hover)' : 'var(--rule)'}
                  strokeOpacity={tick.edge ? 0.5 : 1}
                  strokeDasharray={tick.edge ? undefined : '2 4'}
                />
                <text
                  x={tick.edge ? tick.x + 4 : tick.x} y={plotH + 15} textAnchor={tick.edge ? 'start' : 'middle'}
                  fill="var(--ink-3)" fontSize={10} fontFamily="var(--font-mono)"
                >
                  {tick.label}
                </text>
              </g>
            ))}

            {cut != null && (
              <g pointerEvents="none">
                <rect
                  x={xFor(cut) - colW / 2} y={0}
                  width={(cols - cut) * colW} height={plotH}
                  fill="var(--accent-wash)" opacity={0.5}
                />
                <text x={xFor(cut) - colW / 2 + 4} y={10} fill="var(--ink-3)" fontSize={9} fontWeight={600}>
                  RECENT
                </text>
              </g>
            )}

            {range && (
              <rect
                pointerEvents="none"
                x={xFor(range[0]) - colW / 2} y={0}
                width={(range[1] - range[0] + 1) * colW} height={plotH}
                fill="var(--accent)" opacity={0.12}
                stroke="var(--accent)" strokeOpacity={0.6}
              />
            )}

            {layout.map(({ row, top: rowTop, h, mid, dots, ridge }, ri) => {
              const dimRow = focus && focus !== row.name
              return (
                <g key={row.name} opacity={dimRow ? 0.28 : 1} style={{ transition: 'opacity 160ms ease' }}>
                  {ri > 0 && (
                    <line x1={0} y1={rowTop} x2={width - PAD_R} y2={rowTop} stroke="var(--rule)" pointerEvents="none" />
                  )}
                  {ridge && (
                    <path
                      d={ridge} fill={row.color} fillOpacity={0.13}
                      stroke={row.color} strokeOpacity={0.45} strokeWidth={1.25}
                      pointerEvents="none"
                    />
                  )}

                  {/* Field label doubles as a filter toggle. */}
                  <g
                    className="rowlabel"
                    role="button"
                    tabIndex={0}
                    aria-pressed={focus === row.name}
                    aria-label={`Filter to ${row.name}, ${row.papers.length} papers`}
                    onClick={() => setFocus((f) => (f === row.name ? null : row.name))}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        setFocus((f) => (f === row.name ? null : row.name))
                      }
                    }}
                    style={{ cursor: 'pointer' }}
                  >
                    <rect x={0} y={rowTop + 1} width={LABEL_W - 8} height={h - 2} rx={6}
                      fill={focus === row.name ? 'var(--accent-wash)' : 'transparent'} />
                    <rect x={4} y={mid - 9} width={3} height={18} rx={1.5} fill={row.color} />
                    <text x={13} y={mid - 4} dominantBaseline="middle"
                      fill="var(--ink)" fontSize={11.5} fontWeight={600} fontFamily="var(--font-sans)">
                      {short(row.name, width < 520 ? 14 : 24)}
                    </text>
                    <text x={13} y={mid + 9} dominantBaseline="middle"
                      fill="var(--ink-3)" fontSize={9.5} fontFamily="var(--font-sans)">
                      {row.papers.length} papers{row.citations ? ` · ${fmtCompact(row.citations)} cites` : ''}
                      {row.trend && (
                        <tspan
                          dx={6}
                          fontWeight={700}
                          fill={row.trend.dir === 'up' ? 'var(--ok-text)' : 'var(--ink-3)'}
                        >
                          {trendText(row.trend)}
                          <title>
                            {`Share of papers since ${cut} vs before: ${row.trend.dir === 'up' ? 'rising' : 'cooling'}`}
                          </title>
                        </tspan>
                      )}
                    </text>
                  </g>

                  {dots.map(({ p, cx, cy }) => {
                    const hasCites = p.cited_by_count != null
                    const isSel = selectedId && p.id === selectedId
                    const isLandmark = !citationBlind && row.landmark?.id === p.id && p.cited_by_count > 0
                    const lensed = inLens(p, row)
                    const r = rFor(p)
                    const delay = Math.min(600, dotIndex++ * 3)
                    return (
                      <g key={p.id} className="dot-in" style={{ animationDelay: `${delay}ms` }}>
                        {isLandmark && (
                          <circle cx={cx} cy={cy} r={r + 3.5} fill="none" stroke={row.color}
                            strokeWidth={1.25} strokeDasharray="2 2" pointerEvents="none" />
                        )}
                        <circle
                          className="dot"
                          cx={cx} cy={cy} r={r}
                          fill={hasCites || citationBlind ? row.color : 'var(--surface)'}
                          fillOpacity={isSel ? 1 : hasCites || citationBlind ? 0.78 : 1}
                          stroke={isSel ? 'var(--ink)' : row.color}
                          strokeWidth={isSel ? 2 : hasCites || citationBlind ? 0 : 1.25}
                          opacity={(hover && hover.p.id !== p.id ? 0.45 : 1) * (lensed ? 1 : 0.15)}
                          style={{ transition: 'opacity 140ms ease', cursor: 'pointer' }}
                          tabIndex={0}
                          role="button"
                          aria-label={`${p.title || 'Untitled'}: ${p.year}, ${fmtInt(p.cited_by_count)} citations, ${p.subfield || row.name}`}
                          onMouseEnter={() => setHover({ p, cx, cy, row, isLandmark })}
                          onMouseLeave={(e) => { if (e.currentTarget !== document.activeElement) setHover(null) }}
                          onFocus={() => setHover({ p, cx, cy, row, isLandmark })}
                          onBlur={() => setHover(null)}
                          onClick={() => onSelect(p)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter' || e.key === ' ') {
                              e.preventDefault()
                              onSelect(p)
                            }
                          }}
                        />
                      </g>
                    )
                  })}
                </g>
              )
            })}
          </svg>

          {hover && (() => {
            const w = Math.min(260, Math.max(170, width - 16))
            const below = hover.cy < 84
            return (
              <div
                role="status"
                className="stack-fade"
                style={{
                  position: 'absolute',
                  left: clamp(hover.cx - w / 2, 8, Math.max(8, width - w - 8)),
                  top: below ? hover.cy + 14 : undefined,
                  bottom: below ? undefined : height - hover.cy + 14,
                  width: w,
                  padding: '8px 10px',
                  background: 'var(--popover)',
                  border: '1px solid var(--rule-strong)',
                  borderLeft: `3px solid ${hover.row.color}`,
                  borderRadius: 'var(--radius-md)',
                  boxShadow: 'var(--elev-pop)',
                  color: 'var(--ink)',
                  fontSize: 11,
                  pointerEvents: 'none',
                  zIndex: 5,
                }}
              >
                {hover.isLandmark && (
                  <div style={{ fontSize: 9.5, fontWeight: 700, color: hover.row.color, letterSpacing: '.04em', textTransform: 'uppercase', marginBottom: 2 }}>
                    Most cited in {short(hover.row.name, 28)}
                  </div>
                )}
                <div style={{ fontWeight: 600, marginBottom: 3, lineHeight: 1.3 }}>
                  {short(hover.p.title || 'Untitled', 140)}
                </div>
                <div style={{ color: 'var(--ink-3)' }}>
                  {hover.p.subfield || hover.row.name} · {hover.p.year} ·{' '}
                  {hover.p.cited_by_count == null ? 'no citation count' : `${fmtInt(hover.p.cited_by_count)} citations`}
                </div>
              </div>
            )
          })()}
        </div>
      )}

      {lensIds && (
        <div className="mt-2 flex items-center gap-2 flex-wrap text-xs" role="status">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-primary/10 text-ink border border-primary/30">
            Table shows <b>{lensIds.size}</b> {lensIds.size === 1 ? 'paper' : 'papers'} · {lensLabel}
            <button
              type="button"
              onClick={() => { setFocus(null); setRange(null) }}
              className="ml-1 rounded-full p-0.5 hover:bg-primary/20"
              aria-label="Clear chart filter"
            >
              <X size={12} />
            </button>
          </span>
        </div>
      )}

      <AnimatePresence initial={false}>
        {chartsOpen && (
          <motion.div
            key="charts"
            className="grid grid-cols-[repeat(auto-fit,minmax(310px,1fr))] gap-3 mt-3 pt-3 rule-t overflow-hidden"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.24, ease: [0.4, 0, 0.2, 1] }}
          >
            <Suspense fallback={<div className="col-span-full py-5 text-center text-sm text-ink-3">Loading charts…</div>}>
              <GlanceCharts rows={rows} papers={papers} />
            </Suspense>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  )
}
