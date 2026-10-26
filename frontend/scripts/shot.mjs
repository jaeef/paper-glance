/**
 * Visual capture.
 *
 * Drives the real app in headless Chrome over the DevTools protocol and writes
 * PNGs. A passing build proves the code compiles; it does not prove the design
 * looks right. This is how you check that with pixels instead of inference.
 *
 *   node scripts/shot.mjs [baseUrl] [outDir]
 *
 * Requires a live server. Results come from the seeded demo set so the result
 * surface renders immediately, without waiting 10-20s on an upstream search.
 */

import { spawn } from 'node:child_process'
import { existsSync, mkdirSync, writeFileSync, rmSync } from 'node:fs'
import path from 'node:path'

const BASE = process.argv[2] || 'http://localhost:5173'
const OUT = process.argv[3] || path.join(process.env.TEMP || '.', 'pg-shots')
const PROFILE = path.join(process.env.TEMP || '.', 'pg-shot-profile')
const PORT = 9334

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH,
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  ].filter(Boolean)
  for (const c of candidates) if (existsSync(c)) return c
  return null
}

const chrome = findChrome()
if (!chrome) {
  console.error('SKIP: no Chrome or Edge found.')
  process.exit(0)
}

let serving = false
for (let i = 0; i < 3 && !serving; i++) {
  try {
    const res = await fetch(BASE, { signal: AbortSignal.timeout(20000) })
    if (res.ok) serving = true
  } catch (e) {
    if (i === 2) {
      console.error(`FAIL: nothing serving at ${BASE} -- ${e.message}`)
      process.exit(1)
    }
    await new Promise((r) => setTimeout(r, 2000))
  }
}

mkdirSync(OUT, { recursive: true })
rmSync(PROFILE, { recursive: true, force: true })
mkdirSync(PROFILE, { recursive: true })

const browser = spawn(chrome, [
  '--headless=new', '--disable-gpu', '--no-sandbox',
  '--hide-scrollbars',
  '--window-size=1500,1000',
  '--force-device-scale-factor=2',
  `--remote-debugging-port=${PORT}`,
  '--user-data-dir=' + PROFILE,
  BASE,
], { stdio: ['ignore', 'ignore', 'pipe'] })

let wsUrl = null
for (let i = 0; i < 60 && !wsUrl; i++) {
  await new Promise((r) => setTimeout(r, 500))
  try {
    const r = await fetch(`http://127.0.0.1:${PORT}/json/list`, {
      signal: AbortSignal.timeout(1500),
    })
    const tabs = await r.json()
    const page = tabs.find((t) => t.type === 'page' && t.webSocketDebuggerUrl)
    if (page) wsUrl = page.webSocketDebuggerUrl
  } catch { /* not up yet */ }
}

if (!wsUrl) {
  console.error('FAIL: no DevTools endpoint')
  browser.kill()
  process.exit(1)
}

const ws = new WebSocket(wsUrl)
let nextId = 1
const pending = new Map()

ws.addEventListener('message', (event) => {
  let msg
  try { msg = JSON.parse(event.data) } catch { return }
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id)
    pending.delete(msg.id)
    if (msg.error) reject(new Error(msg.error.message))
    else resolve(msg.result)
  }
})

function send(method, params = {}) {
  const id = nextId++
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject })
    ws.send(JSON.stringify({ id, method, params }))
    setTimeout(() => {
      if (pending.has(id)) {
        pending.delete(id)
        reject(new Error(`${method} timed out`))
      }
    }, 120000)
  })
}

async function evaluate(expression) {
  const r = await send('Runtime.evaluate', {
    expression,
    awaitPromise: true,
    returnByValue: true,
  })
  if (r.exceptionDetails) {
    throw new Error(r.exceptionDetails.exception?.description || 'evaluate failed')
  }
  return r.result?.value
}

await new Promise((r) => {
  ws.addEventListener('open', r, { once: true })
})

await send('Page.enable')
await send('Runtime.enable')
// Deliberately NOT using Emulation.setDeviceMetricsOverride +
// captureBeyondViewport. That combination reports a synthetic viewport which
// does not trigger ResizeObserver or the virtualizer's scroll measurement, so
// the glance strip stays at "Measuring…" and the windowed table renders zero
// rows. Both surfaces then photograph empty while being perfectly healthy --
// which is worse than no screenshot, because it looks like a bug.
// A real window size measures correctly. Retina is approximated with a 2x
// device scale factor applied by the browser's own scaling instead.

async function shoot(name) {
  const r = await send('Page.captureScreenshot', { format: 'png' })
  const file = path.join(OUT, name + '.png')
  writeFileSync(file, Buffer.from(r.data, 'base64'))
  console.log(`  ok   ${name}.png`)
}

async function goto(url) {
  await send('Page.navigate', { url })
  // Wait for React to paint something.
  for (let i = 0; i < 40; i++) {
    await new Promise((r) => setTimeout(r, 400))
    const ok = await evaluate('!!document.querySelector("#root")?.children.length')
    if (ok) return
  }
  throw new Error('app never mounted')
}

console.log(`Capturing to ${OUT}`)

try {
  // 1 + 2: the search surface, both themes.
  for (const theme of ['dark', 'light']) {
    await goto(BASE)
    await evaluate(`localStorage.setItem('theme', '${theme}'); document.documentElement.classList.toggle('dark', '${theme}' === 'dark'); true`)
    await new Promise((r) => setTimeout(r, 700))
    await shoot(`01-search-${theme}`)

    // Typed state: catches the doubled native + custom clear glyph.
    await evaluate(`
      (() => {
        const input = document.querySelector('input[type="search"]');
        if (!input) return false;
        const setValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
        setValue.call(input, 'diffusion models');
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.focus();
        return true;
      })()
    `)
    await new Promise((r) => setTimeout(r, 400))
    await shoot(`05-search-typed-${theme}`)

    await evaluate(`
      (() => {
        const btn = [...document.querySelectorAll('button')]
          .find(b => b.textContent.trim().startsWith('Filters'));
        if (!btn) return false;
        btn.click();
        return true;
      })()
    `)
    await new Promise((r) => setTimeout(r, 500))
    await shoot(`06-filters-${theme}`)
  }

  // 3 + 4: the result surface. Open the seeded demo set through the header
  // drawer, which is the same path a user takes -- no test-only hook needed.
  for (const theme of ['dark', 'light']) {
    await goto(BASE)
    await evaluate(`localStorage.setItem('theme', '${theme}'); document.documentElement.classList.toggle('dark', '${theme}' === 'dark'); true`)
    await new Promise((r) => setTimeout(r, 400))

    const opened = await evaluate(`
      (async () => {
        const r = await fetch('/api/sets');
        const b = await r.json();
        const s = b.sets && b.sets[0];
        return s ? s.id : null;
      })()
    `)
    if (!opened) {
      console.log('  skip results -- no saved set. Run: cd backend && python -m scripts.seed_demo')
      continue
    }

    // Drive it through the real "Open" button in the saved-sets drawer. Going
    // via the palette was a mistake: matching on the text "Open" also hits
    // "Open help" in the Actions group, which navigates nowhere useful.
    await evaluate(`
      (() => {
        const btn = [...document.querySelectorAll('button')]
          .find(b => b.textContent.includes('Saved sets'));
        if (!btn) return false;
        btn.click();
        return true;
      })()
    `)
    await new Promise((r) => setTimeout(r, 700))
    await shoot(`04-saved-sets-${theme}`)
    await evaluate(`
      (() => {
        const btns = [...document.querySelectorAll('button')];
        const open = btns.find(b => b.textContent.trim() === 'Open');
        if (!open) return false;
        open.click();
        return true;
      })()
    `)
    await new Promise((r) => setTimeout(r, 2500))
    const loaded = await evaluate('document.querySelectorAll("[data-paper]").length')
    if (!loaded) {
      console.log(`  skip results-${theme} -- set did not load (0 rows)`)
      continue
    }
    await evaluate(`document.documentElement.classList.toggle('dark', '${theme}' === 'dark'); true`)
    await new Promise((r) => setTimeout(r, 500))
    await shoot(`02-results-${theme}`)

    // 5: the docked inspector, which is the structural change in this redesign.
    const hasRow = await evaluate('!!document.querySelector("[data-paper]")')
    if (hasRow) {
      await evaluate('document.querySelector("[data-paper]").click(); true')
      await new Promise((r) => setTimeout(r, 1200))
      await shoot(`03-inspector-${theme}`)
    }
  }
} catch (e) {
  console.error(`  FAIL: ${e.message}`)
  process.exitCode = 1
} finally {
  try { ws.close() } catch { /* ignore */ }
  browser.kill()
}

console.log('done')
process.exit(process.exitCode || 0)
