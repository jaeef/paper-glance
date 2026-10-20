import { useEffect, useMemo, useRef, useState } from 'react'
import { useVirtualizer } from '@tanstack/react-virtual'
import { ArrowUp, ArrowDown, FileDown, Link2 } from 'lucide-react'

import { fmtInt, fmtNum, authorLine, citesPerYear, doiOf, DASH, cleanMarkup } from '../lib/format'
import { VenueCell, SignalChips } from './SummaryBar'

/**
 * Triage surface with a density-aware abstract preview.
 * Windowed with @tanstack/react-virtual for ultra-smooth 60fps scrolling.
 */
const COLUMNS = [
  { key: 'title', label: 'Paper' },
  { key: 'venue', label: 'Venue', className: 'col-venue' },
  { key: 'year', label: 'Year' },
  { key: 'citations', label: 'Cites' },
  { key: 'velocity', label: 'Cites/yr', className: 'col-impact' },
]

const GRID = 'grid grid-cols-[44px_1fr_180px_64px_72px_76px] gap-3 items-center'

// One source of truth for row density. The virtualizer estimates with the same
// heights the CSS tokens use, and the abstract clamp follows the same level.
const DENSITY = {
  compact: { rowHeight: 46, abstractLines: 0, titleClass: 'text-xs' },
  default: { rowHeight: 66, abstractLines: 1, titleClass: 'text-sm' },
  comfortable: { rowHeight: 104, abstractLines: 3, titleClass: 'text-md' },
}

function clampText(text, max) {
  if (!text) return ''
  const clean = cleanMarkup(text)
  return clean.length <= max ? clean : `${clean.slice(0, max).trimEnd()}…`
}

function valueFor(paper, key) {
  switch (key) {
    case 'title': return (paper.title || '').toLowerCase()
    case 'venue': return (paper.venue?.name || '').toLowerCase()
    case 'year': return paper.year ?? -1
    case 'citations': return paper.cited_by_count ?? -1
    case 'velocity': return citesPerYear(paper) ?? -1
    default: return null
  }
}

export default function PaperTable({ papers, selectedId, onSelect, index, density = 'default' }) {
  const [sort, setSort] = useState({ key: null, dir: 'desc' })
  const scrollRef = useRef(null)
  const layout = DENSITY[density] || DENSITY.default

  const sorted = useMemo(() => {
    if (!sort.key) return papers
    const factor = sort.dir === 'asc' ? 1 : -1
    return [...papers].sort((a, b) => {
      const av = valueFor(a, sort.key)
      const bv = valueFor(b, sort.key)
      if (typeof av === 'string' || typeof bv === 'string') {
        return String(av).localeCompare(String(bv)) * factor
      }
      return ((av ?? 0) - (bv ?? 0)) * factor
    })
  }, [papers, sort])

  const virtualizer = useVirtualizer({
    count: sorted.length,
    getScrollElement: () => scrollRef.current,
    estimateSize: () => layout.rowHeight,
    overscan: 8,
    getItemKey: (i) => sorted[i].id,
  })

  useEffect(() => {
    virtualizer.measure()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [density, sorted.length])

  // Keyboard j/k moves the selection; follow it when it scrolls out of view.
  useEffect(() => {
    if (!selectedId) return
    const idx = sorted.findIndex((p) => p.id === selectedId)
    if (idx === -1) return
    const visible = virtualizer.getVirtualItems().some((it) => it.index === idx)
    if (!visible) virtualizer.scrollToIndex(idx, { align: 'auto' })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId, sorted])

  function toggleSort(key) {
    setSort((prev) => {
      if (prev.key !== key) {
        // Titles read best A-Z; numbers best high-to-low.
        return { key, dir: key === 'title' || key === 'venue' ? 'asc' : 'desc' }
      }
      return { key, dir: prev.dir === 'desc' ? 'asc' : 'desc' }
    })
  }

  return (
    <div
      ref={scrollRef}
      className="relative border border-indigo-200/90 dark:border-indigo-900/60 rounded-xl bg-[#f8faff] dark:bg-slate-900/90 shadow-sm overflow-auto max-h-[72vh]"
    >
      <div
        className={`${GRID} sticky top-0 z-10 gap-3 px-3 py-2 bg-indigo-50/90 dark:bg-slate-800/95 border-b border-indigo-100 dark:border-slate-700/80 text-[11px] font-semibold uppercase tracking-wider text-indigo-900/80 dark:text-slate-200 backdrop-blur-xs`}
        role="row"
      >
        <span aria-hidden="true">#</span>
        {COLUMNS.map((col) => {
          const active = sort.key === col.key
          const Icon = sort.dir === 'asc' ? ArrowUp : ArrowDown
          return (
            <span
              key={col.key}
              className={col.className}
              role="columnheader"
              aria-sort={active ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'}
            >
              <button
                type="button"
                onClick={() => toggleSort(col.key)}
                className={`inline-flex items-center gap-1 transition-colors duration-[var(--p-dur-micro)] hover:text-ink ${
                  active ? 'text-accent-ink' : ''
                }`}
              >
                {col.label}
                {active ? (
                  <Icon size={11} strokeWidth={2.5} aria-hidden="true" />
                ) : (
                  <ArrowDown size={11} strokeWidth={2.5} aria-hidden="true" className="opacity-25" />
                )}
              </button>
            </span>
          )
        })}
      </div>

      <div
        className="relative min-w-[620px]"
        style={{ height: virtualizer.getTotalSize() }}
      >
        {virtualizer.getVirtualItems().map((virtualRow) => {
          const paper = sorted[virtualRow.index]
          const doi = doiOf(paper)
          const selected = paper.id === selectedId
          const velocity = citesPerYear(paper)
          return (
            <div
              key={virtualRow.key}
              data-index={virtualRow.index}
              data-paper={paper.id}
              ref={virtualizer.measureElement}
              role="row"
              aria-selected={selected}
              tabIndex={selected ? 0 : -1}
              onClick={() => onSelect(paper)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  onSelect(paper)
                }
              }}
              className={`${GRID} px-3 py-2 items-start border-b border-indigo-100/70 dark:border-slate-800 cursor-pointer transition-all duration-150 ${
                selected
                  ? 'bg-indigo-100/80 dark:bg-indigo-950/70 border-l-[3px] border-l-indigo-600 dark:border-l-indigo-400 shadow-xs'
                  : virtualRow.index % 2 === 0
                    ? 'bg-white/95 dark:bg-slate-900/90 hover:bg-indigo-50/70 dark:hover:bg-indigo-950/40 border-l-[3px] border-l-transparent'
                    : 'bg-indigo-50/20 dark:bg-slate-800/30 hover:bg-indigo-50/70 dark:hover:bg-indigo-950/40 border-l-[3px] border-l-transparent'
              }`}
              style={{
                position: 'absolute',
                top: 0,
                left: 0,
                width: '100%',
                minHeight: 'var(--row-h)',
                paddingTop: 'var(--row-pad-y)',
                paddingBottom: 'var(--row-pad-y)',
                transform: `translateY(${virtualRow.start}px)`,
              }}
            >
              <span className="text-xs text-ink-3 tnum pt-0.5 select-none font-medium">
                {index ? index(paper, virtualRow.index) : virtualRow.index + 1}
              </span>

              {/* min-w-0 ensures table column stays responsive */}
              <span className="min-w-0 overflow-hidden">
                <span
                  className={`block font-medium ${layout.titleClass} leading-snug break-words ${
                    paper.is_retracted ? 'line-through text-ink-3' : 'text-ink group-hover:text-accent-ink'
                  }`}
                >
                  {cleanMarkup(paper.title) || 'Untitled'}
                </span>

                {authorLine(paper) ? (
                  <span className="block text-xs text-ink-3 truncate mt-0.5 font-normal">
                    {authorLine(paper)}
                  </span>
                ) : null}

                {/* Abstract preview follows the selected density. Compact
                    omits it entirely so the row can actually stay short. */}
                {layout.abstractLines > 0 && paper.has_abstract ? (
                  <span
                    className="block text-xs text-ink-2 mt-1 break-words overflow-hidden font-normal text-muted-foreground"
                    style={{
                      display: '-webkit-box',
                      WebkitBoxOrient: 'vertical',
                      WebkitLineClamp: layout.abstractLines,
                    }}
                    title={clampText(paper.abstract, 400)}
                  >
                    {clampText(paper.abstract, 240)}
                  </span>
                ) : null}

                <span className="flex gap-2 mt-1.5 items-center flex-wrap">
                  <SignalChips paper={paper} />

                  {paper.pdf_url && (
                    <a
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium text-emerald-700 dark:text-emerald-400 bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/20 transition-colors"
                      href={paper.pdf_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={`Open the PDF in a new tab — ${paper.title || 'Untitled'}`}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <FileDown size={11} strokeWidth={2.25} aria-hidden="true" />
                      PDF
                    </a>
                  )}
                  {doi && (
                    <a
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium text-indigo-700 dark:text-indigo-400 bg-indigo-500/10 hover:bg-indigo-500/20 border border-indigo-500/20 transition-colors"
                      href={`https://doi.org/${doi}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={`Resolve the DOI in a new tab — ${doi}`}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <Link2 size={11} strokeWidth={2.25} aria-hidden="true" />
                      DOI
                    </a>
                  )}
                  {paper.ar5iv_url && (
                    <a
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium text-sky-700 dark:text-sky-400 bg-sky-500/10 hover:bg-sky-500/20 border border-sky-500/20 transition-colors"
                      href={paper.ar5iv_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      title="Read as web article (ar5iv HTML)"
                      onClick={(e) => e.stopPropagation()}
                    >
                      HTML
                    </a>
                  )}
                </span>
              </span>

              <span className="col-venue min-w-0">
                <VenueCell paper={paper} />
              </span>

              <span className="text-sm text-ink-2 text-right tnum">{paper.year ?? DASH}</span>
              <span
                className="text-sm text-ink-2 text-right tnum"
                title={
                  paper.cited_by_count === null || paper.cited_by_count === undefined
                    ? 'No free source returned a citation count'
                    : `Citations reported by ${paper.citation_source || 'a free source'}`
                }
              >
                {fmtInt(paper.cited_by_count)}
              </span>
              <span
                className="col-impact text-sm text-right tnum"
                title={
                  velocity === null
                    ? 'Needs both a citation count and a publication year'
                    : 'Citations divided by years since publication'
                }
              >
                {velocity === null ? (
                  <span className="text-ink-3">{DASH}</span>
                ) : (
                  <span className="text-ink-2">{fmtNum(velocity, 1)}</span>
                )}
              </span>
            </div>
          )
        })}
      </div>
    </div>
  )
}
