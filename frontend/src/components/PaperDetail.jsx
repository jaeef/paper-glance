import { useEffect, useMemo, useState } from 'react'
import {
  FileDown, BookOpen, Link2, Copy, Globe, OctagonX, FlaskConical,
  Building2, Eye, EyeOff, Trophy, Layers, CalendarClock, ChevronDown,
} from 'lucide-react'

import { fmtInt, fmtNum, citesPerYear, doiOf, cleanMarkup } from '../lib/format'
import { SOURCE_NAMES } from '../lib/sources'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from './ui/dialog'
import { Button } from './ui/button'
import { Badge } from './ui/badge'
import { Banner } from './ui/feedback'

const LICENSE_LABELS = {
  'cc-by': 'CC BY: share and adapt with attribution',
  'cc-by-sa': 'CC BY-SA: share alike',
  'cc-by-nc': 'CC BY-NC: non-commercial only',
  'cc-by-nc-sa': 'CC BY-NC-SA: non-commercial, share alike',
  'cc-by-nd': 'CC BY-ND: no derivatives',
  'cc-by-nc-nd': 'CC BY-NC-ND: non-commercial, no derivatives',
  'cc0': 'CC0: public domain dedication',
}

const OA_VERSION_LABELS = {
  publishedVersion: 'Published version (peer reviewed)',
  acceptedVersion: 'Accepted manuscript (peer reviewed)',
  submittedVersion: 'Submitted preprint (not peer reviewed)',
}

const AUTHORS_SHOWN = 6
const ABSTRACT_CLAMP = 700 // characters before "Show more"

function Meta({ k, v }) {
  // A field with no value renders as absent, never as a placeholder.
  if (v === null || v === undefined || v === '') return null
  return (
    <div className="min-w-0">
      <dt className="micro mb-0.5">{k}</dt>
      <dd className="text-sm break-words">{v}</dd>
    </div>
  )
}

function Stat({ label, value, hint }) {
  const absent = value === null || value === undefined || value === ''
  return (
    <div className="min-w-0 px-3 py-2">
      <div className="micro mb-0.5 truncate">{label}</div>
      <div className={`text-lg font-bold leading-tight tnum truncate ${absent ? 'text-ink-3' : 'text-ink'}`}>
        {absent ? '—' : value}
      </div>
      {hint ? <div className="text-[11px] text-ink-3 truncate mt-0.5">{hint}</div> : null}
    </div>
  )
}

/** Where this paper sits in the set on screen. Arithmetic only. */
function setContext(paper, setPapers) {
  if (!setPapers || setPapers.length < 2) return []
  const lines = []
  if (paper.cited_by_count != null) {
    const counted = setPapers.filter((p) => p.cited_by_count != null)
    const rank = 1 + counted.filter((p) => p.cited_by_count > paper.cited_by_count).length
    lines.push({
      icon: Trophy,
      text: <><b>#{rank}</b> of {counted.length} by citations{counted.length < setPapers.length ? ' (papers with a count)' : ''}</>,
    })
  }
  if (paper.subfield) {
    const same = setPapers.filter((p) => p.subfield === paper.subfield).length
    lines.push({
      icon: Layers,
      text: <><b>{same}</b> of {setPapers.length} papers are in {paper.subfield} ({Math.round((same / setPapers.length) * 100)}%)</>,
    })
  }
  if (paper.year) {
    const dated = setPapers.filter((p) => p.year)
    const pct = (n) => Math.round((n / dated.length) * 100)
    const older = pct(dated.filter((p) => p.year < paper.year).length)
    const newer = pct(dated.filter((p) => p.year > paper.year).length)
    lines.push({
      icon: CalendarClock,
      text: older >= newer
        ? <>Newer than <b>{older}%</b> of the set</>
        : <>Older than <b>{newer}%</b> of the set</>,
    })
  }
  return lines
}

/**
 * Paper inspector, docked right so the list stays visible while you read.
 * Order follows the question a reader asks: what is it, can I read it, does
 * it matter here, what does it say, then the fine print.
 */
export default function PaperDetail({ paper, setPapers, onClose, onCopyDoi, onToast }) {
  const [pdfPreview, setPdfPreview] = useState(false)
  const [allAuthors, setAllAuthors] = useState(false)
  const [fullAbstract, setFullAbstract] = useState(false)

  useEffect(() => {
    setPdfPreview(false)
    setAllAuthors(false)
    setFullAbstract(false)
  }, [paper?.id])

  const context = useMemo(() => (paper ? setContext(paper, setPapers) : []), [paper, setPapers])

  if (!paper) return null

  const doi = doiOf(paper)
  const cpy = citesPerYear(paper)
  const abstract = paper.has_abstract ? cleanMarkup(paper.abstract) : null
  const longAbstract = abstract && abstract.length > ABSTRACT_CLAMP
  const authors = paper.authors || []
  const shownAuthors = allAuthors ? authors : authors.slice(0, AUTHORS_SHOWN)
  const venueName = paper.venue?.name

  // The single best way to read it, promoted to the primary button.
  const primaryRead = paper.pdf_url
    ? { href: paper.pdf_url, icon: FileDown, label: 'Read PDF' }
    : paper.ar5iv_url
      ? { href: paper.ar5iv_url, icon: BookOpen, label: 'Read on ar5iv' }
      : paper.oa_landing_page
        ? { href: paper.oa_landing_page, icon: Globe, label: paper.is_oa ? 'Read free' : 'Publisher page' }
        : null

  const copy = (text, what) =>
    navigator.clipboard
      .writeText(text)
      .then(() => onToast(`${what} copied`))
      .catch(() => onToast('Could not access the clipboard', true))

  const access = paper.pdf_url
    ? 'Free PDF'
    : paper.is_oa
      ? 'Open access'
      : paper.is_oa === false
        ? 'Closed'
        : null

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose() }}>
      <DialogContent side="right" className="p-0">
        <div className="px-5 pt-5 pb-4 rule-b bg-surface-raised/40">
          <div className="flex items-center gap-1.5 flex-wrap mb-2 text-[11px] text-ink-3">
            {paper.source && (
              <span className="font-semibold uppercase tracking-wide">{SOURCE_NAMES[paper.source] || paper.source}</span>
            )}
            {paper.year && <span>· {paper.year}</span>}
            {paper.venue?.type && <span>· {paper.venue.type}</span>}
          </div>

          <DialogHeader>
            <DialogTitle
              className={`text-xl leading-snug pr-8 ${paper.is_retracted ? 'line-through text-ink-3' : ''}`}
            >
              {cleanMarkup(paper.title) || 'Untitled'}
            </DialogTitle>
            {(paper.subfield || venueName) && (
              <DialogDescription className="text-xs">
                {[paper.subfield, venueName].filter(Boolean).join(' · ')}
              </DialogDescription>
            )}
          </DialogHeader>

          {authors.length > 0 && (
            <p className="mt-2 text-sm text-ink-2 leading-relaxed">
              {shownAuthors.map((a) => a.name).join(', ')}
              {authors.length > AUTHORS_SHOWN && (
                <button
                  type="button"
                  className="ml-1 text-primary hover:underline"
                  onClick={() => setAllAuthors((v) => !v)}
                >
                  {allAuthors ? 'show fewer' : `+${authors.length - AUTHORS_SHOWN} more`}
                </button>
              )}
            </p>
          )}

          <div className="flex flex-wrap gap-2 mt-4">
            {primaryRead ? (
              <Button as="a" variant="primary" href={primaryRead.href} target="_blank" rel="noopener noreferrer">
                <primaryRead.icon size={14} /> {primaryRead.label}
              </Button>
            ) : (
              <span className="text-xs italic text-ink-3 self-center">No free full text found.</span>
            )}
            {paper.pdf_url && (
              <Button variant="ghost" onClick={() => setPdfPreview((v) => !v)} aria-pressed={pdfPreview}>
                {pdfPreview ? <EyeOff size={14} /> : <Eye size={14} />} {pdfPreview ? 'Hide preview' : 'Preview'}
              </Button>
            )}
            {paper.ar5iv_url && primaryRead?.href !== paper.ar5iv_url && (
              <Button as="a" variant="ghost" href={paper.ar5iv_url} target="_blank" rel="noopener noreferrer"
                title="ar5iv renders any arXiv paper as free HTML">
                <BookOpen size={14} /> ar5iv
              </Button>
            )}
            {paper.oa_landing_page && primaryRead?.href !== paper.oa_landing_page && (
              <Button as="a" variant="ghost" href={paper.oa_landing_page} target="_blank" rel="noopener noreferrer">
                <Globe size={14} /> Publisher
              </Button>
            )}
            {doi && (
              <Button as="a" variant="ghost" href={`https://doi.org/${doi}`} target="_blank" rel="noopener noreferrer">
                <Link2 size={14} /> DOI
              </Button>
            )}
          </div>
        </div>

        <div className="px-5 py-4 flex flex-col gap-4">
          {paper.is_retracted && (
            <Banner tone="danger">
              <OctagonX size={14} className="inline mr-1 -mt-0.5" />
              Flagged as <strong>retracted</strong>. Treat its results with suspicion.
            </Banner>
          )}
          {paper.oa_version === 'submittedVersion' && (
            <Banner tone="warn">
              <FlaskConical size={14} className="inline mr-1 -mt-0.5" />
              <strong>Preprint</strong>, not peer reviewed. A journal version may differ.
            </Banner>
          )}

          {pdfPreview && paper.pdf_url && (
            <div className="rounded-md border border-rule overflow-hidden bg-raised">
              <iframe
                src={paper.pdf_url}
                title={`PDF preview: ${paper.title || 'paper'}`}
                className="w-full h-[60vh] bg-canvas"
                loading="lazy"
              />
            </div>
          )}

          <div className="grid grid-cols-4 divide-x divide-rule rounded-lg border border-rule bg-surface">
            <Stat
              label="Citations"
              value={paper.cited_by_count == null ? null : fmtInt(paper.cited_by_count)}
              hint={paper.cited_by_count == null ? 'no data' : paper.citation_source || 'free source'}
            />
            <Stat label="Per year" value={cpy === null ? null : fmtNum(cpy, 1)} hint={cpy === null ? 'n/a' : 'average'} />
            <Stat label="Published" value={paper.year ?? null} hint={paper.publication_date || null} />
            <Stat label="Access" value={access} hint={paper.license || null} />
          </div>

          {context.length > 0 && (
            <section className="rounded-lg border border-primary/25 bg-primary/5 px-3.5 py-3">
              <h3 className="micro mb-2 text-primary">In this set</h3>
              <ul className="flex flex-col gap-1.5">
                {context.map(({ icon: Icon, text }, i) => (
                  <li key={i} className="flex items-center gap-2 text-sm text-ink-2">
                    <Icon size={14} className="text-primary shrink-0" aria-hidden />
                    <span>{text}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section>
            <div className="flex items-center justify-between mb-1.5">
              <h3 className="micro">Abstract</h3>
              {abstract && (
                <Button size="sm" variant="ghost" onClick={() => copy(abstract, 'Abstract')} aria-label="Copy abstract">
                  <Copy size={12} /> Copy
                </Button>
              )}
            </div>
            {abstract ? (
              <>
                <p className="text-[14.5px] leading-[1.7] text-ink-2 break-words">
                  {longAbstract && !fullAbstract ? `${abstract.slice(0, ABSTRACT_CLAMP).trimEnd()}…` : abstract}
                </p>
                {longAbstract && (
                  <button
                    type="button"
                    className="mt-1 text-xs font-medium text-primary hover:underline"
                    onClick={() => setFullAbstract((v) => !v)}
                  >
                    {fullAbstract ? 'Show less' : 'Show full abstract'}
                  </button>
                )}
              </>
            ) : (
              <p className="text-sm italic text-ink-3">No abstract available for this record.</p>
            )}
          </section>

          {(paper.topics?.length > 0 || paper.keywords?.length > 0) && (
            <section>
              <h3 className="micro mb-1.5">Topics</h3>
              <div className="flex flex-wrap gap-1">
                {[...new Set([...(paper.topics || []), ...(paper.keywords || []).slice(0, 8)])].map((t) => (
                  <Badge key={t} tone="info">{t}</Badge>
                ))}
              </div>
            </section>
          )}

          <section className="flex flex-wrap gap-2">
            {doi && (
              <Button size="sm" onClick={() => onCopyDoi(doi)}>
                <Copy size={12} /> Copy DOI
              </Button>
            )}
            {paper.title && (
              <Button size="sm" onClick={() => copy(cleanMarkup(paper.title), 'Title')}>
                <Copy size={12} /> Copy title
              </Button>
            )}
          </section>

          {/* Fine print, folded away: most readers never need it, and when
              they do it is one click, not a scroll past it every time. */}
          <details className="group rounded-lg border border-rule">
            <summary className="flex items-center justify-between cursor-pointer select-none px-3.5 py-2.5 text-sm font-medium text-ink-2 hover:text-ink list-none">
              Publication &amp; identifiers
              <ChevronDown size={14} className="transition-transform group-open:rotate-180" aria-hidden />
            </summary>
            <dl className="grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-3 px-3.5 pb-3.5 pt-1">
              <Meta k="Published in" v={venueName} />
              <Meta k="Publisher" v={paper.venue?.publisher} />
              <Meta k="Date" v={paper.publication_date || paper.year} />
              <Meta k="Volume / issue / page" v={[paper.volume, paper.issue, paper.first_page].filter(Boolean).join(' · ') || null} />
              <Meta k="Open access" v={[paper.oa_status, OA_VERSION_LABELS[paper.oa_version] || paper.oa_version].filter(Boolean).join(', ') || null} />
              <Meta k="Licence" v={LICENSE_LABELS[paper.license] || paper.license} />
              <Meta k="DOI" v={doi} />
              <Meta k="arXiv" v={paper.arxiv_id} />
              <Meta k="Language" v={paper.language} />
              <Meta k="Field" v={[paper.domain, paper.field, paper.subfield].filter(Boolean).join(' › ') || null} />
              <Meta k="Found via" v={SOURCE_NAMES[paper.source] || paper.source} />
            </dl>
          </details>

          {paper.venue?.type && (
            <p className="text-[11px] text-ink-3 flex items-center gap-1">
              <Building2 size={11} aria-hidden /> Listed as a {paper.venue.type}
              {paper.citation_source ? ` · citation count from ${paper.citation_source}` : ''}
            </p>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
