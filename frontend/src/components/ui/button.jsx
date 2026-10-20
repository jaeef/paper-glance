import { cva } from 'class-variance-authority'
import { cn } from '../../lib/utils'

/**
 * Button. shadcn-style: variants declared once as data, composed with cn().
 *
 * Four variants and three sizes is the whole budget. A design system that
 * grows a variant per screen stops being a system.
 */
const buttonVariants = cva(
  [
    'inline-flex items-center justify-center gap-1.5 whitespace-nowrap',
    'font-medium select-none',
    'transition-colors duration-[var(--p-dur-micro)] ease-[var(--p-ease-fade)]',
    'disabled:pointer-events-none disabled:opacity-45',
    '[&_svg]:pointer-events-none [&_svg]:shrink-0',
  ].join(' '),
  {
    variants: {
      variant: {
        primary:
          'bg-gradient-to-r from-indigo-600 to-violet-600 hover:from-indigo-500 hover:to-violet-500 text-white shadow-xs border border-indigo-500/30 active:scale-[0.98]',
        default:
          'bg-surface-raised/80 text-ink border border-rule-strong hover:bg-surface-hover hover:border-rule-hover active:scale-[0.98]',
        ghost:
          'text-ink-2 hover:bg-surface-raised/60 hover:text-ink border border-transparent active:scale-[0.98]',
        destructive:
          'text-rose-600 dark:text-rose-400 border border-rose-500/30 hover:bg-rose-500/10 active:scale-[0.98]',
      },
      size: {
        sm: 'h-[30px] px-2.5 text-[12px] rounded-[6px]',
        default: 'h-[36px] px-3.5 text-[13px] rounded-[8px]',
        lg: 'h-[42px] px-5 text-[14px] rounded-[8px]',
        icon: 'h-[32px] w-[32px] rounded-[7px]',
      },
    },
    defaultVariants: {
      variant: 'default',
      size: 'default',
    },
  },
)

export function Button({ className, variant, size, as: Tag = 'button', ...props }) {
  return <Tag className={cn(buttonVariants({ variant, size }), className)} {...props} />
}

export { buttonVariants }
