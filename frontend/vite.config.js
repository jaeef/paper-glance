import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

/**
 * Port and API target come from the environment so the test suite can run its
 * own isolated pair (default 8812 -> 8811) without colliding with a dev
 * session already holding 5173/8000. Defaults are unchanged for normal use.
 */
const UI_PORT = Number(process.env.PG_UI_PORT || 5173)
const API_TARGET = process.env.PG_API_TARGET || 'http://127.0.0.1:8000'

export default defineConfig({
  // The Vite plugin, not PostCSS: it is Tailwind v4's supported path and it
  // is dramatically faster on incremental rebuilds.
  plugins: [react(), tailwindcss()],
  server: {
    port: UI_PORT,
    strictPort: process.env.PG_STRICT_PORT === '1',
    proxy: {
      '/api': {
        target: API_TARGET,
        changeOrigin: true,
      },
    },
  },
  build: { outDir: 'dist', emptyOutDir: true },
})
