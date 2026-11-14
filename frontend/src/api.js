const JSON_HEADERS = { 'Content-Type': 'application/json' }

/** Turn FastAPI's 422 shape into one readable line. */
function describeFastapiDetail(detail) {
  if (!Array.isArray(detail)) return String(detail)
  const parts = detail.map((d) => {
    const field = Array.isArray(d.loc) ? d.loc.filter((x) => x !== 'body').join('.') : ''
    const msg = String(d.msg || '').replace(/^Value error, /, '')
    return field ? `${field}: ${msg}` : msg
  })
  return parts.join('; ') || 'The request was rejected as invalid.'
}

/** Say what the status means, and whether the user can do anything about it. */
function describeStatus(status, kind) {
  if (kind === 'budget_exhausted') return 'The free search budget is used up for today.'
  switch (status) {
    case 400: return 'The backend rejected those search filters.'
    case 404: return 'That is not an endpoint this app has.'
    case 422: return 'Those search parameters were rejected as invalid.'
    case 429: return 'A source is rate limiting this app. Wait a moment and search again.'
    case 502: return 'An upstream source returned something unreadable. Try again, or pin a different source.'
    case 503: return 'The backend is not available right now.'
    case 504: return 'A source took too long to answer and was given up on.'
    default:
      if (status >= 500) return `The backend hit an unexpected error (${status}). That is a bug on this side, not a problem with your search.`
      return `Request failed (${status}).`
  }
}

class ApiError extends Error {
  constructor(message, kind, status) {
    super(message)
    this.name = 'ApiError'
    this.kind = kind || 'error'
    this.status = status
  }
}

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(path, options)
  } catch (cause) {
    throw new ApiError(
      'Cannot reach the backend. Start it with: uvicorn app.main:app --port 8000  (from backend/)',
      'offline',
      0,
    )
  }

  if (!response.ok) {
    let kind = 'error'
    let message = ''
    try {
      const body = await response.json()
      if (body?.error?.message) {
        message = body.error.message
        kind = body.error.kind || kind
      } else if (body?.detail) {
        // FastAPI validation errors arrive as a list of objects, not a string.
        const detail = body.detail
        message = typeof detail === 'string' ? detail : describeFastapiDetail(detail)
      }
    } catch {
      /* non-JSON error body */
    }

    if (!message) {
      // "Request failed (500)" told the user nothing they could act on. Name
      // the status in words and, for a 5xx, say plainly that it is a bug on
      // this side rather than a bad query -- because for a search page it
      // almost always is.
      message = describeStatus(response.status, kind)
    }
    throw new ApiError(message, kind, response.status)
  }

  return response.json()
}

export function searchPapers({ topic, minYear, maxYear, sort, perPage, page, oaOnly, pdfOnly, workType, source, signal }) {
  const params = new URLSearchParams()
  params.set('topic', topic)
  if (minYear) params.set('min_year', minYear)
  if (maxYear) params.set('max_year', maxYear)
  if (sort) params.set('sort', sort)
  if (perPage) params.set('per_page', perPage)
  if (page) params.set('page', page)
  if (oaOnly === false) params.set('oa_only', 'false')
  if (pdfOnly) params.set('pdf_only', 'true')
  if (workType && workType !== 'any') params.set('work_type', workType)
  if (source && source !== 'all') params.set('source', source)
  return request(`/api/search?${params.toString()}`, { signal })
}

export const getHealth = () => request('/api/health')

export const listSets = () => request('/api/sets')

export const getSet = (id) => request(`/api/sets/${encodeURIComponent(id)}`)

export const saveSet = (payload) =>
  request('/api/sets', { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(payload) })

export const deleteSet = (id) =>
  request(`/api/sets/${encodeURIComponent(id)}`, { method: 'DELETE' })

export const renameSet = (id, name) =>
  request(`/api/sets/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: JSON_HEADERS,
    body: JSON.stringify({ name }),
  })

export const exportUrl = (id, format) => `/api/sets/${encodeURIComponent(id)}/export?format=${format}`

export const getLibrary = () => request('/api/library')

export const saveLibraryItem = (item) =>
  request('/api/library', { method: 'PUT', headers: JSON_HEADERS, body: JSON.stringify(item) })

export const deleteLibraryItem = (key) =>
  request(`/api/library?key=${encodeURIComponent(key)}`, { method: 'DELETE' })

export { ApiError }
