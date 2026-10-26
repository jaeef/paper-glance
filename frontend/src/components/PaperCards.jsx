import { FileDown, Link2 } from 'lucide-react'

import { fmtInt, fmtNum, authorLine, venueLine, citesPerYear, doiOf, cleanMarkup } from '../lib/format'
import { SignalChips } from './SummaryBar'

/** Abstract length shown per density. A 3000-character abstract is real, and
 *  rendering it in full is what broke the card grid. */
const ABSTRACT_LINES = { compact: 1, default: 2, comfortable: 4 }

function clampText(text, max) {
  if (!text) return ''
  const clean = cleanMarkup(text)
  return clean.length <= max ? clean : `${clean.slice(0, max).trimEnd()}…`
}

function clampLines(text, lines) {
  return clampText(text, lines * 190)
}

/**
 * Card view. The secondary surface, for when you want visual scanning over a
 * handful of papers rather than triage over fifty. Flat surface, hairline
 * border — no nested boxes, because a page of rounded rectangles stops meaning
 * "container" and the layout stops meaning anything.
 */
export default function PaperCards({ papers, selectedId, onSelect, density = 'default', index }) {
  const lines = ABSTRACT_LINES[density] || ABSTRACT_LINES.default

  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(330px,1fr))] auto-rows-fr gap-3">
      {papers.map((paper, i) => {
        const venue = venueLine(paper)
        const doi = doiOf(paper)
        const selected = paper.id === selectedId
        const velocity = citesPerYear(paper)
        const paperIndex = index ? index(paper, i) : i + 1

        return (
          <article
            key={paper.id}
            data-paper={paper.id}
            tabIndex={selected ? 0 : -1}
            aria-selected={selected}
            onClick={() => onSelect(paper)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onSelect(paper)
              }
            }}
            className={`flex flex-col gap-2 p-3.5 rounded-lg border bg-surface cursor-pointer transition-colors duration-[var(--p-dur-micro)] overflow-hidden ${
              selected ? 'border-accent bg-active' : 'border-rule hover:border-rule-strong hover:bg-raised'
            }`}
          >
            <div className="flex items-start justify-between gap-2.5">
              <h3
                className={`flex-1 font-medium leading-snug break-words overflow-hidden ${
                  density === 'comfortable' ? 'text-lg' : 'text-md'
                } ${paper.is_retracted ? 'line-through text-ink-3' : 'text-ink'}`}
                style={{
                  display: '-webkit-box',
                  WebkitBoxOrient: 'vertical',
                  WebkitLineClamp: 2,
                  minHeight: '2.5em',
                }}
              >
                {cleanMarkup(paper.title) || 'Untitled'}
              </h3>
              <span className="text-[11px] font-mono text-ink-3 tnum shrink-0 opacity-60 pt-0.5">
                #{paperIndex}
              </span>
            </div>

            {authorLine(paper) && (
              <div className="text-xs text-ink-3 truncate">{authorLine(paper)}</div>
            )}

            {/* Bounded lines AND a bounded string. The line clamp alone is not
                enough: a long unbreakable token still overflows. */}
            {paper.has_abstract ? (
              <p
                className="text-xs text-ink-2 break-words overflow-hidden"
                style={{
                  display: '-webkit-box',
                  WebkitBoxOrient: 'vertical',
                  WebkitLineClamp: lines,
                  minHeight: `${(lines * 1.55).toFixed(2)}em`,
                }}
                title={clampText(paper.abstract, 400)}
              >
                {clampLines(paper.abstract, lines)}
              </p>
            ) : (
              <p
                className="text-xs italic text-ink-3"
                style={{ minHeight: `${(lines * 1.55).toFixed(2)}em` }}
              >
                No abstract available.
              </p>
            )}

            <div className="flex gap-4 text-xs text-ink-2 tnum">
              <span>{paper.year ?? '—'}</span>
              <span
                title={
                  paper.cited_by_count === null || paper.cited_by_count === undefined
                    ? 'No free source returned a citation count'
                    : `Citations reported by ${paper.citation_source || 'a free source'}`
                }
              >
                {fmtInt(paper.cited_by_count)} cites
              </span>
              {velocity !== null && <span>{fmtNum(velocity, 1)}/yr</span>}
            </div>

            {venue && <div className="text-xs text-ink-3 truncate">{venue}</div>}

            <div className="mt-auto pt-2 flex flex-wrap gap-2 items-center">
              <SignalChips paper={paper} />
              {/* New tab, with stopPropagation so the card's own onClick does not
                  also open the inspector. A real anchor click keeps user
                  activation, so this opens a tab rather than being suppressed. */}
              {paper.pdf_url && (
                <a
                  className="inline-flex items-center gap-1 text-xs font-medium text-ok hover:opacity-80 transition-opacity duration-[var(--p-dur-micro)]"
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
                  className="inline-flex items-center gap-1 text-xs font-medium text-accent-ink hover:opacity-80 transition-opacity duration-[var(--p-dur-micro)]"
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
            </div>
          </article>
        )
      })}
    </div>
  )
}
