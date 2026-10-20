import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { ThemeProvider } from 'next-themes'
import { MotionConfig } from 'framer-motion'

// Self-hosted variable fonts. Two families only: Geist for everything
// (weight does the hierarchy) and Geist Mono for numerals, DOIs, BibTeX keys
// and axis ticks. The previous build pulled Plus Jakarta Sans from the Google
// Fonts CDN, which is an external request a localhost app does not need to
// make, and a face that reads as "nobody chose".
import '@fontsource-variable/geist'
import '@fontsource-variable/geist-mono'

import App from './App'
import './styles/app.css'

/**
 * ThemeProvider (next-themes) drives [data-theme="light"|"dark"] on <html>,
 * persisted to localStorage and resolved from the OS on first visit.
 * MotionConfig reducedMotion="user" makes every framer-motion animation
 * respect the OS preference, matching the CSS layer.
 */
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <ThemeProvider
      attribute="data-theme"
      defaultTheme="system"
      enableSystem
      disableTransitionOnChange
    >
      <MotionConfig reducedMotion="user">
        <App />
      </MotionConfig>
    </ThemeProvider>
  </StrictMode>,
)
