import * as DialogPrimitive from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import { cn } from '../../lib/utils'

/**
 * Dialog built on Radix. Radix supplies the behaviour that is genuinely hard
 * to get right by hand -- focus trap, scroll lock, Escape, outside-click,
 * focus restoration -- and we supply only the surface.
 *
 * Two presentations:
 *   `side`  a docked inspector bay. Never covers the list, because reading a
 *           set means holding one paper in view while scanning the others.
 *   `center` a true overlay, reserved for the command palette.
 */
export const Dialog = DialogPrimitive.Root
export const DialogTrigger = DialogPrimitive.Trigger
export const DialogClose = DialogPrimitive.Close

export function DialogContent({ className, side = 'center', children, ...props }) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay
        className={cn(
          'fixed inset-0 z-[var(--p-z-modal)]',
          'bg-[var(--scrim)]',
          'data-[state=open]:animate-[stack-fade_var(--p-dur-overlay)_var(--p-ease-fade)]',
        )}
      />
      <DialogPrimitive.Content
        className={cn(
          'bg-surface border border-rule-strong shadow-overlay text-ink',
          'data-[state=open]:animate-[stack-fade_var(--p-dur-overlay)_var(--p-ease-fade)]',
          side === 'center' && 'fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2',
          side === 'center' && 'w-[min(560px,92vw)] max-h-[70vh] rounded-lg p-4 z-[calc(var(--p-z-modal)+1)] overflow-y-auto',
          side === 'right' && 'fixed right-0 top-0 bottom-0 w-[min(520px,92vw)] rounded-none',
          side === 'right' && 'overflow-y-auto z-[calc(var(--p-z-modal)+1)]',
          className,
        )}
        {...props}
      >
        {children}
        <DialogPrimitive.Close
          className={cn(
            'absolute top-3 right-3 grid place-items-center size-7 rounded-md',
            'text-ink-3 hover:text-ink hover:bg-raised',
            'transition-colors duration-[var(--p-dur-micro)]',
          )}
        >
          <X size={16} />
          <span className="sr-only">Close (Escape)</span>
        </DialogPrimitive.Close>
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  )
}

export function DialogHeader({ className, children }) {
  return <div className={cn('mb-3 pr-8', className)}>{children}</div>
}

export function DialogTitle({ className, children, ...props }) {
  return (
    <DialogPrimitive.Title
      className={cn('text-xl font-semibold leading-tight tracking-tight text-ink', className)}
      {...props}
    >
      {children}
    </DialogPrimitive.Title>
  )
}

export function DialogDescription({ className, children, ...props }) {
  return (
    <DialogPrimitive.Description
      className={cn('text-sm text-ink-3 mt-1', className)}
      {...props}
    >
      {children}
    </DialogPrimitive.Description>
  )
}
