import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { SlidersHorizontal, RotateCcw, Search, X, FileDown, Globe } from 'lucide-react'

import { CURRENT_YEAR } from '../lib/format'
import { SOURCE_OPTIONS } from '../lib/sources'
import { Button } from './ui/button'
import { Input, Select } from './ui/input'
import { Disclosure, FilterChip } from './ui/controls'

const SORTS = [
  { value: 'relevance', label: 'Best match' },
  { value: 'citations', label: 'Most cited' },
  { value: 'recent', label: 'Newest' },
]

const WORK_TYPES = [
  { value: 'any', label: 'Anything' },
  { value: 'published', label: 'Published only (no preprints)' },
  { value: 'journal', label: 'Journal articles only' },
]

/** The defaults a Reset returns to. Mirrors App's EMPTY_DRAFT -- kept here so
 *  the panel owns the shape of its own reset, and changing one without the
 *  other shows up as a filter that refuses to clear. */
const DEFAULTS = {
  minYear: '',
  maxYear: '',
  sort: 'relevance',
  perPage: 25,
  oaOnly: true,
  pdfOnly: false,
  workType: 'any',
  source: 'all',
}

/**
 * One input, one button, everything else behind a disclosure.
 *
 * A first-time visitor should be able to type a topic and press Search inside
 * 30 seconds. Nine visible controls is how a search page becomes a control
 * panel. The disclosure animates open rather than snapping, so it reads as
 * revealing part of the same surface instead of mounting a new one.
 */
export default function SearchPanel({ draft, onChange, onSubmit, loading, topicRef: externalRef }) {
  const localRef = useRef(null)
  const topicRef = externalRef || localRef
  const [open, setOpen] = useState(false)
  const [recent, setRecent] = useState([])

  useEffect(() => {
    try {
      setRecent(JSON.parse(window.localStorage.getItem('pg-recent-searches') || '[]'))
    } catch {
      setRecent([])
    }
  }, [])

  const remember = (topic) => {
    const value = (topic || '').trim()
    if (!value) return
    setRecent((prev) => {
      const next = [value, ...prev.filter((item) => item !== value)].slice(0, 8)
      try {
        window.localStorage.setItem('pg-recent-searches', JSON.stringify(next))
      } catch {
        /* private mode / quota */
      }
      return next
    })
  }

  const clearRecent = () => {
    setRecent([])
    try {
      window.localStorage.removeItem('pg-recent-searches')
    } catch {
      /* private mode / quota */
    }
  }

  const handleSubmit = (event) => {
    event.preventDefault()
    remember(draft.topic)
    onSubmit()
  }

  // Filters act immediately: a click that only edits a form nobody re-submits
  // reads as a dead button. With no topic yet, App ignores the search.
  const apply = (next) => {
    onChange(next)
    onSubmit(next)
  }

  useEffect(() => {
    function onKey(e) {
      const tag = document.activeElement?.tagName
      if (e.key === '/' && tag !== 'INPUT' && tag !== 'TEXTAREA') {
        e.preventDefault()
        topicRef.current?.focus()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [topicRef])

  const set = (key) => (event) => {
    const el = event.target
    onChange({ ...draft, [key]: el.type === 'checkbox' ? el.checked : el.value })
  }
  const choose = (key) => (event) => apply({ ...draft, [key]: event.target.value })
  // Year boxes apply on Enter or leaving the box, not on every keystroke.
  const appliedYears = useRef(`${draft.minYear}|${draft.maxYear}`)
  const applyYear = () => {
    const years = `${draft.minYear}|${draft.maxYear}`
    if (years === appliedYears.current) return
    appliedYears.current = years
    onSubmit(draft)
  }
  const yearKeys = (event) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      applyYear()
    }
  }

  const activeCount =
    (draft.minYear ? 1 : 0) + (draft.maxYear ? 1 : 0) +
    (draft.sort !== 'relevance' ? 1 : 0) + (draft.workType !== 'any' ? 1 : 0) +
    (draft.source !== 'all' ? 1 : 0) + (draft.pdfOnly ? 1 : 0) +
    (draft.oaOnly ? 0 : 1) + (draft.perPage !== 25 ? 1 : 0)

  return (
    <section className="mb-2">
      <form
        className="flex gap-2 flex-wrap items-center"
        onSubmit={handleSubmit}
      >
        <label htmlFor="topic" className="sr-only">
          Search topic
        </label>
        <div className="relative flex-1 flex items-center min-w-[280px] h-[42px] bg-surface rounded-[8px] border border-rule-strong hover:border-rule-hover focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/25 shadow-xs transition-all duration-150">
          <Search className="h-[16px] w-[16px] text-ink-3 ml-3.5 shrink-0" aria-hidden="true" />
          <input
            id="topic"
            ref={topicRef}
            type="search"
            autoComplete="off"
            autoFocus
            placeholder="Search papers across 7 free sources…"
            value={draft.topic}
            onChange={set('topic')}
            required
            minLength={2}
            maxLength={300}
            className="flex-1 min-w-0 h-full px-3 text-[14px] text-ink bg-transparent placeholder:text-ink-3/80 focus:outline-none"
          />
          {draft.topic && (
            <button
              type="button"
              onClick={() => {
                onChange({ ...draft, topic: '' })
                topicRef.current?.focus()
              }}
              className="mr-2.5 h-6 w-6 flex items-center justify-center text-ink-3 hover:text-ink hover:bg-surface-raised/70 rounded-[5px] transition-colors"
              aria-label="Clear search input"
            >
              <X size={14} />
            </button>
          )}
        </div>

        <Button
          type="submit"
          size="lg"
          variant="primary"
          disabled={loading || !draft.topic.trim()}
          className="h-[42px] px-5 text-[14px] font-medium rounded-[8px]"
        >
          {loading ? 'Searching…' : 'Search'}
        </Button>
      </form>

      <div className="flex items-center gap-2 flex-wrap mt-2 text-xs text-ink-3">
        <Disclosure
          open={open}
          onClick={() => setOpen((v) => !v)}
          icon={SlidersHorizontal}
          count={activeCount}
        >
          Filters
        </Disclosure>

        <FilterChip
          active={draft.pdfOnly}
          icon={FileDown}
          onClick={() => apply({ ...draft, pdfOnly: !draft.pdfOnly })}
        >
          PDF only
        </FilterChip>

        <div className="flex-1" />

        <span className="hidden sm:inline-flex items-center gap-1 text-[11px] text-ink-3/70 select-none">
          <kbd className="kbd">/</kbd> focus search
        </span>
      </div>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            key="filters"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.22, ease: [0.4, 0, 0.2, 1] }}
            className="overflow-hidden"
          >
            <div className="mt-2 rounded-lg border border-rule bg-surface/55 p-3 shadow-xs">
              <div className="flex items-start justify-between gap-3 mb-2.5">
                <div>
                  <div className="text-xs font-semibold text-ink">Refine results</div>
                  <div className="text-[11px] text-ink-3">Year, type, source and page size.</div>
                </div>
                <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
                  Done
                </Button>
              </div>

              <div className="grid grid-cols-[repeat(auto-fit,minmax(145px,1fr))] gap-2.5 items-end">
                <Input
                  id="minYear"
                  type="number"
                  inputMode="numeric"
                  label="From year"
                  min={1800}
                  max={CURRENT_YEAR}
                  placeholder="2018"
                  value={draft.minYear}
                  onChange={set('minYear')}
                  onBlur={applyYear}
                  onKeyDown={yearKeys}
                />
                <Input
                  id="maxYear"
                  type="number"
                  inputMode="numeric"
                  label="To year"
                  min={1800}
                  max={CURRENT_YEAR}
                  placeholder={String(CURRENT_YEAR)}
                  value={draft.maxYear}
                  onChange={set('maxYear')}
                  onBlur={applyYear}
                  onKeyDown={yearKeys}
                />
                <Select id="sort" label="Sort by" value={draft.sort} onChange={choose('sort')}>
                  {SORTS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </Select>
                <Select id="workType" label="Paper type" value={draft.workType} onChange={choose('workType')}>
                  {WORK_TYPES.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </Select>
                <Select id="source" label="Search in" value={draft.source} onChange={choose('source')}>
                  {SOURCE_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </Select>
                <Select id="perPage" label="Results" value={draft.perPage} onChange={(e) => apply({ ...draft, perPage: Number(e.target.value) })}>
                  {[10, 25, 50, 100].map((n) => (
                    <option key={n} value={n}>{n} per page</option>
                  ))}
                </Select>
              </div>

              <div className="flex items-center justify-between gap-3 flex-wrap mt-3 pt-2.5 rule-t">
                <FilterChip
                  active={draft.oaOnly}
                  icon={Globe}
                  onClick={() => apply({ ...draft, oaOnly: !draft.oaOnly })}
                >
                  Open access
                </FilterChip>

                {/* Reset, because a filter panel you can only tighten is a trap:
                    once you narrow to a year you cannot widen it again without
                    retyping. Resets to the same defaults App starts from. */}
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={activeCount === 0}
                  onClick={() => apply({ ...DEFAULTS, topic: draft.topic })}
                  title="Clear every filter and keep your topic"
                >
                  <RotateCcw size={12} aria-hidden="true" />
                  Reset filters
                </Button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {recent.length > 0 && !draft.topic.trim() && (
        <div className="flex items-center gap-1.5 flex-wrap mt-2 text-xs text-ink-3">
          <span className="select-none">Recent:</span>
          {recent.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => {
                remember(item)
                apply({ ...draft, topic: item })
              }}
              className="px-2 py-0.5 rounded-full border border-rule bg-surface hover:bg-surface-raised text-ink-2 transition-colors"
            >
              {item}
            </button>
          ))}
          <button
            type="button"
            onClick={clearRecent}
            aria-label="Clear recent searches"
            className="ml-0.5 text-ink-3 hover:text-ink transition-colors"
          >
            <X size={12} />
          </button>
        </div>
      )}
    </section>
  )
}
