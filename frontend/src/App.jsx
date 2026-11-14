import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { useTheme } from 'next-themes'
import {
  Moon,
  Sun,
  SearchX,
  LoaderCircle,
  BookMarked,
  HelpCircle,
  LayoutGrid,
  List,
} from 'lucide-react'

import {
  searchPapers,
  getHealth,
  listSets,
  getSet,
  saveSet,
  deleteSet,
  renameSet,
  exportUrl,
  ApiError,
} from './api'
import { useAnnouncer, useHotkeys, useIsMobile } from './lib/hooks'
import { SOURCE_NAMES } from './lib/sources'

import Logo from './components/Logo'
import { Badge } from './components/ui/badge'
import { Button } from './components/ui/button'
import { CommandPalette } from './components/ui/command-palette'

import SearchPanel from './components/SearchPanel'
import SummaryBar from './components/SummaryBar'
import GlanceStrip from './components/GlanceStrip'
import PaperTable from './components/PaperTable'
import PaperCards from './components/PaperCards'
import PaperDetail from './components/PaperDetail'
import Pagination from './components/Pagination'
import SetPanel from './components/SetPanel'
import { TonalBanner, Loading, EmptyState, HelpPanel } from './components/States'

const EXAMPLE_TOPICS = [
  { topic: 'machine learning', label: 'Machine learning' },
  { topic: 'climate change adaptation', label: 'Climate adaptation' },
  { topic: 'quantum computing', label: 'Quantum computing' },
  { topic: 'CRISPR gene editing', label: 'CRISPR' },
  { topic: 'neural networks', label: 'Neural networks' },
]

function readStored(key, fallback, allowed = null) {
  try {
    const value = window.localStorage.getItem(key)
    if (value && (!allowed || allowed.includes(value))) return value
  } catch {
    /* private mode / quota */
  }
  return fallback
}

const EMPTY_DRAFT = {
  topic: '',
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
 * Deterministic parameter normalization so cache keys match 100% of the time.
 */
function normalizeParams(p) {
  return {
    topic: (p?.topic || '').trim(),
    minYear: p?.minYear ? String(p.minYear).trim() : '',
    maxYear: p?.maxYear ? String(p.maxYear).trim() : '',
    sort: p?.sort || 'relevance',
    perPage: Number(p?.perPage || 25),
    oaOnly: p?.oaOnly !== false,
    pdfOnly: Boolean(p?.pdfOnly),
    workType: p?.workType || 'any',
    source: p?.source || 'all',
  }
}

function makePageKey(params, pageNum) {
  const n = normalizeParams(params)
  const normTopic = n.topic.toLowerCase().replace(/\s+/g, ' ')
  return `pg:${normTopic}|p:${pageNum}|s:${n.perPage}|sort:${n.sort}|y:${n.minYear}-${n.maxYear}|w:${n.workType}|src:${n.source}|oa:${n.oaOnly}|pdf:${n.pdfOnly}`
}

function getSessionCached(key) {
  try {
    const raw = sessionStorage.getItem(key)
    if (raw) return JSON.parse(raw)
  } catch {
    /* private mode / quota */
  }
  return null
}

function setSessionCached(key, data) {
  try {
    sessionStorage.setItem(key, JSON.stringify(data))
  } catch {
    /* quota exceeded */
  }
}

export default function App() {
  const [draft, setDraft] = useState(EMPTY_DRAFT)
  const [activeParams, setActiveParams] = useState(null)
  const [papers, setPapers] = useState([])
  const [meta, setMeta] = useState(null)
  const [glance, setGlance] = useState(null)
  const [glancePapers, setGlancePapers] = useState([])
  const [page, setPage] = useState(1)

  // Separated saved set viewing so opening a set never destroys live search
  const [viewingSet, setViewingSet] = useState(null)

  const [loading, setLoading] = useState(false)
  const [loadingTarget, setLoadingTarget] = useState(null)
  const [error, setError] = useState(null)

  const [selectedId, setSelectedId] = useState(null)
  const [detail, setDetail] = useState(null)

  const [sets, setSets] = useState([])
  const [currentSetId, setCurrentSetId] = useState(null)
  const [health, setHealth] = useState(null)
  const [helpOpen, setHelpOpen] = useState(false)
  const [setsOpen, setSetsOpen] = useState(false)
  const [toasts, setToasts] = useState([])
  const [view, setView] = useState(() => readStored('pg-view', 'table', ['table', 'cards']))
  const isMobile = useIsMobile()
  // Mobile forces cards at render time. The stored preference is untouched, so
  // a narrow window never overwrites the desktop choice.
  const effectiveView = isMobile ? 'cards' : view

  const [announcement, announce] = useAnnouncer()
  const topicRef = useRef(null)
  const requestId = useRef(0)
  const searchAbortRef = useRef(null)
  const pageCacheRef = useRef(new Map())

  useEffect(() => {
    try {
      window.localStorage.setItem('pg-view', view)
    } catch {
      /* private mode / quota */
    }
  }, [view])

  // ---------- theme ----------

  const { resolvedTheme, setTheme } = useTheme()
  const [mounted, setMounted] = useState(false)
  useEffect(() => setMounted(true), [])
  const isDark = resolvedTheme !== 'light'
  const toggleTheme = useCallback(() => {
    setTheme(isDark ? 'light' : 'dark')
  }, [isDark, setTheme])

  // ---------- toasts ----------

  const toast = useCallback((text, isError = false) => {
    const id = Math.random().toString(36).slice(2)
    setToasts((prev) => [...prev, { id, text, isError }])
    setTimeout(() => setToasts((prev) => prev.filter((t) => t.id !== id)), 4000)
  }, [])

  // ---------- bootstrap ----------

  useEffect(() => {
    getHealth().then(setHealth).catch(() => {})
    listSets().then((r) => setSets(r.sets)).catch(() => {})
  }, [])

  // ---------- search & caching ----------

  const runSearch = useCallback(
    async (targetPage = 1, override = null, actionHint = null) => {
      // Determine the search configuration:
      // When paginating, use activeParams if available so partially typed drafts don't corrupt the query
      const base = override || activeParams || draft
      const params = normalizeParams(base)
      if (!params.topic || params.topic.length < 2) return

      const ticket = ++requestId.current
      searchAbortRef.current?.abort()
      const controller = new AbortController()
      searchAbortRef.current = controller

      const pageKey = makePageKey(params, targetPage)

      // 1. Dual-tier Instant Cache Hit (Memory Map + SessionStorage)
      let cached = pageCacheRef.current.get(pageKey)
      if (!cached) {
        cached = getSessionCached(pageKey)
        if (cached) {
          pageCacheRef.current.set(pageKey, cached)
        }
      }

      if (cached) {
        setLoading(false)
        setLoadingTarget(null)
        setPapers(cached.papers)
        setMeta({
          ...cached.meta,
          served_from_cache: true,
          page: targetPage,
        })
        setGlance(cached.glance)
        setGlancePapers(cached.glance_papers || cached.papers)
        setPage(targetPage)
        setActiveParams(params)
        setViewingSet(null)
        setCurrentSetId(null)
        setError(null)
        setSelectedId(null)
        setDetail(null)
        announce(`Showing page ${targetPage} (instant cache)`)
        return
      }

      setLoading(true)
      setLoadingTarget({
        page: targetPage,
        action:
          actionHint ||
          (targetPage === 1
            ? 'search'
            : targetPage > page
              ? 'next'
              : targetPage < page
                ? 'prev'
                : 'page'),
      })
      setError(null)
      setSelectedId(null)
      setDetail(null)

      try {
        const data = await searchPapers({
          topic: params.topic,
          minYear: params.minYear,
          maxYear: params.maxYear,
          sort: params.sort,
          perPage: params.perPage,
          page: targetPage,
          oaOnly: params.oaOnly,
          pdfOnly: params.pdfOnly,
          workType: params.workType,
          source: params.source,
          signal: controller.signal,
        })

        if (ticket !== requestId.current) return

        // Save to in-memory cache and sessionStorage
        pageCacheRef.current.set(pageKey, data)
        setSessionCached(pageKey, data)

        setPapers(data.papers)
        setMeta(data.meta)
        setGlance(data.glance)
        setGlancePapers(data.glance_papers || data.papers)
        setPage(targetPage)
        setActiveParams(params)
        setViewingSet(null)
        setCurrentSetId(null)

        if (data.papers.length === 0) {
          announce(`No results for ${data.meta.topic}`)
        } else {
          const total = data.meta.total_available
          announce(
            `${data.papers.length} papers found` +
              (total ? ` out of ${total} available` : '') +
              (data.glance ? `. ${data.glance.clusters.length} subfields` : ''),
          )
        }
      } catch (err) {
        if (ticket !== requestId.current) return
        const message = err instanceof ApiError ? err.message : 'Something went wrong.'

        // If paging failed, DO NOT wipe out previously loaded papers!
        if (targetPage > 1 && papers.length > 0) {
          toast(`Could not load page ${targetPage}: ${message}`, true)
        } else {
          setError({ message, kind: err instanceof ApiError ? err.kind : 'error' })
          setPapers([])
          setGlance(null)
          setGlancePapers([])
        }
        announce(`Search failed. ${message}`)
      } finally {
        if (ticket === requestId.current) {
          setLoading(false)
          setLoadingTarget(null)
          if (searchAbortRef.current === controller) searchAbortRef.current = null
        }
      }
    },
    [draft, activeParams, page, papers.length, announce, toast],
  )

  // `next` lets a filter click search with the value it just set, instead of
  // the draft state that has not re-rendered yet.
  function handleSubmit(next = draft) {
    if ((next.topic || '').trim().length < 2) return
    setPage(1)
    const normalized = normalizeParams(next)
    setActiveParams(normalized)
    runSearch(1, normalized, 'search')
  }

  // ---------- selection + keyboard ----------

  // The glance chart can act as a lens: a field and/or year range picked there
  // filters the table across the whole snapshot, not just the current page.
  const [lens, setLens] = useState(null)
  const basePapers = viewingSet ? viewingSet.papers : papers
  const displayedGlance = viewingSet ? viewingSet.glance : glance
  const displayedGlancePapers = viewingSet ? viewingSet.papers : glancePapers
  const displayedPapers = useMemo(
    () => (lens ? displayedGlancePapers.filter((p) => lens.ids.has(p.id)) : basePapers),
    [lens, displayedGlancePapers, basePapers],
  )
  const ordered = displayedPapers

  const move = useCallback(
    (delta) => {
      if (ordered.length === 0) return
      const current = ordered.findIndex((p) => p.id === selectedId)
      const next =
        current === -1
          ? delta > 0
            ? 0
            : ordered.length - 1
          : Math.min(ordered.length - 1, Math.max(0, current + delta))
      const paper = ordered[next]
      setSelectedId(paper.id)
      announce(`${paper.title || 'Untitled'}, ${next + 1} of ${ordered.length}`)
    },
    [ordered, selectedId, announce],
  )

  useHotkeys({
    onNext: () => move(1),
    onPrev: () => move(-1),
    onOpen: () => {
      const p = ordered.find((x) => x.id === selectedId)
      if (p) setDetail(p)
    },
    onEscape: () => {
      setDetail(null)
      setHelpOpen(false)
    },
    onHelp: () => setHelpOpen((v) => !v),
  })

  // Close the detail modal if the underlying paper disappears.
  useEffect(() => {
    if (
      detail &&
      !papers.some((p) => p.id === detail.id) &&
      !glancePapers.some((p) => p.id === detail.id) &&
      currentSetId === null
    ) {
      setDetail(null)
    }
  }, [papers, glancePapers, detail, currentSetId])

  // ---------- sets ----------

  const refreshSets = useCallback(async () => {
    try {
      const r = await listSets()
      setSets(r.sets)
    } catch {
      /* non-fatal */
    }
  }, [])

  async function handleSave(name) {
    const currentTopic = activeParams?.topic || draft.topic.trim() || 'Untitled set'
    // Saving while the chart lens is on keeps exactly what the table shows.
    const papersToSave = displayedPapers
    if (!papersToSave.length) return null
    const saved = await saveSet({
      name: name || currentTopic,
      query: currentTopic || null,
      papers: papersToSave,
    })
    await refreshSets()
    return saved
  }

  async function handleLoad(id) {
    requestId.current += 1
    searchAbortRef.current?.abort()
    searchAbortRef.current = null
    setLoading(false)
    setLoadingTarget(null)
    try {
      const data = await getSet(id)
      setViewingSet(data)
      setCurrentSetId(id)
      setSelectedId(null)
      setDetail(null)
      announce(`Viewing saved set ${data.name}, ${data.papers.length} papers`)
    } catch (err) {
      toast(err.message, true)
    }
  }

  async function handleDelete(id, name) {
    if (!window.confirm(`Delete "${name}"? This cannot be undone.`)) return
    try {
      await deleteSet(id)
      if (currentSetId === id) setCurrentSetId(null)
      await refreshSets()
      toast(`Deleted "${name}"`)
    } catch (err) {
      toast(err.message, true)
    }
  }

  async function handleRename(id, currentName) {
    const next = window.prompt('Rename set', currentName)
    if (next === null) return
    const name = next.trim()
    if (!name || name === currentName) return
    try {
      const updated = await renameSet(id, name)
      setViewingSet((current) =>
        current && current.id === id ? { ...current, name: updated.name } : current,
      )
      await refreshSets()
      toast(`Renamed to "${updated.name}"`)
    } catch (err) {
      toast(err.message, true)
    }
  }

  function handleExport(id, format) {
    window.open(exportUrl(id, format), '_blank', 'noopener')
  }

  async function copyDoi(doi) {
    try {
      await navigator.clipboard.writeText(doi)
      toast(`Copied ${doi}`)
    } catch {
      toast('Could not access the clipboard', true)
    }
  }

  // ---------- pagination & displayed results ----------

  const hasResults = basePapers.length > 0
  const canSaveNow = hasResults && !loading
  const currentPerPage = Number(activeParams?.perPage || draft.perPage || 25)

  const totalPages = useMemo(() => {
    if (!meta) return 1
    if (papers.length === 0) return Math.max(1, page - 1)
    if (papers.length < currentPerPage) return page

    const calculated = meta.total_available
      ? Math.ceil(meta.total_available / currentPerPage)
      : page + 1

    const maxRealisticPages = Math.max(page + 1, 10)
    return Math.max(1, Math.min(maxRealisticPages, calculated))
  }, [meta, papers.length, page, currentPerPage])

  const pageOffset = viewingSet || lens ? 0 : (page - 1) * currentPerPage
  const isPaging = loading && papers.length > 0 && loadingTarget?.action !== 'search'
  const isInitialSearch = loading && (!papers.length || loadingTarget?.action === 'search')

  return (
    <div className="mx-auto max-w-[1440px] px-3.5 sm:px-5 pt-3 pb-8 min-h-screen">
      <div aria-live="polite" aria-atomic="true" className="sr-only">
        {announcement}
      </div>

      {/* Top Header - Bespoke Project Logo, No AI Sparkles */}
      <header className="mb-2.5 pb-2 border-b border-rule">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <div className="flex items-center gap-2.5">
            <Logo size={28} className="shrink-0" />
            <h1 className="text-lg font-bold tracking-tight text-ink">Paper Glance</h1>
          </div>

          <div className="flex items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setSetsOpen(true)}
              className="text-xs font-normal"
              aria-haspopup="dialog"
              aria-expanded={setsOpen}
              title="Open saved sets"
            >
              <BookMarked size={14} className="mr-1.5 text-primary" />
              <span>Saved sets</span>
              {sets.length > 0 && (
                <span className="ml-1.5 px-1.5 py-0.2 rounded-full text-[10px] font-medium bg-primary/10 text-primary">
                  {sets.length}
                </span>
              )}
            </Button>

            <div className="hidden md:flex items-center gap-0.5 rounded-md border border-rule bg-raised/60 p-0.5">
              <Button
                variant={effectiveView === 'table' ? 'default' : 'ghost'}
                size="icon"
                onClick={() => setView('table')}
                className="h-7 w-7 rounded-[5px]"
                aria-label="Table view"
                aria-pressed={effectiveView === 'table'}
                title="Table view"
              >
                <List size={14} aria-hidden="true" />
              </Button>
              <Button
                variant={effectiveView === 'cards' ? 'default' : 'ghost'}
                size="icon"
                onClick={() => setView('cards')}
                className="h-7 w-7 rounded-[5px]"
                aria-label="Card view"
                aria-pressed={effectiveView === 'cards'}
                title="Card view"
              >
                <LayoutGrid size={14} aria-hidden="true" />
              </Button>
            </div>

            <Button
              variant="ghost"
              size="sm"
              onClick={() => setHelpOpen((v) => !v)}
              className="text-xs font-normal"
              title="Help & keyboard shortcuts"
            >
              <HelpCircle size={14} className="mr-1" />
              <span>Help</span>
            </Button>

            <Button
              variant="ghost"
              size="icon"
              onClick={toggleTheme}
              className="rounded-lg h-8 w-8 text-ink-2 hover:text-ink"
              title={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
              aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'}
            >
              {mounted && (isDark ? <Sun size={15} /> : <Moon size={15} />)}
            </Button>
          </div>
        </div>
      </header>

      {/* Hero Search Panel */}
      <SearchPanel
        draft={draft}
        onChange={setDraft}
        onSubmit={handleSubmit}
        loading={loading}
        topicRef={topicRef}
      />

      {/* Search Meta Status */}
      {meta && (
        <div className="flex items-center gap-2 mb-2 text-xs text-ink-3 flex-wrap">
          <span>
            {meta.returned} papers from{' '}
            <strong className="text-ink-2 font-medium">
              {(meta.source || '')
                .split('+')
                .map((s) => SOURCE_NAMES[s] || s)
                .join(' + ') || 'all sources'}
            </strong>
          </span>
          {meta.served_from_cache && (
            <Badge tone="cyan" className="py-0 text-[10px]">
              instant cache
            </Badge>
          )}
          {meta.citations_resolved > 0 && (
            <span>· {meta.citations_resolved} citation counts filled</span>
          )}
          {meta.retractions_found > 0 && (
            <Badge tone="danger" className="py-0 text-[10px]">
              {meta.retractions_found} retracted
            </Badge>
          )}
        </div>
      )}

      {/* Error state */}
      {error && (
        <TonalBanner tone="danger" className="mb-3">
          <strong>Search failed.</strong> {error.message}
          {error.kind === 'offline' && (
            <div className="mt-1.5 text-xs">
              From the <code>backend/</code> directory: <code>uvicorn app.main:app --port 8000</code>
            </div>
          )}
        </TonalBanner>
      )}

      {/* Help Panel */}
      {helpOpen && (
        <div className="mb-2.5">
          <HelpPanel health={health} onClose={() => setHelpOpen(false)} />
        </div>
      )}

      {isInitialSearch && <Loading />}

      {!loading && !error && !hasResults && (
        <EmptyState
          title="Search across seven free sources"
          icon={SearchX}
          examples={EXAMPLE_TOPICS}
          onPick={(topic) => {
            const next = { ...EMPTY_DRAFT, topic }
            setDraft(next)
            setActiveParams(next)
            runSearch(1, next)
          }}
        >
          Search academic papers you can read for free, then see at a glance which fields they
          belong to and when they appeared. Type a topic above and press Search.
        </EmptyState>
      )}

      {!loading && !error && !hasResults && meta && meta.returned === 0 && (
        <EmptyState
          title={`Nothing found for “${meta.topic}”`}
          icon={SearchX}
          action={
            <div className="flex gap-2 justify-center flex-wrap">
              <Button
                onClick={() => {
                  const next = { ...(activeParams || draft), minYear: '', maxYear: '' }
                  setDraft(next)
                  setActiveParams(next)
                  runSearch(1, next)
                }}
              >
                Widen the year range
              </Button>
              <Button
                onClick={() => {
                  const next = { ...(activeParams || draft), workType: 'any', pdfOnly: false }
                  setDraft(next)
                  setActiveParams(next)
                  runSearch(1, next)
                }}
              >
                Allow preprints
              </Button>
            </div>
          }
        />
      )}

      {/* Saved Set Viewer Notification Banner */}
      {viewingSet && (
        <div className="flex items-center justify-between gap-3 px-3.5 py-2 mb-2 rounded-lg bg-primary/10 dark:bg-primary/15 border border-primary/25 shadow-xs flex-wrap">
          <div className="flex items-center gap-2 min-w-0">
            <BookMarked size={15} className="text-primary shrink-0" />
            <span className="text-xs font-medium text-ink truncate">
              Viewing saved set: <strong className="font-semibold text-primary">“{viewingSet.name}”</strong>
            </span>
            <Badge tone="info" className="text-[10px] py-0 px-1.5">
              {viewingSet.papers?.length} papers
            </Badge>
          </div>
          <Button
            size="sm"
            variant="default"
            onClick={() => {
              setViewingSet(null)
              setCurrentSetId(null)
            }}
            className="text-xs shrink-0"
          >
            ← Return to live search ({activeParams?.topic || draft.topic || 'results'})
          </Button>
        </div>
      )}

      {hasResults && (
        <section
          aria-label="Search results"
          className="mt-2 p-2 sm:p-2.5 rounded-xl bg-primary/5 dark:bg-muted/40 border border-primary/20 dark:border-border shadow-xs space-y-1.5"
        >
          {/* Summary stats pill bar */}
          <SummaryBar glance={displayedGlance} meta={viewingSet ? null : meta} />

          {/* Subfield clustering & timeline glance strip */}
          <GlanceStrip
            papers={displayedGlancePapers}
            glance={displayedGlance}
            selectedId={selectedId}
            onSelect={(p) => {
              setSelectedId(p.id)
              setDetail(p)
            }}
            onLens={setLens}
          />

          {/* Comfort 1-line Abstract Table (Triage Surface) */}
          <div className="relative">
            {isPaging && (
              <div
                className="absolute inset-0 z-20 bg-canvas/30 backdrop-blur-[1px] rounded-lg flex items-center justify-center pointer-events-none transition-opacity duration-200"
                aria-live="polite"
              >
                <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-surface/95 border border-rule-strong shadow-md text-xs font-medium text-ink">
                  <LoaderCircle className="animate-spin text-primary" size={14} />
                  <span>Loading page {loadingTarget?.page || page}…</span>
                </div>
              </div>
            )}

            {effectiveView === 'cards' ? (
              <PaperCards
                papers={displayedPapers}
                selectedId={selectedId}
                onSelect={(p) => {
                  setSelectedId(p.id)
                  setDetail(p)
                }}
                index={(p, localIdx) =>
                  pageOffset +
                  (localIdx !== undefined ? localIdx + 1 : ordered.findIndex((x) => x.id === p.id) + 1)
                }
              />
            ) : (
              <PaperTable
                papers={displayedPapers}
                selectedId={selectedId}
                onSelect={(p) => {
                  setSelectedId(p.id)
                  setDetail(p)
                }}
                index={(p, localIdx) =>
                  pageOffset +
                  (localIdx !== undefined ? localIdx + 1 : ordered.findIndex((x) => x.id === p.id) + 1)
                }
              />
            )}
          </div>

          {/* Shadcn-style Pagination (Only for active multi-page search) */}
          {!viewingSet && !lens && meta && totalPages > 1 && (
            <Pagination
              page={page}
              totalPages={totalPages}
              paperCount={papers.length}
              loading={loading}
              loadingTarget={loadingTarget}
              onPageChange={(targetPage, action) =>
                runSearch(targetPage, activeParams || draft, action)
              }
            />
          )}
        </section>
      )}

      {/* Saved sets drawer — kept out of the page flow so the search surface
          stays the first and only thing competing for attention. */}
      <SetPanel
        open={setsOpen}
        onOpenChange={setSetsOpen}
        sets={sets}
        currentSetId={currentSetId}
        canSave={canSaveNow}
        onSave={handleSave}
        onLoad={async (id) => {
          await handleLoad(id)
          setSetsOpen(false)
        }}
        onDelete={handleDelete}
        onRename={handleRename}
        onExport={handleExport}
        onToast={toast}
      />

      {/* Paper Detail Drawer / Modal */}
      {detail && (
        <PaperDetail
          paper={detail}
          setPapers={displayedGlancePapers}
          onClose={() => setDetail(null)}
          onCopyDoi={copyDoi}
          onToast={toast}
        />
      )}

      {/* Toasts */}
      <div className="fixed bottom-6 right-6 flex flex-col gap-2 z-[var(--p-z-toast)]">
        <AnimatePresence initial={false}>
          {toasts.map((t) => (
            <motion.div
              key={t.id}
              role="status"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 4 }}
              transition={{ duration: 0.18, ease: [0.4, 0, 0.2, 1] }}
              className={`max-w-[340px] px-3.5 py-2 text-xs font-medium rounded-lg border bg-popover shadow-pop ${
                t.isError ? 'text-rose-600 dark:text-rose-400 border-rose-500/30' : 'text-ink border-rule-strong'
              }`}
            >
              {t.text}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      {/* Command Palette */}
      <CommandPalette
        papers={papers}
        sets={sets}
        topic={draft.topic}
        canSave={canSaveNow}
        onRunSearch={(nextTopic) => {
          const next = { ...draft, topic: nextTopic }
          setDraft(next)
          setActiveParams(normalizeParams(next))
          runSearch(1, next)
        }}
        onOpenPaper={setDetail}
        onOpenSet={handleLoad}
        onSave={() => handleSave()}
        onOpenHelp={() => setHelpOpen(true)}
        onToggleTheme={toggleTheme}
      />
    </div>
  )
}
