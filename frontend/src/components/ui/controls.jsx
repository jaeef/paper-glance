import { cn } from '../../lib/utils'

/**
 * Tabs / segmented control. A pressed state uses a surface step rather than a
 * colour wash, so it stays legible in both themes and does not compete with
 * the accent that means "primary action".
 */
export function Segmented({ className, children, ...props }) {
  return (
    <div
      className={cn(
        'inline-flex gap-0.5 p-0.5 rounded-md',
        'bg-raised border border-rule',
        className,
      )}
      {...props}
    >
      {children}
    </div>
  )
}

export function SegmentedItem({ className, active, children, ...props }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      className={cn(
        'h-6 px-2.5 text-sm font-medium rounded-xs',
        'transition-colors duration-[var(--p-dur-micro)]',
        active ? 'bg-active text-ink' : 'text-ink-3 hover:text-ink',
        className,
      )}
      {...props}
    >
      {children}
    </button>
  )
}

/** Pill-shaped disclosure trigger used for Filters / Charts.
 *
 *  The open state has to be obvious: a chevron that rotates is easy to miss,
 *  and a filter panel that silently fails to open looks like a broken button.
 *  So open state gets a filled background, an accent border, the rotated
 *  chevron, and a count badge when filters are active.
 */
export function Disclosure({ className, open, icon: Icon, count = 0, children, ...props }) {
  return (
    <button
      type="button"
      aria-expanded={open}
      className={cn(
        'inline-flex items-center gap-1.5 h-7 px-2.5 text-sm font-medium',
        'rounded-pill border transition-colors duration-[var(--p-dur-micro)]',
        open
          ? 'border-accent bg-accent-wash text-ink'
          : 'border-rule-strong text-ink-2 hover:text-ink hover:border-rule-hover',
        className,
      )}
      {...props}
    >
      {Icon ? (
        <Icon
          size={13}
          strokeWidth={2.25}
          aria-hidden="true"
          className={cn('shrink-0 transition-transform duration-[var(--p-dur-move)]', open && 'rotate-90')}
        />
      ) : null}
      {children}
      {count > 0 ? (
        <span className="ml-0.5 inline-grid place-items-center min-w-4 h-4 px-1 rounded-pill bg-accent text-[10px] font-bold text-white">
          {count}
        </span>
      ) : null}
    </button>
  )
}

/** Pill-shaped filter toggle. Same surface language as Disclosure, so a
 *  toolbar of filters reads as one control group. */
export function FilterChip({ className, active, icon: Icon, children, ...props }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      className={cn(
        'inline-flex items-center gap-1.5 h-7 px-2.5 text-sm font-medium',
        'rounded-pill border transition-colors duration-[var(--p-dur-micro)]',
        active
          ? 'border-accent bg-accent-wash text-ink'
          : 'border-rule-strong text-ink-2 hover:text-ink hover:border-rule-hover',
        className,
      )}
      {...props}
    >
      {Icon ? <Icon size={13} strokeWidth={2.25} aria-hidden="true" className="shrink-0" /> : null}
      {children}
    </button>
  )
}

/** Icon-only button. Requires an aria-label from the caller. */
export function IconButton({ className, label, children, ...props }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={cn(
        'inline-grid place-items-center size-8 rounded-md',
        'bg-raised border border-rule text-ink-2',
        'transition-colors duration-[var(--p-dur-micro)]',
        'hover:text-ink hover:border-rule-hover',
        className,
      )}
      {...props}
    >
      {children}
    </button>
  )
}
