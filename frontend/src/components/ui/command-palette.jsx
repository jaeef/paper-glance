import * as DialogPrimitive from '@radix-ui/react-dialog'
import { Command } from 'cmdk'
import { Search, FileText, FolderOpen, BookmarkPlus, CircleHelp, SunMoon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { fmtInt } from '../../lib/format'

/**
 * Command palette. cmdk for the list behaviour, shadcn's Dialog for the
 * overlay so focus trap and scroll lock are not re-implemented here.
 *
 * One searchable surface over everything the app can do: run a search, jump
 * to a paper, open a saved set, save results, flip the theme, read help.
 */

const MAX_PAPERS = 50

const itemClass =
  'flex items-center gap-2 px-3 py-1.5 text-sm text-ink-2 cursor-pointer ' +
  'rounded-xs transition-colors duration-[var(--p-dur-micro)] ' +
  'data-[selected=true]:bg-active data-[selected=true]:text-ink'

function Row({ icon: Icon, children, meta, ...props }) {
  return (
    <Command.Item className={itemClass} {...props}>
      <Icon size={14} className="shrink-0 text-ink-3 group-data-[selected=true]:text-accent-ink" />
      <span className="truncate">{children}</span>
      {meta ? <span className="ml-auto pl-3 text-xs text-ink-3 whitespace-nowrap">{meta}</span> : null}
    </Command.Item>
  )
}

export function CommandPalette({
  papers = [],
  sets = [],
  topic = '',
  canSave = false,
  onRunSearch,
  onOpenPaper,
  onOpenSet,
  onSave,
  onOpenHelp,
  onToggleTheme,
}) {
  const [open, setOpen] = useState(false)

  // This component owns its own hotkey. App-level listeners deliberately skip
  // modifier combos so the two never both fire on Ctrl+K.
  useEffect(() => {
    function onKey(e) {
      if (e.key === 'k' && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        setOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const topPapers = [...papers]
    .filter((p) => p.title)
    .sort((a, b) => (b.cited_by_count || 0) - (a.cited_by_count || 0))
    .slice(0, MAX_PAPERS)

  const paperValue = (paper) =>
    [
      paper.title || 'Untitled',
      (paper.authors || []).slice(0, 3).map((a) => a.name).join(' '),
      paper.venue?.name || '',
      paper.subfield || '',
    ]
      .join(' ')
      .toLowerCase()

  const closeThen = (fn) => () => {
    setOpen(false)
    fn()
  }

  const trimmed = topic.trim()

  return (
    <DialogPrimitive.Root open={open} onOpenChange={setOpen}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-[var(--p-z-palette)] bg-[var(--scrim)]" />
        <DialogPrimitive.Content
          aria-describedby={undefined}
          className={cnPalette}
        >
          <DialogPrimitive.Title className="sr-only">Command palette</DialogPrimitive.Title>

          <Command className="flex flex-col">
            <div className="flex items-center gap-2 px-3 rule-b">
              <Search size={15} className="shrink-0 text-ink-3" aria-hidden="true" />
              <Command.Input
                placeholder="Search papers, sets and actions…"
                className="flex-1 h-11 bg-transparent border-0 outline-none text-md text-ink placeholder:text-ink-3"
              />
            </div>

            <Command.List className="max-h-[52vh] overflow-y-auto py-1.5">
            <Command.Empty className="py-4 text-center text-sm text-ink-3">
              Nothing matches.
            </Command.Empty>

            <Command.Group
              heading="Actions"
              className="[&_[cmdk-group-heading]]:micro [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:pb-1"
            >
              {trimmed.length >= 2 && (
                <Row icon={Search} meta="Enter" onSelect={closeThen(() => onRunSearch(trimmed))}>
                  Search “{trimmed.length > 40 ? `${trimmed.slice(0, 39)}…` : trimmed}”
                </Row>
              )}
              <Row
                icon={BookmarkPlus}
                onSelect={closeThen(() => onSave())}
                disabled={!canSave}
                meta={canSave ? undefined : 'nothing to save'}
              >
                Save current results as a set
              </Row>
              <Row icon={CircleHelp} onSelect={closeThen(onOpenHelp)}>
                Open help
              </Row>
              <Row icon={SunMoon} onSelect={closeThen(onToggleTheme)}>
                Toggle light / dark theme
              </Row>
            </Command.Group>

            {topPapers.length > 0 && (
              <Command.Group
                heading={`Papers — top ${topPapers.length} by citations`}
                className="[&_[cmdk-group-heading]]:micro [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:pb-1"
              >
                {topPapers.map((paper) => (
                  <Row
                    key={paper.id}
                    icon={FileText}
                    value={paperValue(paper)}
                    meta={`${paper.year || ''} · ${fmtInt(paper.cited_by_count)} cites`}
                    onSelect={closeThen(() => onOpenPaper(paper))}
                  >
                    {paper.title}
                  </Row>
                ))}
              </Command.Group>
            )}

            {sets.length > 0 && (
              <Command.Group
                heading="Saved sets"
                className="[&_[cmdk-group-heading]]:micro [&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:pt-2 [&_[cmdk-group-heading]]:pb-1"
              >
                {sets.map((set) => (
                  <Row
                    key={set.id}
                    icon={FolderOpen}
                    value={`set ${set.name}`}
                    meta={`${set.paper_count} papers`}
                    onSelect={closeThen(() => onOpenSet(set.id))}
                  >
                    {set.name}
                  </Row>
                ))}
              </Command.Group>
            )}
          </Command.List>
          </Command>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  )
}

const cnPalette = [
  'fixed left-1/2 top-[16vh] -translate-x-1/2 z-[calc(var(--p-z-palette)+1)]',
  'w-[min(600px,94vw)] max-h-[64vh] flex flex-col overflow-hidden',
  'bg-raised border border-rule-strong rounded-lg shadow-pop text-ink',
].join(' ')
