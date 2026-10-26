import { cn } from '../../lib/utils'

/**
 * Skeleton block. Shimmer is a CSS animation on a gradient, not a JS loop,
 * so it costs nothing per row. Under prefers-reduced-motion the global block
 * in app.css sets animation-duration to 0.01ms, which leaves a flat block --
 * still clearly a placeholder, just not a moving one.
 */
export function Skeleton({ className, ...props }) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        'rounded-xs',
        'bg-gradient-to-r from-surface via-raised to-surface',
        'bg-[length:200%_100%] animate-[shimmer_1.4s_infinite]',
        className,
      )}
      {...props}
    />
  )
}

/** Full-width empty / error / no-results block. */
export function EmptyState({ className, icon: Icon, title, children, action, examples, onPick }) {
  return (
    <div className={cn('py-6 px-4 text-center stack-fade', className)}>
      {Icon ? (
        <div
          className="mx-auto mb-2.5 grid place-items-center size-9 rounded-full border border-rule bg-raised text-ink-3"
          aria-hidden="true"
        >
          <Icon size={18} strokeWidth={1.5} />
        </div>
      ) : null}
      <h3 className="text-sm font-semibold text-ink">{title}</h3>
      {children ? <p className="text-xs text-ink-3 max-w-[46ch] mx-auto mt-1 mb-2.5">{children}</p> : null}
      {examples?.length ? (
        <div className="flex flex-wrap items-center justify-center gap-1.5">
          {examples.map((example) => (
            <button
              key={example.topic}
              type="button"
              onClick={() => onPick?.(example.topic)}
              className="px-2.5 py-1 rounded-pill border border-rule bg-raised text-xs text-ink-3 hover:text-ink hover:border-rule-hover transition-colors duration-[var(--p-dur-micro)]"
            >
              {example.label}
            </button>
          ))}
        </div>
      ) : null}
      {action ? <div className="mt-2.5">{action}</div> : null}
    </div>
  )
}

/** Inline banner. `tone` maps to the signal tokens. */
export function Banner({ className, tone = 'info', icon: Icon, children, ...props }) {
  const tones = {
    info: 'text-accent-ink border-rule-strong bg-raised',
    warn: 'text-warn border-warn-border bg-warn-bg',
    danger: 'text-danger border-danger-border bg-danger-bg',
    ok: 'text-ok border-ok-border bg-ok-bg',
  }
  return (
    <div
      className={cn(
        'flex items-start gap-2 px-3 py-2 text-sm rounded-md border',
        tones[tone],
        className,
      )}
      {...props}
    >
      {Icon ? <Icon size={14} className="mt-0.5 shrink-0" aria-hidden="true" /> : null}
      <div className="flex-1 min-w-0">{children}</div>
    </div>
  )
}
