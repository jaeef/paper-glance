import { useMemo } from 'react'
import { ChevronLeft, ChevronRight, MoreHorizontal, LoaderCircle } from 'lucide-react'

/**
 * Clean window of page numbers with ellipsis (shadcn style).
 */
function getPageItems(current, total) {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1)
  }
  if (current <= 3) {
    return [1, 2, 3, 4, 'ellipsis', total]
  }
  if (current >= total - 2) {
    return [1, 'ellipsis', total - 3, total - 2, total - 1, total]
  }
  return [1, 'ellipsis', current - 1, current, current + 1, 'ellipsis', total]
}

export default function Pagination({
  page,
  totalPages,
  paperCount = 0,
  loading = false,
  loadingTarget = null,
  onPageChange,
}) {
  const pageItems = useMemo(() => getPageItems(page, totalPages), [page, totalPages])

  const isNextLoading = loading && (loadingTarget?.action === 'next' || loadingTarget?.page === page + 1)
  const isPrevLoading = loading && (loadingTarget?.action === 'prev' || loadingTarget?.page === page - 1)

  return (
    <div className="flex flex-col sm:flex-row items-center justify-between gap-3 py-4 mt-4 border-t border-rule" aria-label="Pagination">
      {/* Soothing, accurate count */}
      <div className="text-xs text-ink-3 tnum font-normal select-none order-2 sm:order-1">
        Page <span className="font-medium text-ink">{page}</span> of{' '}
        <span className="font-medium text-ink">{totalPages}</span>
        {paperCount > 0 && (
          <>
            <span className="mx-1.5 opacity-40">·</span>
            Showing <span className="font-medium text-ink">{paperCount}</span> papers
          </>
        )}
      </div>

      {/* shadcn-style pagination controls */}
      <nav className="flex items-center gap-1 select-none order-1 sm:order-2" aria-label="Page navigation">
        {/* Previous */}
        <button
          type="button"
          disabled={page <= 1 || loading}
          onClick={() => onPageChange(page - 1, 'prev')}
          className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-md text-xs font-medium text-ink-2 hover:bg-hover hover:text-ink border border-rule bg-surface disabled:opacity-35 disabled:pointer-events-none transition-colors duration-150 cursor-pointer"
          aria-label="Go to previous page"
        >
          {isPrevLoading ? (
            <LoaderCircle className="h-3.5 w-3.5 animate-spin text-ink-2" />
          ) : (
            <ChevronLeft className="h-3.5 w-3.5" />
          )}
          <span>Previous</span>
        </button>

        {/* Page numbers */}
        <div className="flex items-center gap-1 mx-0.5" role="group" aria-label="Page list">
          {pageItems.map((item, idx) => {
            if (item === 'ellipsis') {
              return (
                <div key={`ellipsis-${idx}`} className="flex h-8 w-8 items-center justify-center text-ink-3">
                  <MoreHorizontal className="h-3.5 w-3.5 opacity-60" />
                  <span className="sr-only">More pages</span>
                </div>
              )
            }

            const isCurrent = item === page
            const isButtonLoading = loading && loadingTarget?.page === item

            return (
              <button
                key={item}
                type="button"
                disabled={loading}
                onClick={() => onPageChange(item, 'page')}
                aria-current={isCurrent ? 'page' : undefined}
                aria-label={`Page ${item}`}
                className={`h-8 w-8 min-w-[32px] rounded-md text-xs tnum transition-colors duration-150 flex items-center justify-center cursor-pointer disabled:cursor-not-allowed ${
                  isCurrent
                    ? 'border border-indigo-500/30 bg-indigo-500/10 text-indigo-700 dark:text-indigo-400 font-semibold shadow-xs'
                    : 'text-ink-2 hover:bg-hover hover:text-ink border border-transparent disabled:opacity-40'
                }`}
              >
                {isButtonLoading ? (
                  <LoaderCircle className="h-3.5 w-3.5 animate-spin text-ink-2" />
                ) : (
                  item
                )}
              </button>
            )
          })}
        </div>

        {/* Next */}
        <button
          type="button"
          disabled={page >= totalPages || loading}
          onClick={() => onPageChange(page + 1, 'next')}
          className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-md text-xs font-medium text-ink-2 hover:bg-hover hover:text-ink border border-rule bg-surface disabled:opacity-35 disabled:pointer-events-none transition-colors duration-150 cursor-pointer"
          aria-label="Go to next page"
        >
          <span>Next</span>
          {isNextLoading ? (
            <LoaderCircle className="h-3.5 w-3.5 animate-spin text-ink-2" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5" />
          )}
        </button>
      </nav>
    </div>
  )
}
