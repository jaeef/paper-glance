import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

/**
 * Merge conditional class names, letting later Tailwind utilities win over
 * earlier ones in the same group. Without twMerge, `cn('p-2', 'p-4')` emits
 * both and the winner depends on stylesheet order rather than intent.
 */
export function cn(...inputs) {
  return twMerge(clsx(inputs))
}
