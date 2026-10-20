/**
 * Render smoke test.
 *
 * A clean `vite build` proves the code parses. It does NOT prove the app runs.
 * A missing constant is a runtime ReferenceError, so the bundle builds fine and
 * the page renders blank -- which is exactly what happened once during
 * development.
 *
 * This renders the real app in a headless browser and fails if React throws or
 * if #root comes back empty. Run it against a live dev server or a preview.
 *
 *   node scripts/smoke.mjs                    # http://localhost:5173
 *   node scripts/smoke.mjs http://127.0.0.1:8000
 */

import { spawn, execFileSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'

const BASE = process.argv[2] || 'http://localhost:5173'
const ROOT = path.resolve(import.meta.dirname, '..', '..')
const PROFILE = path.join(process.env.TEMP || '.', 'pg-smoke-profile')

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH,
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    '/usr/bin/google-chrome',
    '/usr/bin/chromium',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ].filter(Boolean)
  for (const c of candidates) if (existsSync(c)) return c
  return null
}

const chrome = findChrome()
if (!chrome) {
  console.error('SKIP: no Chrome or Edge found. Set CHROME_PATH to run this check.')
  process.exit(0)
}

// Pre-flight: is anything serving?
//
// The first request to a cold Vite dev server triggers dependency optimisation
// and transforms ~3000 modules, which routinely takes longer than a plain 5s
// timeout even though the server is healthy. A too-short probe reported a
// healthy server as dead. Retry a few times with a generous per-attempt
// budget, and treat a still-empty response as "not serving".
const PROBE_ATTEMPTS = 3
const PROBE_TIMEOUT_MS = 20000

let serving = false
let lastError = ''
for (let attempt = 1; attempt <= PROBE_ATTEMPTS && !serving; attempt++) {
  try {
    const res = await fetch(BASE, { signal: AbortSignal.timeout(PROBE_TIMEOUT_MS) })
    if (res.ok) {
      serving = true
      break
    }
    lastError = `HTTP ${res.status}`
  } catch (e) {
    lastError = e.message
  }
  if (attempt < PROBE_ATTEMPTS) {
    console.log(`  attempt ${attempt} did not answer (${lastError}) — retrying`)
    await new Promise((r) => setTimeout(r, 2000))
  }
}

if (!serving) {
  console.error(`FAIL: nothing serving at ${BASE} -- ${lastError}`)
  console.error('      Start it with start.bat, then re-run this check.')
  process.exit(1)
}

console.log(`Smoke testing ${BASE} ...`)

let dom = ''
let stderr = ''
try {
  const res = spawn(chrome, [
    '--headless=new', '--disable-gpu', '--no-sandbox',
    '--user-data-dir=' + PROFILE,
    '--enable-logging=stderr', '--v=0',
    '--virtual-time-budget=9000',
    '--dump-dom', BASE,
  ], { stdio: ['ignore', 'pipe', 'pipe'] })

  let out = ''
  res.stdout.on('data', (d) => { out += d })
  res.stderr.on('data', (d) => { stderr += d })
  await new Promise((resolve) => res.on('close', resolve))
  dom = out
} catch (e) {
  console.error(`FAIL: could not launch the browser -- ${e.message}`)
  process.exit(1)
}

// 1. Runtime errors from the console
const errors = stderr
  .split(/\r?\n/)
  .filter((l) => /CONSOLE/.test(l) && /(Uncaught|ReferenceError|TypeError|SyntaxError|is not defined|Cannot read)/.test(l))

if (errors.length) {
  console.error(`FAIL: ${errors.length} runtime error(s) in the browser console:`)
  for (const e of errors.slice(0, 6)) console.error('  ' + e.replace(/^.*CONSOLE:\d*\]\s*/, ''))
  process.exit(1)
}

// 2. Did React actually mount?
// #root contains nested divs, so a lazy regex cannot delimit it. Slice from the
// opening tag to </body> instead, then strip the single closing tag.
const openAt = dom.indexOf('<div id="root">')
if (openAt === -1) {
  console.error('FAIL: could not find #root in the rendered DOM')
  process.exit(1)
}
const tail = dom.slice(openAt + '<div id="root">'.length)
const bodyEnd = tail.indexOf('</body>')
const inner = (bodyEnd === -1 ? tail : tail.slice(0, bodyEnd))
  .replace(/<\/div>\s*$/, '')
  .trim()

if (!inner) {
  console.error('FAIL: #root is empty -- React rendered nothing.')
  console.error('      Check the browser console for the first error.')
  process.exit(1)
}

// 3. Is the copy a new user actually sees?
const required = [
  ['heading', /Paper Glance/i],
  ['search input', /<input[^>]*id="topic"/],
  // The hint names every source, so a first-time visitor can see the scope.
  ['search hint', /placeholder="Search papers across arXiv, HAL, OpenAIRE, Europe PMC, DOAJ/i],
  ['search button', />\s*Search\s*</],
  ['value proposition', /see at a glance which\s+fields they belong to/i],
  ['empty-state guidance', /Type a topic above and press Search/i],
  ['empty-state heading', /Search across arXiv, OpenAIRE, HAL, Europe PMC/i],
]
const missing = required.filter(([, re]) => !re.test(inner)).map(([name]) => name)
if (missing.length) {
  console.error('FAIL: rendered, but missing: ' + missing.join(', '))
  console.error('      rendered ' + inner.length + ' chars')
  process.exit(1)
}

console.log('PASS  React mounted, ' + inner.length + ' chars of UI.')
console.log('      heading, search hint, input, button and empty-state copy all present.')
