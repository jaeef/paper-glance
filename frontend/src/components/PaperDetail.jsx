import { useEffect, useState } from 'react'
import {
  FileDown, BookOpen, Link2, Copy, Globe, OctagonX, FlaskConical,
  Lock, Building2, LockKeyhole, Database, X, Eye,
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
  accent: 'border-primary/40 bg-surface text-primary',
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

const READ_STATUSES = [
  { value: 'to_read', label: 'To read' },
  { value: 'reading', label: 'Reading' },
  { value: 'done', label: 'Done' },
  { value: 'skipped', label: 'Skipped' },
]

const STATUS_LABELS = Object.fromEntries(
  READ_STATUSES.map((entry) => [entry.value, entry.label]),
)

function annotationKey(paper) {
  const doi = String(paper?.doi || '')
    .trim()
    .toLowerCase()
    .replace(/^https?:\/\/doi\.org\//, '')
    .replace(/^doi:/, '')
  if (doi.startsWith('10.')) return `doi:${doi}`
  const arxivId = String(paper?.arxiv_id || '')
    .trim()
    .toLowerCase()
    .replace(/v\d+$/, '')
  if (arxivId) return `arxiv:${arxivId}`
  return `id:${paper?.id || ''}`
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
  const [annotation, setAnnotation] = useState({ status: null, tags: [], note: null })
  const [noteDraft, setNoteDraft] = useState('')
  const [tagDraft, setTagDraft] = useState('')
  const [annotationsReady, setAnnotationsReady] = useState(false)
  const [annotationSaving, setAnnotationSaving] = useState(false)
  const [annotationMessage, setAnnotationMessage] = useState(null)
  const [libraryItems, setLibraryItems] = useState([])
  const [libraryOpen, setLibraryOpen] = useState(false)
  const [pdfPreview, setPdfPreview] = useState(false)

  useEffect(() => {
    let active = true
    setAnnotationsReady(false)
    setAnnotationSaving(false)
    setAnnotationMessage(null)
    setTagDraft('')
    setLibraryOpen(false)
    setPdfPreview(false)
    if (!paper) {
      setAnnotationsReady(true)
      return undefined
    }
    fetch('/api/library')
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error('library'))))
      .then((data) => {
        if (!active) return
        const items = Array.isArray(data.items) ? data.items : []
        setLibraryItems(items)
        const found = items.find((item) => item.key === annotationKey(paper))
        const next = {
          status: found?.status || null,
          tags: Array.isArray(found?.tags) ? found.tags : [],
          note: found?.note || null,
        }
        setAnnotation(next)
        setNoteDraft(next.note || '')
      })
      .catch(() => {
        if (!active) return
        setLibraryItems([])
        setAnnotation({ status: null, tags: [], note: null })
        setNoteDraft('')
        setAnnotationMessage('Notes unavailable. Backend not reachable.')
      })
      .finally(() => {
        if (active) setAnnotationsReady(true)
      })
    return () => {
      active = false
    }
  }, [paper?.id, paper?.doi, paper?.arxiv_id])

  if (!paper) return null

  const venue = paper.venue
  const doi = doiOf(paper)
  const cpy = citesPerYear(paper)
  const noteChanged = (annotation.note || '') !== noteDraft
  const hasAnnotation = Boolean(annotation.status || annotation.tags.length || annotation.note)

  async function saveAnnotation(patch = {}) {
    const key = annotationKey(paper)
    const nextStatus = patch.status !== undefined ? patch.status : annotation.status
    const nextTags = patch.tags !== undefined ? patch.tags : annotation.tags
    const nextNote = patch.note !== undefined ? patch.note : noteDraft
    setAnnotation({ status: nextStatus, tags: nextTags, note: nextNote })
    setAnnotationSaving(true)
    setAnnotationMessage(null)
    try {
      const response = await fetch('/api/library', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ paper, status: nextStatus, tags: nextTags, note: nextNote }),
      })
      if (!response.ok) throw new Error('save')
      const saved = await response.json()
      if (saved.deleted) {
        setAnnotation({ status: null, tags: [], note: null })
        setNoteDraft('')
        setLibraryItems((items) => items.filter((item) => item.key !== key))
        setAnnotationMessage('Cleared')
        return
      }
      setAnnotation({
        status: saved.status || null,
        tags: Array.isArray(saved.tags) ? saved.tags : [],
        note: saved.note || null,
      })
      setNoteDraft(saved.note || '')
      setLibraryItems((items) => [saved, ...items.filter((item) => item.key !== key)])
      setAnnotationMessage('Saved')
    } catch {
      setAnnotationMessage('Could not save notes.')
    } finally {
      setAnnotationSaving(false)
    }
  }

  async function clearAnnotation() {
    const key = annotationKey(paper)
    setAnnotationSaving(true)
    setAnnotationMessage(null)
    try {
      const response = await fetch(`/api/library?key=${encodeURIComponent(key)}`, {
        method: 'DELETE',
      })
      if (!response.ok && response.status !== 404) throw new Error('clear')
      setAnnotation({ status: null, tags: [], note: null })
      setNoteDraft('')
      setLibraryItems((items) => items.filter((item) => item.key !== key))
      setAnnotationMessage('Cleared')
    } catch {
      setAnnotationMessage('Could not clear notes.')
    } finally {
      setAnnotationSaving(false)
    }
  }

  function addTag() {
    const value = tagDraft.trim()
    if (!value) return
    setTagDraft('')
    if (annotation.tags.some((tag) => tag.toLowerCase() === value.toLowerCase())) return
    saveAnnotation({ tags: [...annotation.tags, value.slice(0, 40)] })
  }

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
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) {
          if (noteChanged && annotationsReady) saveAnnotation({ note: noteDraft })
          onClose()
        }
      }}
    >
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
              No abstract available for this record.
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

          <section className="pt-3 rule-t">
            <div className="flex items-center justify-between gap-2 mb-2">
              <h3 className="micro">My notes</h3>
              <div className="flex items-center gap-2 min-w-0">
                {annotationMessage ? (
                  <span
                    className={`text-xs truncate ${
                      annotationMessage === 'Saved' || annotationMessage === 'Cleared'
                        ? 'text-ok'
                        : 'text-danger'
                    }`}
                  >
                    {annotationMessage}
                  </span>
                ) : null}
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => setLibraryOpen((open) => !open)}
                  disabled={!annotationsReady}
                  aria-expanded={libraryOpen}
                >
                  Library{libraryItems.length ? ` (${libraryItems.length})` : ''}
                </Button>
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5 mb-2">
              {READ_STATUSES.map((entry) => (
                <Button
                  key={entry.value}
                  size="sm"
                  variant={annotation.status === entry.value ? 'default' : 'ghost'}
                  disabled={!annotationsReady || annotationSaving}
                  aria-pressed={annotation.status === entry.value}
                  onClick={() =>
                    saveAnnotation({
                      status: annotation.status === entry.value ? null : entry.value,
                    })
                  }
                >
                  {entry.label}
                </Button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-1.5 mb-2">
              {annotation.tags.map((tag) => (
                <span
                  key={tag}
                  className="inline-flex items-center gap-1 text-xs px-1.5 py-1 rounded-xs border border-rule bg-raised"
                >
                  {tag}
                  <button
                    type="button"
                    onClick={() =>
                      saveAnnotation({
                        tags: annotation.tags.filter((value) => value !== tag),
                      })
                    }
                    className="text-ink-3 hover:text-ink"
                    aria-label={`Remove tag ${tag}`}
                    disabled={annotationSaving}
                  >
                    <X size={11} />
                  </button>
                </span>
              ))}
              <input
                value={tagDraft}
                onChange={(event) => setTagDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') {
                    event.preventDefault()
                    addTag()
                  }
                  if (event.key === 'Escape') setTagDraft('')
                }}
                onBlur={addTag}
                placeholder="Add tag"
                maxLength={40}
                disabled={!annotationsReady || annotationSaving}
                aria-label="Add tag"
                className="h-[26px] w-[110px] rounded-xs border border-rule bg-surface px-2 text-xs outline-none focus:border-accent"
              />
            </div>

            <textarea
              value={noteDraft}
              onChange={(event) => {
                setNoteDraft(event.target.value)
                setAnnotationMessage(null)
              }}
              onBlur={() => {
                if (noteChanged) saveAnnotation({ note: noteDraft })
              }}
              placeholder="Why did you save this? What should future-you remember?"
              rows={3}
              maxLength={10000}
              disabled={!annotationsReady || annotationSaving}
              aria-label="Note"
              className="w-full resize-y rounded-md border border-rule bg-surface px-2.5 py-2 text-sm leading-relaxed outline-none focus:border-accent"
            />

            <div className="flex items-center justify-between gap-2 mt-1.5">
              <span className="text-xs text-ink-3">
                {annotationSaving
                  ? 'Saving…'
                  : annotationsReady
                    ? 'Notes stay on this machine'
                    : 'Loading notes…'}
              </span>
              <div className="flex gap-1.5">
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => saveAnnotation({ note: noteDraft })}
                  disabled={!annotationsReady || annotationSaving || !noteChanged}
                >
                  Save note
                </Button>
                <Button
                  size="sm"
                  variant="destructive"
                  onClick={clearAnnotation}
                  disabled={!annotationsReady || annotationSaving || !hasAnnotation}
                >
                  Clear
                </Button>
              </div>
            </div>

            {libraryOpen ? (
              <div className="mt-2 rounded-md border border-rule bg-raised/50 p-2">
                <div className="flex items-center justify-between mb-1.5">
                  <h4 className="micro">Saved notes</h4>
                  <button
                    type="button"
                    onClick={() => setLibraryOpen(false)}
                    className="text-ink-3 hover:text-ink"
                    aria-label="Close saved notes"
                  >
                    <X size={13} />
                  </button>
                </div>
                {libraryItems.length === 0 ? (
                  <p className="text-xs text-ink-3">No annotated papers yet.</p>
                ) : (
                  <ul className="flex flex-col gap-1.5 max-h-52 overflow-y-auto pr-1">
                    {libraryItems.slice(0, 50).map((item) => {
                      const itemDoi = doiOf(item)
                      return (
                        <li
                          key={item.key}
                          className="rounded-sm border border-rule bg-surface px-2 py-1.5"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="text-xs font-medium leading-snug">
                              {item.title || item.key}
                            </span>
                            {item.status ? (
                              <span className="text-[10px] text-ink-3 whitespace-nowrap">
                                {STATUS_LABELS[item.status] || item.status}
                              </span>
                            ) : null}
                          </div>
                          {item.tags?.length ? (
                            <div className="mt-1 flex flex-wrap gap-1">
                              {item.tags.map((tag) => (
                                <span key={tag} className="text-[10px] text-ink-3">
                                  #{tag}
                                </span>
                              ))}
                            </div>
                          ) : null}
                          {item.note ? (
                            <p className="mt-1 max-h-24 overflow-hidden text-xs text-ink-2 whitespace-pre-wrap">
                              {item.note}
                            </p>
                          ) : null}
                          {itemDoi || item.arxiv_id ? (
                            <a
                              className="mt-1 inline-block text-[11px] text-accent hover:underline"
                              href={
                                itemDoi
                                  ? `https://doi.org/${itemDoi}`
                                  : `https://arxiv.org/abs/${item.arxiv_id}`
                              }
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              Open paper
                            </a>
                          ) : null}
                        </li>
                      )
                    })}
                  </ul>
                )}
              </div>
            ) : null}
          </section>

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
                <>
                  <Button as="a" variant="primary" href={paper.pdf_url}
                    target="_blank" rel="noopener noreferrer">
                    <FileDown size={14} /> Open PDF
                  </Button>
                  <Button variant="ghost" onClick={() => setPdfPreview((value) => !value)}>
                    <Eye size={14} /> {pdfPreview ? 'Hide preview' : 'Preview PDF'}
                  </Button>
                </>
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
                  No free full text found.
                </p>
              )}
            </div>
            {paper.pdf_url && pdfPreview && (
              <div className="mt-2 rounded-md border border-rule overflow-hidden bg-raised">
                <iframe
                  src={paper.pdf_url}
                  title={`PDF preview — ${paper.title || 'paper'}`}
                  className="w-full h-[60vh] bg-canvas"
                  loading="lazy"
                />
              </div>
            )}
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
