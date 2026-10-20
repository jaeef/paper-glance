import { cva } from 'class-variance-authority'
import { cn } from '../../lib/utils'

/**
 * Signal badge.
 *
 * Shape carries the meaning, colour reinforces it. This is Okabe-Ito's
 * redundant-coding rule and it is not optional: a user with deuteranopia must
 * still be able to tell "free PDF" from "preprint" from "retracted".
 *
 *   free to read  -> file-down glyph, solid ok border
 *   preprint      -> flask glyph, DASHED warn border
 *   retracted     -> octagon-x glyph, danger border, strikethrough applied
 *                    by the row itself
 *   restricted    -> lock glyph, ACHROMATIC. Absence of green is the signal.
 */
const badgeVariants = cva(
  [
    'inline-flex items-center gap-1.5 whitespace-nowrap',
    'font-medium leading-none rounded-md border',
    'px-2 py-0.5 text-xs transition-colors duration-150',
    '[&_svg]:shrink-0',
  ].join(' '),
  {
    variants: {
      tone: {
        ok: 'text-emerald-700 dark:text-emerald-400 border-emerald-500/25 bg-emerald-500/10',
        warn: 'text-amber-700 dark:text-amber-400 border-amber-500/25 bg-amber-500/10',
        danger: 'text-rose-700 dark:text-rose-400 border-rose-500/25 bg-rose-500/10',
        info: 'text-indigo-700 dark:text-indigo-400 border-indigo-500/25 bg-indigo-500/10',
        cyan: 'text-sky-700 dark:text-sky-400 border-sky-500/25 bg-sky-500/10',
        violet: 'text-violet-700 dark:text-violet-400 border-violet-500/25 bg-violet-500/10',
        restricted: 'text-ink-2 border-rule-strong bg-raised/70',
        muted: 'text-ink-3 border-rule bg-surface/60',
      },
    },
    defaultVariants: { tone: 'muted' },
  },
)

export function Badge({ className, tone, icon: Icon, children, ...props }) {
  return (
    <span className={cn(badgeVariants({ tone }), className)} {...props}>
      {Icon ? <Icon size={11} strokeWidth={2.25} aria-hidden="true" /> : null}
      {children}
    </span>
  )
}

export { badgeVariants }
