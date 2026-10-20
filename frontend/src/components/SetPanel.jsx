import { useState } from 'react'
import {
  FolderOpen, Trash2, Download, BookMarked, BookmarkPlus, X, Pencil,
} from 'lucide-react'

import { Button } from './ui/button'
import { Badge } from './ui/badge'
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription,
} from './ui/dialog'

const FORMATS = ['bibtex', 'ris', 'csv', 'md']

/**
 * Saved sets live in a docked drawer instead of a permanent section under the
 * results. Saving is a deliberate action, not page furniture: keeping the
 * form and every export button in the main column pushed the empty state up
 * and made the first screen look like an admin panel.
 */
export default function SetPanel({
  open, onOpenChange, sets, currentSetId, canSave, onSave, onLoad, onDelete,
  onExport, onRename, onToast,
}) {
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)

  async function handleSave(event) {
    event.preventDefault()
    if (!name.trim()) return
    if (!canSave) {
      onToast('Perform a search first to save papers into a set', true)
      return
    }
    setBusy(true)
    try {
      const saved = await onSave(name.trim())
      setName('')
      onToast(`Saved "${saved.name}"`)
    } catch (error) {
      onToast(error.message, true)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        side="right"
        className="w-[min(620px,96vw)] p-0 flex flex-col overflow-hidden"
      >
        <div className="px-5 pt-5 pb-4 border-b border-rule pr-14 shrink-0">
          <DialogHeader className="mb-0">
            <DialogTitle className="flex items-center gap-2 text-lg">
              <BookMarked size={17} className="text-indigo-600 dark:text-indigo-400" />
              Saved literature sets
              {sets.length > 0 && (
                <Badge tone="info" className="text-[11px] py-0 px-1.5 font-medium">
                  {sets.length}
                </Badge>
              )}
            </DialogTitle>
            <DialogDescription>
              Save the current results, or reopen and export a set you kept earlier.
            </DialogDescription>
          </DialogHeader>
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          <form onSubmit={handleSave} className="space-y-2">
            <label htmlFor="set-name" className="micro block">
              Save current results
            </label>
            <div className="flex gap-2 flex-col sm:flex-row">
              <div className="relative flex-1 flex items-center min-w-0 h-9 bg-surface rounded-md border border-rule-strong hover:border-rule-hover focus-within:border-indigo-500/70 focus-within:ring-2 focus-within:ring-indigo-500/20 shadow-xs transition-all duration-150">
                <BookmarkPlus className="h-[15px] w-[15px] text-ink-3 ml-3 shrink-0" aria-hidden="true" />
                <input
                  id="set-name"
                  type="text"
                  className="flex-1 min-w-0 h-full px-2.5 text-sm text-ink bg-transparent placeholder:text-ink-3/80 focus:outline-none"
                  placeholder="Name this set, e.g. Diffusion NLP 2024"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  maxLength={200}
                />
                {name && (
                  <button
                    type="button"
                    onClick={() => setName('')}
                    className="mr-2 h-6 w-6 flex items-center justify-center text-ink-3 hover:text-ink hover:bg-surface-raised/70 rounded-[5px] transition-colors"
                    aria-label="Clear name input"
                  >
                    <X size={14} />
                  </button>
                )}
              </div>

              <Button
                type="submit"
                variant={canSave ? 'primary' : 'default'}
                disabled={busy || !name.trim()}
                className="h-9 px-4 text-sm font-medium rounded-md whitespace-nowrap shrink-0"
              >
                <BookmarkPlus size={14} className="mr-1.5" />
                {busy ? 'Saving…' : canSave ? 'Save set' : 'Search first'}
              </Button>
            </div>
            <p className="text-xs text-ink-3">
              Saving freezes each paper's citation count and source. Later searches
              cannot overwrite the set.
            </p>
            {!canSave && (
              <p className="text-xs text-ink-3">
                Run a search first, then the results can be saved here.
              </p>
            )}
          </form>

          <div className="mt-5 flex items-center justify-between gap-3">
            <h3 className="micro">Your sets</h3>
            <span className="text-[11px] text-ink-3">
              {sets.length === 0 ? 'Nothing saved yet' : `${sets.length} saved`}
            </span>
          </div>

          {sets.length === 0 ? (
            <div className="mt-2 rounded-lg border border-dashed border-rule py-9 px-5 text-center bg-surface/40">
              <BookMarked size={20} className="mx-auto mb-2 text-ink-3" aria-hidden="true" />
              <p className="text-sm font-medium text-ink">No saved sets yet</p>
              <p className="text-xs text-ink-3 mt-1">
                Search for a topic, name the result set above, and it will stay here.
              </p>
            </div>
          ) : (
            <div className="mt-2 flex flex-col gap-2">
              {sets.map((set) => (
                <div
                  key={set.id}
                  className={`rounded-lg border px-3 py-2.5 transition-all duration-150 ${
                    currentSetId === set.id
                      ? 'border-indigo-500/40 bg-indigo-500/5 dark:bg-indigo-500/10 shadow-xs'
                      : 'border-rule bg-surface/70 hover:bg-surface hover:border-rule-strong'
                  }`}
                >
                  <div className="flex items-start gap-2">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-ink truncate">{set.name}</span>
                        {currentSetId === set.id && (
                          <Badge tone="info" className="text-[10px] py-0 shrink-0">
                            Active
                          </Badge>
                        )}
                      </div>
                      <div className="flex items-center gap-2 mt-1 text-[11px] text-ink-3 flex-wrap">
                        <Badge tone="cyan" className="text-[10px] py-0">
                          {set.paper_count} papers
                        </Badge>
                        {set.year_min && (
                          <span>
                            {set.year_min === set.year_max
                              ? set.year_min
                              : `${set.year_min}–${set.year_max}`}
                          </span>
                        )}
                        {set.clusters > 0 && <span>· {set.clusters} fields</span>}
                        <span>· {set.created_at.slice(0, 10)}</span>
                      </div>
                      {set.query && (
                        <div className="text-[11px] text-ink-3 truncate mt-1">
                          “{set.query}”
                        </div>
                      )}
                    </div>

                    <Button
                      size="sm"
                      onClick={() => onLoad(set.id)}
                      disabled={currentSetId === set.id}
                      className={`shrink-0 ${currentSetId === set.id ? 'opacity-70' : ''}`}
                    >
                      <FolderOpen size={12} className="mr-1" />
                      {currentSetId === set.id ? 'Viewing' : 'Open'}
                    </Button>
                  </div>

                  <div className="flex items-center gap-1 flex-wrap mt-2 pt-2 border-t border-rule">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => onRename?.(set.id, set.name)}
                      title="Rename set"
                      aria-label={`Rename ${set.name}`}
                      className="h-6 px-1.5 text-[11px] text-ink-3 hover:text-ink"
                    >
                      <Pencil size={11} className="mr-1" />
                      Rename
                    </Button>

                    <div className="flex-1" />

                    <span className="text-[9px] uppercase tracking-[0.08em] text-ink-3 mr-0.5 select-none">
                      Export
                    </span>
                    {FORMATS.map((format) => (
                      <Button
                        key={format}
                        size="sm"
                        variant="ghost"
                        onClick={() => onExport(set.id, format)}
                        title={`Export ${format.toUpperCase()}`}
                        aria-label={`Export ${set.name} as ${format.toUpperCase()}`}
                        className="h-6 px-1.5 text-[10px] uppercase text-ink-3 hover:text-ink"
                      >
                        <Download size={10} className="mr-0.5" />
                        {format}
                      </Button>
                    ))}
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => onDelete(set.id, set.name)}
                      className="h-6 w-6 p-0 text-rose-500 hover:bg-rose-500/10 hover:text-rose-600"
                      aria-label={`Delete ${set.name}`}
                      title={`Delete ${set.name}`}
                    >
                      <Trash2 size={12} />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
