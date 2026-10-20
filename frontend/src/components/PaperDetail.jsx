import {
  FileDown, BookOpen, Link2, Copy, Globe, OctagonX, FlaskConical,
  Lock, Building2, LockKeyhole, Database,
} from 'lucide-react'

import { fmtInt, fmtNum, citesPerYear, doiOf, cleanMarkup } from '../lib/format'
import { SOURCE_NAMES } from '../lib/sources'
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from './ui/dialog'
import { Button } from './ui/button'
import { Badge } from './ui/badge'
import { Banner } from './ui/feedback'

function Meta({ k, v, title }) {
  // A field with no value renders as absent, not as an empty cell. This is
  // the rule the whole codebase is built on: no default-valued data, ever.
  if (v === null || v === undefined || v === '') return null
  return (
    <div title={title}>
      <div className="micro mb-0.5">{k}</div>
      <div className="text-sm break-words">{v}</div>
    </div>
  )
}

const TILE_TONES = {
  ok: 'border-ok-border bg-ok-bg text-ok',
  accent: 'border-rule-strong bg-accent-wash text-accent-ink',
  neutral: 'border-rule bg-raised text-ink',
}

/** One headline number, tinted by what it means.
 *
 *  `value === null` renders an em-dash and the reason it is missing, never a
 *  zero. A tile reading "0 citations" for a paper whose count was never looked
 *  up is the exact fabrication this project refuses to commit. */
function MetricTile({ label, value, hint, tone = 'neutral' }) {
  const absent = value === null || value === undefined || value === ''
  return (
    <div
      className={`rounded-md border px-2.5 py-2 min-w-0 ${TILE_TONES[tone] || TILE_TONES.neutral}`}
    >
      <div className="micro mb-0.5 truncate">{label}</div>
      <div className={`text-xl font-bold leading-tight tnum truncate ${absent ? 'opacity-45' : ''}`}>
        {absent ? '—' : value}
      </div>
      {hint ? <div className="text-xs opacity-70 truncate mt-0.5">{hint}</div> : null}
    </div>
  )
}

const LICENSE_LABELS = {
  'cc-by': 'CC BY — free to share and adapt with attribution',
  'cc-by-sa': 'CC BY-SA — share alike',
  'cc-by-nc': 'CC BY-NC — non-commercial only',
  'cc-by-nc-sa': 'CC BY-NC-SA — non-commercial, share alike',
  'cc-by-nd': 'CC BY-ND — no derivatives',
  'cc-by-nc-nd': 'CC BY-NC-ND — non-commercial, no derivatives',
  'cc0': 'CC0 — public domain dedication',
}

const OA_VERSION_LABELS = {
  publishedVersion: 'Published version (peer reviewed)',
  acceptedVersion: 'Accepted manuscript (peer reviewed)',
  submittedVersion: 'Submitted preprint — NOT peer reviewed',
}

/**
 * Paper inspector.
 *
 * Presented as a docked side panel, not a centred modal. Reading a set means
 * holding one paper in view while scanning the others, and a centred overlay
 * hides exactly the thing you are comparing against. Radix still supplies the
 * focus trap, scroll lock and Escape handling; the change is that it no longer
 * covers the list.
 */
export default function PaperDetail({ paper, onClose, onCopyDoi, onToast }) {
  if (!paper) return null

  const venue = paper.venue
  const doi = doiOf(paper)
  const cpy = citesPerYear(paper)

  async function copyAbstract() {
    if (!paper.abstract) return
    try {
      await navigator.clipboard.writeText(cleanMarkup(paper.abstract))
      onToast('Abstract copied')
    } catch {
      onToast('Could not access the clipboard', true)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => { if (!open) onClose() }}>
      <DialogContent side="right" className="p-5">
        <DialogHeader>
          <DialogTitle
            className={paper.is_retracted ? 'line-through text-ink-3' : undefined}
          >
            {cleanMarkup(paper.title) || 'Untitled'}
          </DialogTitle>
          {paper.subfield ? (
            <DialogDescription>
              {[paper.domain, paper.field, paper.subfield].filter(Boolean).join(' › ')}
            </DialogDescription>
          ) : null}
        </DialogHeader>

        <div className="flex flex-col gap-3">
          {paper.is_retracted && (
            <Banner tone="danger">
              This record is flagged as <strong>retracted</strong>. Treat its results with suspicion.
            </Banner>
          )}

          {paper.oa_version === 'submittedVersion' && (
            <Banner tone="warn">
              This is a <strong>preprint</strong>. It has not been peer reviewed. A journal version
              may exist with different content.
            </Banner>
          )}

          {/* Headline numbers first, each in its own tinted tile. This is the
              thing a reader wants before they commit to the abstract, and it
              was previously buried in a 13-cell grid below the text. */}
          <div className="grid grid-cols-3 gap-2">
            <MetricTile
              label="Citations"
              value={paper.cited_by_count === null || paper.cited_by_count === undefined
                ? null
                : fmtInt(paper.cited_by_count)}
              hint={
                paper.cited_by_count === null || paper.cited_by_count === undefined
                  ? 'no data'
                  : (paper.citation_source || 'free source')
              }
              tone="ok"
            />
            <MetricTile
              label="Per year"
              value={cpy === null ? null : fmtNum(cpy, 1)}
              hint={cpy === null ? 'needs a year' : 'since publication'}
              tone="accent"
            />
            <MetricTile
              label="Published"
              value={paper.year ?? null}
              hint={paper.publication_date || null}
              tone="neutral"
            />
          </div>

          {/* Signal badges, each coloured by meaning. Green means free to read
              and nothing else; a preprint is amber; restricted is achromatic. */}
          <div className="flex flex-wrap gap-1.5">
            {paper.is_retracted && (
              <Badge tone="danger" icon={OctagonX}>Retracted</Badge>
            )}
            {paper.pdf_url ? (
              <Badge tone="ok" icon={FileDown}>Free PDF</Badge>
            ) : paper.oa_landing_page && paper.is_oa ? (
              <Badge tone="ok" icon={BookOpen}>Free to read</Badge>
            ) : null}
            {paper.oa_version === 'submittedVersion' && (
              <Badge tone="warn" icon={FlaskConical}>Preprint</Badge>
            )}
            {paper.license && (
              <Badge tone="restricted" icon={Lock}>{paper.license}</Badge>
            )}
            {paper.venue?.type && (
              <Badge tone="info" icon={Building2}>{paper.venue.type}</Badge>
            )}
            {paper.is_oa === false && (
              <Badge tone="muted" icon={LockKeyhole}>Not open access</Badge>
            )}
            {paper.source && (
              <Badge tone="muted" icon={Database}>{SOURCE_NAMES[paper.source] || paper.source}</Badge>
            )}
          </div>

          {paper.license && LICENSE_LABELS[paper.license] && (
            <p className="text-xs text-ink-3">
              Licence: {LICENSE_LABELS[paper.license]}
            </p>
          )}

          {paper.has_abstract ? (
            <section>
              <h3 className="micro mb-1.5">Abstract</h3>
              <p className="text-md leading-relaxed text-ink-2 break-words">{cleanMarkup(paper.abstract)}</p>
            </section>
          ) : (
            <p className="text-sm italic text-ink-3 border-l-2 border-rule-strong pl-3 py-1.5 bg-raised rounded-r-md">
              This record has no abstract. Nothing is substituted here — a fabricated summary would
              be worse than an absent one.
            </p>
          )}

          {paper.authors?.length > 0 && (
            <section>
              <h3 className="micro mb-1.5">
                Authors {paper.authors.length > 12 ? `(${paper.authors.length})` : ''}
              </h3>
              <div className="flex flex-wrap gap-1">
                {paper.authors.slice(0, 20).map((author) => (
                  <span
                    key={author.id || author.name}
                    className="text-xs px-1.5 py-1 rounded-xs border border-rule bg-raised"
                  >
                    {author.name}
                  </span>
                ))}
                {paper.authors.length > 20 && (
                  <span className="text-xs px-1.5 py-1 rounded-xs border border-rule bg-raised text-ink-3">
                    +{paper.authors.length - 20} more
                  </span>
                )}
              </div>
            </section>
          )}

          {/* Grouped rather than one flat 13-cell grid: a reader looking for
              "where was this published" should not have to scan past citation
              counts. Every cell still renders only when the value exists, so
              these grids have holes by design rather than dashes. */}
          <section className="pt-3 rule-t">
            <h3 className="micro mb-2">Publication</h3>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-3">
              <Meta k="Published in" v={venue?.name} />
              <Meta k="Type" v={venue?.type} title="journal, conference, repository or book" />
              <Meta k="Publisher" v={venue?.publisher} />
              <Meta k="Published" v={paper.publication_date || paper.year} />
              <Meta
                k="Volume / issue / page"
                v={
                  [paper.volume, paper.issue, paper.first_page].filter(Boolean).join(' · ') || null
                }
              />
            </div>
          </section>

          <section className="pt-3 rule-t">
            <h3 className="micro mb-2">Access &amp; identifiers</h3>
            <div className="grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-3">
              <Meta
                k="Open access"
                v={[
                  paper.oa_status,
                  paper.oa_version ? OA_VERSION_LABELS[paper.oa_version] || paper.oa_version : null,
                ]
                  .filter(Boolean)
                  .join(' — ') || null}
              />
              <Meta
                k="Free full text"
                v={paper.pdf_url ? 'Direct PDF' : paper.oa_landing_page ? 'Publisher page (open access)' : null}
              />
              <Meta k="Source" v={SOURCE_NAMES[paper.source] || paper.source} />
              <Meta k="DOI" v={doi} />
              <Meta k="Language" v={paper.language} />
              <Meta k="Field" v={paper.subfield} />
              <Meta k="References" v={paper.referenced_works_count} />
            </div>
          </section>

          {paper.topics?.length > 0 && (
            <section>
              <h3 className="micro mb-1.5">Topics</h3>
              <div className="flex flex-wrap gap-1">
                {paper.topics.map((topic) => (
                  <Badge key={topic} tone="info">{topic}</Badge>
                ))}
                {paper.keywords?.slice(0, 8).map((keyword) => (
                  <Badge key={`k-${keyword}`} tone="muted">{keyword}</Badge>
                ))}
              </div>
            </section>
          )}

          {/* Every outbound link opens in the same tab. A link inside a row
              whose own onClick opens the inspector asks the browser for a new
              tab from a gesture it never received, so the popup blocker
              suppresses it silently and it reads as a blank page. Ctrl/Cmd-click
              and middle-click still open one, because those are real gestures. */}
          {/* Actions split into "read it" and "work with it". Six undifferentiated
              buttons in a row give no hint that one of them is the whole point.
              Every outbound link opens in a new tab so the set you assembled
              stays exactly where you left it. */}
          <div className="pt-3 rule-t">
            <h3 className="micro mb-2">Read</h3>
            <div className="flex flex-wrap gap-2">
              {paper.pdf_url ? (
                <Button as="a" variant="primary" href={paper.pdf_url}
                  target="_blank" rel="noopener noreferrer">
                  <FileDown size={14} /> Open PDF
                </Button>
              ) : null}
              {paper.ar5iv_url && (
                <Button as="a" href={paper.ar5iv_url}
                  target="_blank" rel="noopener noreferrer"
                  title="ar5iv renders any arXiv paper as free HTML. No download, no account.">
                  <BookOpen size={14} /> Read on ar5iv
                </Button>
              )}
              {paper.oa_landing_page && (
                <Button as="a" href={paper.oa_landing_page}
                  target="_blank" rel="noopener noreferrer">
                  <Globe size={14} />
                  {paper.source === 'doaj' ? 'Read free (publisher)' : 'Publisher page'}
                </Button>
              )}
              {!paper.pdf_url && !paper.ar5iv_url && !paper.oa_landing_page && (
                <p className="text-xs italic text-ink-3">
                  No free full text was found for this record. The abstract above is all that is
                  available.
                </p>
              )}
            </div>
          </div>

          <div>
            <h3 className="micro mb-2">Cite &amp; copy</h3>
            <div className="flex flex-wrap gap-2">
              {doi && (
                <>
                  <Button as="a" href={`https://doi.org/${doi}`}
                    target="_blank" rel="noopener noreferrer">
                    <Link2 size={14} /> Resolve DOI
                  </Button>
                  <Button onClick={() => onCopyDoi(doi)}>
                    <Copy size={14} /> Copy DOI
                  </Button>
                </>
              )}
              {paper.has_abstract && (
                <Button onClick={copyAbstract}>
                  <Copy size={14} /> Copy abstract
                </Button>
              )}
              {paper.title && (
                <Button
                  onClick={() => {
                    navigator.clipboard
                      .writeText(paper.title)
                      .then(() => onToast('Title copied'))
                      .catch(() => onToast('Could not access the clipboard', true))
                  }}
                >
                  <Copy size={14} /> Copy title
                </Button>
              )}
              {!doi && !paper.has_abstract && !paper.title && (
                <p className="text-xs italic text-ink-3">
                  Nothing here can be cited or copied — this record is missing a DOI, a title and
                  an abstract.
                </p>
              )}
            </div>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
