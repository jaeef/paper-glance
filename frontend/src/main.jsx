import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { ThemeProvider } from 'next-themes'
import { MotionConfig } from 'framer-motion'

// Self-hosted fonts matching the design system: Geist available but unused;
// Inter imported below for now. JetBrains Mono for numerals, DOIs, BibTeX keys.
import '@fontsource/inter/400.css'
import '@fontsource/inter/500.css'
import '@fontsource/inter/600.css'
import '@fontsource/inter/700.css'
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/500.css'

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
      attribute="class"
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
