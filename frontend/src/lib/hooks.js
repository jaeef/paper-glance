import { useEffect, useRef, useState, useSyncExternalStore } from 'react'

/** Measure an element's width. The glance strip needs real pixel width to lay
 *  out dots without distorting text the way a scaled viewBox would. */
export function useMeasure() {
  const ref = useRef(null)
  const [width, setWidth] = useState(0)

  useEffect(() => {
    const element = ref.current
    if (!element) return
    if (typeof ResizeObserver === 'undefined') {
      setWidth(element.getBoundingClientRect().width)
      return
    }
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0]
      if (entry) setWidth(entry.contentRect.width)
    })
    observer.observe(element)
    setWidth(element.getBoundingClientRect().width)
    return () => observer.disconnect()
  }, [])

  return [ref, width]
}

/** Global hotkeys. Ignores keystrokes typed into inputs, textareas and selects
 *  except for Escape. */
export function useHotkeys(handlers, enabled = true) {
  const saved = useRef(handlers)
  saved.current = handlers

  useEffect(() => {
    if (!enabled) return
    function onKey(event) {
      const target = event.target
      const tag = target?.tagName
      const typing = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target?.isContentEditable

      if (event.key === 'Escape') {
        saved.current.onEscape?.(event)
        return
      }
      if (typing || event.metaKey || event.ctrlKey || event.altKey) return

      const key = event.key
      if (key === '/') {
        event.preventDefault()
        saved.current.onFocusSearch?.(event)
      } else if (key === 'j' || key === 'ArrowDown') {
        if (!saved.current.onNext) return
        event.preventDefault()
        saved.current.onNext(event)
      } else if (key === 'k' || key === 'ArrowUp') {
        if (!saved.current.onPrev) return
        event.preventDefault()
        saved.current.onPrev(event)
      } else if (key === 'Enter') {
        saved.current.onOpen?.(event)
      } else if (key === '?') {
        event.preventDefault()
        saved.current.onHelp?.(event)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [enabled])
}

/** Track a CSS media query. Read through useSyncExternalStore so the first
 *  paint already has the right answer and there is no stale-closure effect. */
export function useMediaQuery(query) {
  return useSyncExternalStore(
    (onChange) => {
      if (typeof window === 'undefined' || !window.matchMedia) return () => {}
      const media = window.matchMedia(query)
      media.addEventListener('change', onChange)
      return () => media.removeEventListener('change', onChange)
    },
    () => (typeof window !== 'undefined' && window.matchMedia
      ? window.matchMedia(query).matches
      : false),
    () => false,
  )
}

/** True when the windowed table cannot fit. The table has a 620px minimum
 *  width, so below 768px cards are the only readable layout. */
export function useIsMobile() {
  return useMediaQuery('(max-width: 767px)')
}

/** Polite live-region announcer. */
export function useAnnouncer() {
  const [message, setMessage] = useState('')
  function announce(text) {
    // Re-announce identical messages by nudging the string.
    setMessage((prev) => (prev === text ? `${text} ` : text))
  }
  return [message, announce]
}
