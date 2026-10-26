import { SearchX, TriangleAlert, XCircle, Info, CheckCircle2, X } from 'lucide-react'

import { Skeleton, EmptyState, Banner } from './ui/feedback'

export { Banner }

const TONE_ICONS = { info: Info, warn: TriangleAlert, danger: XCircle, ok: CheckCircle2 }

/** Banner with a tone-matched glyph. The glyph is redundant with the colour. */
export function TonalBanner({ tone = 'info', children, className, ...props }) {
  const Icon = TONE_ICONS[tone]
  return (
    <Banner tone={tone} icon={Icon} className={className} {...props}>
      {children}
    </Banner>
  )
}

export function Loading({ rows = 6 }) {
  return (
    <div className="border border-rule rounded-lg bg-surface overflow-hidden" aria-hidden="true">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="px-3 py-2.5 rule-b">
          <Skeleton className="mb-1.5" style={{ width: `${88 - (i % 3) * 12}%`, height: 16 }} />
          <Skeleton className="mb-1.5" style={{ width: '40%' }} />
          <Skeleton style={{ width: '100%', height: 10 }} />
        </div>
      ))}
    </div>
  )
}

export { EmptyState }

const HELP_KEYS = [
  { keys: ['/'], sep: '', label: 'Focus search' },
  { keys: ['Ctrl', 'K'], sep: '+', label: 'Command palette' },
  { keys: ['j', 'k'], sep: '/', label: 'Next / previous paper' },
  { keys: ['Enter'], sep: '', label: 'Open paper' },
  { keys: ['Esc'], sep: '', label: 'Close' },
  { keys: ['?'], sep: '', label: 'Toggle help' },
]

/** Answers to the two questions a new user actually asks: what can I press,
 *  and where does the data come from. One screen, no prose. */
export function HelpPanel({ onClose, health }) {
  const sources = health?.sources || []

  return (
    <div className="bg-surface border border-rule rounded-lg px-3.5 py-3 stack-fade">
      <div className="flex items-center justify-between gap-3 mb-2.5">
        <h2 className="text-sm font-semibold text-ink">Help</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close help"
          className="grid place-items-center size-6 rounded-xs text-ink-3 hover:text-ink hover:bg-raised transition-colors duration-[var(--p-dur-micro)]"
        >
          <X size={14} aria-hidden="true" />
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 text-xs">
        <section aria-label="Keyboard shortcuts">
          <h3 className="micro mb-1.5">Keys</h3>
          <ul className="m-0 p-0 list-none grid grid-cols-[auto_1fr] items-center gap-x-2.5 gap-y-1">
            {HELP_KEYS.map(({ keys, sep, label }) => (
              <li key={label} className="contents">
                <span className="whitespace-nowrap">
                  {keys.map((key, i) => (
                    <span key={key}>
                      {i > 0 ? <span className="text-ink-3 mx-0.5">{sep}</span> : null}
                      <kbd className="kbd">{key}</kbd>
                    </span>
                  ))}
                </span>
                <span className="text-ink-2">{label}</span>
              </li>
            ))}
          </ul>
        </section>

        <section aria-label="Sources">
          <h3 className="micro mb-1">Sources{sources.length ? ` · ${sources.length}` : ''}</h3>
          {sources.length === 0 ? (
            <p className="text-[11px] text-ink-3">Source status unavailable.</p>
          ) : (
            <>
              <p className="text-[11px] leading-snug text-ink-2">
                {sources.map((source, i) => (
                  <span
                    key={source.id}
                    title={[source.note, source.metered ? 'metered' : 'unmetered']
                      .filter(Boolean)
                      .join(' · ')}
                  >
                    {i > 0 ? <span className="text-ink-3"> · </span> : null}
                    {source.name}
                  </span>
                ))}
              </p>
              <p className="text-[11px] leading-snug text-ink-3 mt-1">
                {sources.every((source) => source.pdfs) ? 'All direct PDF. ' : ''}
                Counts from Crossref and Semantic Scholar. Export: BibTeX, RIS, CSV, MD.
              </p>
            </>
          )}
        </section>
      </div>
    </div>
  )
}

export { SearchX }
