/**
 * Custom Paper Glance SVG Logo.
 * Designed specifically for scholarly paper discovery:
 * Layered academic manuscripts with a precision literature glance focal line.
 */
export default function Logo({ size = 32, className = '' }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      {/* Background soft glow / base */}
      <rect
        x="2"
        y="2"
        width="28"
        height="28"
        rx="8"
        className="fill-indigo-500/10 dark:fill-indigo-500/15"
      />

      {/* Back manuscript sheet */}
      <rect
        x="6"
        y="8.5"
        width="16"
        height="18"
        rx="2.5"
        className="fill-neutral-400/20 stroke-neutral-400/40 dark:fill-neutral-600/30 dark:stroke-neutral-500/40"
        strokeWidth="1.2"
        transform="rotate(-4 6 8.5)"
      />

      {/* Front primary paper sheet */}
      <rect
        x="9"
        y="5"
        width="16"
        height="20"
        rx="2.5"
        className="fill-surface stroke-indigo-600/50 dark:stroke-indigo-400/50"
        strokeWidth="1.5"
      />

      {/* Folded corner indicator */}
      <path
        d="M21 5L25 9H22.5C21.67 9 21 8.33 21 7.5V5Z"
        className="fill-indigo-600/20 dark:fill-indigo-400/25 stroke-indigo-600/50 dark:stroke-indigo-400/50"
        strokeWidth="1"
        strokeLinejoin="round"
      />

      {/* Academic document lines */}
      <line
        x1="12"
        y1="9.5"
        x2="17.5"
        y2="9.5"
        className="stroke-indigo-600/70 dark:stroke-indigo-400/70"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      <line
        x1="12"
        y1="13"
        x2="22"
        y2="13"
        className="stroke-ink/40 dark:stroke-ink/40"
        strokeWidth="1.2"
        strokeLinecap="round"
      />
      <line
        x1="12"
        y1="16"
        x2="22"
        y2="16"
        className="stroke-ink/40 dark:stroke-ink/40"
        strokeWidth="1.2"
        strokeLinecap="round"
      />
      <line
        x1="12"
        y1="19"
        x2="18.5"
        y2="19"
        className="stroke-ink/30 dark:stroke-ink/30"
        strokeWidth="1.2"
        strokeLinecap="round"
      />

      {/* Precision glance / focus lens element */}
      <circle
        cx="21.5"
        cy="21.5"
        r="3.5"
        className="fill-surface stroke-indigo-600 dark:stroke-indigo-400"
        strokeWidth="1.5"
      />
      <path
        d="M24 24L26.5 26.5"
        className="stroke-indigo-600 dark:stroke-indigo-400"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  )
}
