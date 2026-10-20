import { FileDown, FlaskConical, OctagonX, Lock, FileText } from 'lucide-react'

import { fmtInt, fmtCompact, DASH } from '../lib/format'
import { Badge } from './ui/badge'

/**
 * One line of numbers. The previous version was a seven-panel grid, which is
 * a lot of chrome for arithmetic a user reads once.
 *
 * Note there is no venue-impact figure here. FWCI, citation percentile and
 * 2-yr mean citedness all came from OpenAlex, whose API now requires a key.
 * A field that is permanently absent belongs in the help text, not in a
 * column that renders an em-dash forever.
 */
export default function SummaryBar({ glance, meta }) {
  if (!glance) return null

  const span =
    glance.year_min === null || glance.year_max === null
      ? DASH
      : glance.year_min === glance.year_max
        ? String(glance.year_min)
        : `${glance.year_min}–${glance.year_max}`

  const freePct = glance.paper_count
    ? Math.round((glance.with_pdf_count / glance.paper_count) * 100)
    : 0

  return (
    <div
      className="flex flex-wrap items-center gap-2 mb-2 px-3 py-1.5 text-xs text-ink-2 bg-surface/80 backdrop-blur-xs border border-rule rounded-lg shadow-xs"
      role="group"
      aria-label="Result summary"
    >
      <Badge tone="info" className="font-semibold px-2 py-0.5">
        {fmtInt(glance.paper_count)} papers
      </Badge>

      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-ink-2 bg-surface-raised/60 border border-rule">
        <span className="text-ink-3">Years:</span>
        <span className="font-medium text-ink">{span}</span>
      </span>

      <Badge tone="warn" className="px-2 py-0.5">
        {fmtCompact(glance.total_citations)} citations
      </Badge>

      <Badge tone="violet" className="px-2 py-0.5">
        {glance.clusters.length} {glance.clusters.length === 1 ? 'subfield' : 'subfields'}
      </Badge>

      <Badge tone={freePct >= 50 ? 'ok' : 'muted'} className="px-2 py-0.5">
        {glance.with_pdf_count} free PDFs ({freePct}%)
      </Badge>

      {meta?.served_from_cache && (
        <Badge tone="cyan" className="ml-auto font-normal">
          ⚡ cached (0ms)
        </Badge>
      )}
    </div>
  )
}

export function VenueCell({ paper }) {
  const venue = paper.venue
  if (!venue?.name) return <span className="text-ink-3">{DASH}</span>
  return (
    <>
      <span className="block truncate text-xs text-ink-2" title={venue.name}>
        {venue.name}
      </span>
      <span className="text-xs text-ink-3 tnum">{venue.type || DASH}</span>
    </>
  )
}

/**
 * Signal chips.
 *
 * Each one pairs a glyph with a label, so the meaning survives greyscale,
 * forced-colors and every form of colour-vision deficiency. Colour is the
 * third channel here, not the first.
 */
export function SignalChips({ paper }) {
  const chips = []

  if (paper.is_retracted) {
    chips.push(
      <Badge key="r" tone="danger" icon={OctagonX}>
        Retracted
      </Badge>,
    )
  }
  if (paper.pdf_url) {
    chips.push(
      <Badge key="pdf" tone="ok" icon={FileDown}>
        Free PDF
      </Badge>,
    )
  } else if (paper.oa_landing_page && paper.is_oa) {
    chips.push(
      <Badge key="free" tone="ok" icon={FileDown}>
        Free to read
      </Badge>,
    )
  }
  // Restricted is achromatic on purpose: green is scarce enough that it should
  // mean exactly one thing, and its absence is the signal.
  if (paper.license) {
    chips.push(
      <Badge key="lic" tone="restricted" icon={Lock}>
        {paper.license}
      </Badge>,
    )
  }
  if (paper.oa_version === 'submittedVersion') {
    chips.push(
      <Badge key="pre" tone="warn" icon={FlaskConical}>
        Preprint
      </Badge>,
    )
  }
  if (paper.source) {
    const names = {
      openaire: 'OpenAIRE', hal: 'HAL', arxiv: 'arXiv', epmc: 'Europe PMC', doaj: 'DOAJ',
    }
    chips.push(
      <Badge key="src" tone="cyan" icon={FileText}>
        {names[paper.source] || paper.source}
      </Badge>,
    )
  }

  return chips.length ? <div className="flex flex-wrap items-center gap-1">{chips}</div> : null
}
