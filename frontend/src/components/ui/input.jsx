import { cn } from '../../lib/utils'

/**
 * Field input. One control for text, number and search. The label is always
 * rendered, never replaced by a placeholder, because a placeholder disappears
 * the moment you type and is therefore not a label.
 */
export function Input({ className, label, hint, id, ...props }) {
  return (
    <div className="flex flex-col gap-1 min-w-0">
      {label ? (
        <label htmlFor={id} className="micro">
          {label}
        </label>
      ) : null}
      <input
        id={id}
        className={cn(
          'w-full h-9 px-2.5 text-sm text-ink',
          'bg-surface border border-rule-strong rounded-md',
          'placeholder:text-ink-3',
          'transition-colors duration-[var(--p-dur-micro)]',
          'hover:border-rule-hover',
          'focus:border-indigo-500/70 focus:ring-2 focus:ring-indigo-500/20 focus-visible:outline-none',
          'aria-invalid:border-danger',
          className,
        )}
        {...props}
      />
      {hint ? <p className="text-xs text-ink-3">{hint}</p> : null}
    </div>
  )
}

/** Native select, same surface language as Input. */
export function Select({ className, label, id, children, ...props }) {
  return (
    <div className="flex flex-col gap-1 min-w-0">
      {label ? (
        <label htmlFor={id} className="micro">
          {label}
        </label>
      ) : null}
      <select
        id={id}
        className={cn(
          'w-full h-9 px-2.5 text-sm text-ink cursor-pointer',
          'bg-surface border border-rule-strong rounded-md',
          'transition-colors duration-[var(--p-dur-micro)]',
          'hover:border-rule-hover',
          'focus:border-indigo-500/70 focus:ring-2 focus:ring-indigo-500/20 focus-visible:outline-none',
          className,
        )}
        {...props}
      >
        {children}
      </select>
    </div>
  )
}

/** Checkbox + text, sized to clear the 24px target minimum. */
export function Checkbox({ className, label, id, ...props }) {
  return (
    <label
      htmlFor={id}
      className="inline-flex items-center gap-2 text-sm text-ink-2 cursor-pointer select-none hover:text-ink min-h-6"
    >
      <input
        id={id}
        type="checkbox"
        className={cn('size-3.5 accent-[var(--accent)] cursor-pointer', className)}
        {...props}
      />
      {label}
    </label>
  )
}
