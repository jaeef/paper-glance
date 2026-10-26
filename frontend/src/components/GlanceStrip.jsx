import { lazy, Suspense, useState, useMemo } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { BarChart3 } from 'lucide-react'
import { useMeasure } from '../lib/hooks'
import { fmtInt, fmtCompact } from '../lib/format'
import { Badge } from './ui/badge'
import { Disclosure } from './ui/controls'

const GlanceCharts = lazy(() => import('./GlanceCharts'))

const ROW_H = 22
const AXIS_H = 18
const PAD_R = 10
const MAX_R = 10.5
const MIN_R = 2.5
const CLUSTER_VARS = [
  '--cluster-1', '--cluster-2', '--cluster-3', '--cluster-4',
  '--cluster-5', '--cluster-6', '--cluster-7', '--cluster-8',
]

function niceTicks(min, max, count = 6) {
  if (min === null || max === null) return []
  const span = Math.max(1, max - min)
  const raw = span / count
  const mag = Math.pow(10, Math.floor(Math.log10(raw)))
  const step = Math.max(1, [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) || mag * 10)
  const ticks = []
  for (let t = Math.ceil(min / step) * step; t <= max; t += step) {
    ticks.push(Math.round(t))
  }
  return ticks
}

/**
 * Cluster x timeline strip.
 *
 * x = publication year, one row per research field, dot area proportional
 * to citations. This is the answer to "see the overall picture in a glance":
 * it shows which subfields dominate, when the field moved, and where the
 * citation gravity sits -- at 10 papers or 500.
 *
 * Rows come from each source's own subject taxonomy, not an invented clustering.
 */
export default function GlanceStrip({ papers, glance, selectedId, onSelect }) {
  const [wrapRef, width] = useMeasure()
  const [hover, setHover] = useState(null)
  const [chartsOpen, setChartsOpen] = useState(false)

  const rows = useMemo(() => {
    if (!papers?.length) return []
    const buckets = new Map()
    for (const paper of papers) {
      const key = (paper.subfield || '').trim() || '__other__'
      if (!buckets.has(key)) buckets.set(key, [])
      buckets.get(key).push(paper)
    }
    return [...buckets.entries()]
      .map(([name, group]) => ({
        name: name === '__other__' ? 'Unclassified' : name,
        isOther: name === '__other__',
        papers: group,
        citations: group.reduce((sum, p) => sum + (p.cited_by_count || 0), 0),
      }))
      .sort((a, b) => b.papers.length - a.papers.length || b.citations - a.citations)
      .slice(0, CLUSTER_VARS.length)
  }, [papers])

  const maxCitations = useMemo(
    () => Math.max(1, ...(papers || []).map((p) => p.cited_by_count || 0)),
    [papers],
  )

  const fieldCount = useMemo(
    () => new Set((papers || []).map((p) => (p.subfield || '').trim() || '__other__')).size,
    [papers],
  )

  const omittedFields = Math.max(0, fieldCount - rows.length)

  if (!papers?.length || !glance || width === 0) {
    return (
      <section
        className="mb-2 px-3 pt-2.5 pb-3 bg-surface border border-rule rounded-lg"
        aria-labelledby="glance-heading"
        ref={wrapRef}
      >
        <div className="flex items-baseline gap-3 mb-2 flex-wrap">
          <h2 id="glance-heading" className="text-md font-bold tracking-tight text-ink">
            The shape of this set
          </h2>
        </div>
        <p className="text-sm text-ink-3">
          {papers?.length
            ? 'Measuring…'
            : 'Search to see which subfields dominate, when the field moved, and where citations concentrate.'}
        </p>
      </section>
    )
  }

  const hasYears = glance.year_min != null && glance.year_max != null
  const yearMin = hasYears ? glance.year_min : null
  const yearMax = hasYears ? glance.year_max : null

  const LABEL_W = width < 460 ? 108 : 168
  const innerW = Math.max(80, width - LABEL_W - PAD_R)
  const plotH = rows.length * ROW_H
  const height = plotH + AXIS_H
  const span = hasYears ? Math.max(1, yearMax - yearMin) : 1

  const xFor = (year) => LABEL_W + ((year - yearMin) / span) * innerW
  const rFor = (cites) => {
    const v = Math.max(0, cites || 0)
    if (maxCitations <= 0) return MIN_R
    return MIN_R + Math.sqrt(v / maxCitations) * (MAX_R - MIN_R)
  }

  const ticks = niceTicks(yearMin, yearMax)

  const summary = `Cluster timeline. ${glance.paper_count} papers from ${yearMin} to ${yearMax}. ` +
    `${rows.length} subfields. Largest: ${rows[0]?.name} with ${rows[0]?.papers.length} papers.`

  // Be honest when dot size cannot mean anything: a set with no citation data
  // would otherwise render as "these papers are all equally uncited".
  const citedCount = glance.papers_with_citations ?? 0
  const maxCitationValue = Math.max(0, ...(papers || []).map((p) => p.cited_by_count || 0))
  const citationValues = new Set((papers || []).map((p) => p.cited_by_count || 0))
  const citationBlind =
    citedCount < (glance.paper_count || 1) * 0.5 ||
    maxCitationValue === 0 ||
    citationValues.size <= 1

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
          {citationBlind
            ? 'one row per research field · dot position = year'
            : 'dot size = citations · rows = subfield · click a dot to open'}
        </span>
        <Disclosure
          open={chartsOpen}
          onClick={() => setChartsOpen((v) => !v)}
          icon={BarChart3}
        >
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

      {!hasYears ? (
        <p className="text-sm text-ink-3 py-4">No publication years reported; timeline unavailable.</p>
      ) : (
      <div style={{ position: 'relative' }}>
        <svg
          className="stripsvg"
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          role="group"
          aria-label={summary}
        >
          {/* Year gridlines */}
          {ticks.map((tick) => (
            <g key={tick}>
              <line
                x1={xFor(tick)} y1={0}
                x2={xFor(tick)} y2={plotH}
                stroke="var(--rule)"
                strokeWidth={1}
              />
              <text
                x={xFor(tick)} y={plotH + 14} textAnchor="middle"
                fill="var(--ink-3)" fontSize={10} fontFamily="var(--font-mono)"
              >
                {tick}
              </text>
            </g>
          ))}

          {/* Rows */}
          {rows.map((row, index) => {
            const cy = index * ROW_H + ROW_H / 2
            const color = row.isOther
              ? 'var(--ink-3)'
              : `var(${CLUSTER_VARS[index % CLUSTER_VARS.length]})`
            return (
              <g key={row.name}>
                {/* The field name is always visible. Colour is a grouping cue,
                    never the identity cue -- which is what keeps this readable
                    under colour-vision deficiency and forced-colors. */}
                <text
                  x={0} y={cy - 1}
                  dominantBaseline="middle"
                  fill="var(--ink-2)" fontSize={11} fontWeight={600} fontFamily="var(--font-sans)"
                >
                  {row.name.length > (width < 460 ? 16 : 24)
                    ? `${row.name.slice(0, width < 460 ? 15 : 23)}…`
                    : row.name}
                </text>
                <text
                  x={0} y={cy + 10} dominantBaseline="middle"
                  fill="var(--ink-3)" fontSize={9.5} fontFamily="var(--font-sans)"
                >
                  {row.papers.length} papers · {fmtCompact(row.citations)} cites
                </text>

                {row.papers.map((paper, pi) => {
                  const year = paper.year
                  if (!year) return null
                  const singleYear = yearMin != null && yearMax != null && yearMax === yearMin
                  const rawCx = singleYear
                    ? LABEL_W + (pi - (row.papers.length - 1) / 2) * 6
                    : xFor(year)
                  const cx = Math.min(Math.max(LABEL_W, rawCx), Math.max(LABEL_W, width - PAD_R))
                  const r = rFor(paper.cited_by_count)
                  const isSel = selectedId && paper.id === selectedId
                  const dim = hover && hover.paper.id !== paper.id
                  return (
                    <circle
                      key={paper.id || `${row.name}-${pi}`}
                      className={`dot${dim ? ' dim' : ''}`}
                      cx={cx}
                      cy={cy}
                      r={r}
                      fill={color}
                      fillOpacity={isSel ? 1 : 0.8}
                      opacity={dim ? 0.3 : 1}
                      stroke={isSel ? 'var(--ink)' : 'none'}
                      strokeWidth={isSel ? 2 : 0}
                      style={{ transition: 'opacity 120ms ease' }}
                      tabIndex={0}
                      role="button"
                      aria-label={`${paper.title || 'Untitled'} — ${year}, ${fmtInt(paper.cited_by_count)} citations, ${row.name}`}
                      onMouseEnter={() => setHover({ paper, cx, cy, row })}
                      onMouseLeave={(e) => { if (e.currentTarget !== document.activeElement) setHover(null) }}
                      onFocus={() => setHover({ paper, cx, cy, row })}
                      onBlur={() => setHover(null)}
                      onClick={() => onSelect(paper)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          onSelect(paper)
                        }
                      }}
                    >
                      <title>
                        {`${paper.title || 'Untitled'}\n${year} · ${fmtInt(paper.cited_by_count)} citations\n${row.name}`}
                      </title>
                    </circle>
                  )
                })}
              </g>
            )
          })}
        </svg>

        {hover && (
          <div
            role="status"
            style={{
              position: 'absolute',
              left: Math.min(Math.max(8, hover.cx - 110), Math.max(8, width - 228)),
              top: Math.max(0, hover.cy - 74),
              width: Math.min(220, Math.max(160, width - 16)),
              padding: '8px 10px',
              background: 'var(--popover)',
              border: '1px solid var(--rule-strong)',
              borderRadius: 'var(--radius-md)',
              boxShadow: 'var(--elev-pop)',
              color: 'var(--ink)',
              fontSize: 11,
              pointerEvents: 'none',
              zIndex: 5,
            }}
          >
            <div style={{ fontWeight: 600, marginBottom: 2, lineHeight: 1.3 }}>
              {hover.paper.title || 'Untitled'}
            </div>
            <div style={{ color: 'var(--ink-3)' }}>
              {hover.row.name} · {hover.paper.year} · {fmtInt(hover.paper.cited_by_count)} citations
            </div>
          </div>
        )}
      </div>
      )}

      <div className="flex flex-wrap gap-3 mt-3">
        {rows.map((row, index) => (
          <span className="flex items-center gap-1.5 text-xs text-ink-2" key={row.name}>
            <span
              className="size-2 rounded-full shrink-0"
              style={{
                background: row.isOther
                  ? 'var(--ink-3)'
                  : `var(${CLUSTER_VARS[index % CLUSTER_VARS.length]})`,
              }}
            />
            {row.name}
            <span className="text-ink-3">({row.papers.length})</span>
          </span>
        ))}
        {omittedFields > 0 && (
          <span className="text-xs text-ink-3">+{omittedFields} more fields</span>
        )}
      </div>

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
            <Suspense
              fallback={
                <div className="col-span-full py-5 text-center text-sm text-ink-3">
                  Loading charts…
                </div>
              }
            >
              <GlanceCharts rows={rows} papers={papers} />
            </Suspense>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  )
}
