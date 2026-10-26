/** Formatting and derived-value helpers.
 *  Everything that could be absent returns a visible em-dash or null --
 *  never a fabricated placeholder. */

export const DASH = '—'

export function fmtInt(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return DASH
  return new Intl.NumberFormat().format(Math.round(value))
}

export function fmtCompact(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return DASH
  if (Math.abs(value) >= 1000) {
    return new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 }).format(value)
  }
  return String(Math.round(value))
}

export function fmtNum(value, digits = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return DASH
  return Number(value).toFixed(digits)
}

export const CURRENT_YEAR = new Date().getFullYear()

/** Citations per year since publication. A 2019 paper with 500 citations and a
 *  2025 paper with 50 are not comparable on raw count. Returns null when either
 *  input is unknown -- never 0, which would read as "uncited". */
export function citesPerYear(paper, now = CURRENT_YEAR) {
  if (!paper?.cited_by_count && paper?.cited_by_count !== 0) return null
  if (!paper?.year) return null
  const years = Math.max(1, now - paper.year + 1)
  return paper.cited_by_count / years
}

export function authorLine(paper, max = 3) {
  const names = (paper.authors || []).map((a) => a.name).filter(Boolean)
  if (names.length === 0) return null
  if (names.length <= max) return names.join(', ')
  return `${names.slice(0, max).join(', ')} +${names.length - max} more`
}

export function venueLine(paper) {
  return paper?.venue?.name || null
}

export function doiOf(paper) {
  if (!paper?.doi) return null
  return String(paper.doi).replace(/^https?:\/\/doi\.org\//, '')
}

/** Clean HTML/JATS XML tags and unescape entities from abstracts and titles. */
export function cleanMarkup(text) {
  if (!text) return ''
  let clean = String(text)
    .replace(/<jats:title>\s*abstract\s*<\/jats:title>/gi, '')
    .replace(/<title>\s*abstract\s*<\/title>/gi, '')
    .replace(/<\/?(?:p|div|sec|jats:sec|jats:p|br|h\d|jats:title)[^>]*>/gi, ' ')
    .replace(/<[^>]+>/g, '')

  if (typeof document !== 'undefined') {
    try {
      const doc = new DOMParser().parseFromString(clean, 'text/html')
      clean = doc.body.textContent || clean
    } catch {
      clean = clean
        .replace(/&amp;/g, '&')
        .replace(/&lt;/g, '<')
        .replace(/&gt;/g, '>')
        .replace(/&quot;/g, '"')
        .replace(/&#39;|&apos;/g, "'")
        .replace(/&nbsp;/g, ' ')
    }
  } else {
    clean = clean
      .replace(/&amp;/g, '&')
      .replace(/&lt;/g, '<')
      .replace(/&gt;/g, '>')
      .replace(/&quot;/g, '"')
      .replace(/&#39;|&apos;/g, "'")
      .replace(/&nbsp;/g, ' ')
  }
  return clean.replace(/\s+/g, ' ').trim()
}

