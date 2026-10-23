import { SearchX, TriangleAlert, XCircle, Info, CheckCircle2 } from 'lucide-react'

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

/** Short answers to the questions a new user actually asks. */
export function HelpPanel({ onClose, health }) {
  const sources = health?.sources || []
  const helpers = health?.helpers || []

  return (
    <div className="bg-surface border border-rule rounded-lg p-5 stack-fade">
      <div className="flex items-start justify-between gap-4 mb-4">
        <h2 className="text-lg font-semibold">Help</h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close help"
          className="text-ink-3 hover:text-ink transition-colors duration-[var(--p-dur-micro)] text-xl leading-none px-1.5 py-0.5 rounded-xs"
        >
          ×
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        {/* Keyboard Shortcuts */}
        <section className="p-3.5 rounded-lg bg-surface-raised/40 border border-rule">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-ink mb-2">
            Keyboard Shortcuts
          </h3>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 items-center m-0">
            <dt><kbd className="kbd">/</kbd></dt>
            <dd className="m-0 text-ink-2">Focus search bar</dd>
            <dt><kbd className="kbd">Ctrl</kbd>+<kbd className="kbd">K</kbd></dt>
            <dd className="m-0 text-ink-2">Command palette</dd>
            <dt><kbd className="kbd">j</kbd> / <kbd className="kbd">k</kbd></dt>
            <dd className="m-0 text-ink-2">Next / previous paper</dd>
            <dt><kbd className="kbd">Enter</kbd></dt>
            <dd className="m-0 text-ink-2">Open paper details</dd>
            <dt><kbd className="kbd">Esc</kbd></dt>
            <dd className="m-0 text-ink-2">Close drawer or help</dd>
            <dt><kbd className="kbd">?</kbd></dt>
            <dd className="m-0 text-ink-2">Toggle this help</dd>
          </dl>
        </section>

        {/* Sources & Capabilities */}
        <section className="p-3.5 rounded-lg bg-surface-raised/40 border border-rule flex flex-col justify-between">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ink mb-2">
              Sources & Data
            </h3>
            <div className="flex flex-col gap-1.5 mb-2.5">
              {sources.map((source) => (
                <div
                  key={source.id}
                  className="rounded bg-surface border border-rule px-2 py-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-ink-2">
                      {source.position}. {source.name}
                    </span>
                    <span className="text-[10px] text-ink-3 whitespace-nowrap">
                      {source.pdfs ? 'direct PDFs' : 'no direct PDFs'}
                      {' · '}
                      {source.metered ? 'metered' : 'unmetered'}
                    </span>
                  </div>
                  {source.note ? (
                    <p className="text-[11px] text-ink-3 mt-0.5 leading-snug">{source.note}</p>
                  ) : null}
                </div>
              ))}
            </div>
            <p className="text-ink-3 leading-relaxed">
              Enriched with Crossref citations (DOI and exact-title matching), Semantic Scholar metadata, and direct PDF downloads.
            </p>
          </div>

          <div className="pt-2 border-t border-rule mt-2 text-ink-3">
            Export saved sets anytime as BibTeX, RIS, CSV, or Markdown.
          </div>
        </section>
      </div>
    </div>
  )
}

export { SearchX }
