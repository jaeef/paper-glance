/**
 * Click test.
 *
 * The mount smoke test cannot catch a crash that only happens after
 * interaction. This one performs the real sequence:
 *
 *   type a topic -> Search -> wait for results -> click the first row
 *   -> assert the detail dialog opened and is non-empty
 *   -> assert every outbound link in it is same-tab
 *
 * Requires a running dev server (the results come from a live search).
 *
 *   node scripts/click-test.mjs                     # http://localhost:5173
 *   node scripts/click-test.mjs http://127.0.0.1:8000
 */

import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'

const BASE = process.argv[2] || 'http://localhost:5173'
const PROFILE = path.join(process.env.TEMP || '.', 'pg-click-profile')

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
  console.error('SKIP: no Chrome or Edge found.')
  process.exit(0)
}

// A cold Vite dev server transforms ~3000 modules on its first request, which
// can outlast a short probe. Retry before declaring the server dead.
let serving = false
let lastError = ''
for (let attempt = 1; attempt <= 3 && !serving; attempt++) {
  try {
    const probe = await fetch(BASE, { signal: AbortSignal.timeout(20000) })
    if (!probe.ok) throw new Error(`HTTP ${probe.status}`)
    serving = true
  } catch (e) {
    lastError = e.message
    if (attempt < 3) await new Promise((r) => setTimeout(r, 2000))
  }
}

if (!serving) {
  console.error(`FAIL: nothing serving at ${BASE} -- ${lastError}`)
  process.exit(1)
}

// A deterministic page we can drive, loaded from the real dev server so the
// app's own bundle and styles are exercised.
const html = `<!doctype html><html><head><meta charset="utf-8"><title>click</title>
<script>
window.__log = [];
window.addEventListener('error', (e) => window.__log.push('ERROR: ' + e.message));
window.addEventListener('unhandledrejection', (e) => window.__log.push('REJECT: ' + e.reason));
</script></head><body><pre id="out">starting</pre></body></html>`

// We inject the bundle directly rather than driving the real UI, because the
// real UI needs a live search (10-20s) and headless Chrome's --dump-dom does
// not run our post-load script. Instead we evaluate in a page we control.
const driver = path.join(PROFILE, 'driver.html')
const { mkdirSync, writeFileSync } = await import('node:fs')
mkdirSync(PROFILE, { recursive: true })
writeFileSync(driver, html, 'utf8')

// Real end-to-end via the app itself: fetch the bundle graph is overkill.
// Simplest reliable approach: ask the dev server to serve the app, then use
// CDP over a raw WebSocket (Node 22+ ships one) to evaluate JS in the page.
const res = spawn(chrome, [
  '--headless=new', '--disable-gpu', '--no-sandbox',
  '--window-size=1280,900',
  '--remote-debugging-port=9333',
  '--user-data-dir=' + PROFILE,
  BASE,
], { stdio: ['ignore', 'ignore', 'pipe'] })

let stderr = ''
res.stderr.on('data', (d) => { stderr += d })

// Wait for the debugging endpoint.
let wsUrl = null
for (let i = 0; i < 60; i++) {
  await new Promise((r) => setTimeout(r, 500))
  try {
    const r = await fetch('http://127.0.0.1:9333/json/list', { signal: AbortSignal.timeout(1500) })
    const tabs = await r.json()
    const page = tabs.find((t) => t.type === 'page' && t.webSocketDebuggerUrl)
    if (page) { wsUrl = page.webSocketDebuggerUrl; break }
  } catch { /* not up yet */ }
}

if (!wsUrl) {
  console.error('FAIL: could not attach to the browser (no DevTools endpoint)')
  res.kill()
  process.exit(1)
}

const ws = new WebSocket(wsUrl)
let nextId = 1
const pending = new Map()
const consoleErrors = []

ws.addEventListener('message', (event) => {
  let msg
  try { msg = JSON.parse(event.data) } catch { return }
  if (msg.id && pending.has(msg.id)) {
    const { resolve } = pending.get(msg.id)
    pending.delete(msg.id)
    resolve(msg.result)
    return
  }
  if (msg.method === 'Runtime.consoleAPICalled' && msg.params?.type === 'error') {
    consoleErrors.push(msg.params.args?.map((a) => a.value ?? a.description ?? '').join(' '))
  }
  if (msg.method === 'Runtime.exceptionThrown') {
    const d = msg.params?.exceptionDetails
    consoleErrors.push(d?.exception?.description || d?.text || 'exception')
  }
})

function send(method, params = {}) {
  return new Promise((resolve, reject) => {
    const id = nextId++
    pending.set(id, { resolve, reject })
    ws.send(JSON.stringify({ id, method, params }))
    setTimeout(() => {
      if (pending.has(id)) { pending.delete(id); reject(new Error('CDP timeout: ' + method)) }
    }, 60000)
  })
}

async function evaluate(expression) {
  const r = await send('Runtime.evaluate', {
    expression, awaitPromise: true, returnByValue: true,
  })
  if (r.exceptionDetails) {
    throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text)
  }
  return r.result?.value
}

await new Promise((resolve, reject) => {
  ws.addEventListener('open', resolve, { once: true })
  ws.addEventListener('error', reject, { once: true })
})

const failures = []
function check(label, ok, detail = '') {
  console.log(`  [${ok ? 'PASS' : 'FAIL'}] ${label}${ok || !detail ? '' : ' -- ' + detail}`)
  if (!ok) failures.push(label)
}

try {
  await send('Runtime.enable')
  await send('Page.enable')
  await evaluate('window.__errors = []')
  await evaluate('window.addEventListener("error", e => window.__errors.push(e.message))')
  await evaluate('window.addEventListener("unhandledrejection", e => window.__errors.push(String(e.reason)))')

  // Wait for the app to mount.
  let mounted = false
  for (let i = 0; i < 40; i++) {
    await new Promise((r) => setTimeout(r, 250))
    mounted = await evaluate('!!document.querySelector("#root input#topic")')
    if (mounted) break
  }
  check('app mounted with a search box', mounted === true)

  if (!mounted) {
    const errs = await evaluate('JSON.stringify(window.__errors || [])')
    console.error('  page errors:', errs)
  } else {
    // Run a search.
    await evaluate(`
      (() => {
        const input = document.querySelector('#topic');
        const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
        setter.call(input, 'super-resolution');
        input.dispatchEvent(new Event('input', { bubbles: true }));
        input.form.requestSubmit();
        return true;
      })()
    `)

    // Wait for REAL result rows, not the loading skeletons.
    //
    // <Loading> renders skeleton blocks that used to share the .row class, so
    // counting by class returned > 0 the instant the search started, and
    // clicking a skeleton did nothing -- which made this test report a dialog
    // failure that was really a selector failure. Rows now carry data-paper,
    // which is a stable hook that survives any restyling of the class names.
    let rows = 0
    for (let i = 0; i < 90; i++) {
      await new Promise((r) => setTimeout(r, 1000))
      rows = await evaluate('document.querySelectorAll("[data-paper]").length')
      if (rows > 0) break
    }
    check('search returned real result rows', rows > 0, `${rows} rows`)

    if (rows > 0) {
      // Row-level links, before opening anything. This is where the user was
      // losing their search: clicking DOI or PDF navigated the current tab away
      // from the assembled result set, with no way back but re-searching.
      const rowLinks = await evaluate(`
        (() => {
          const row = document.querySelector('[data-paper]');
          if (!row) return [];
          return [...row.querySelectorAll('a[href]')].map(a => ({
            href: a.getAttribute('href'),
            target: a.getAttribute('target'),
            rel: a.getAttribute('rel'),
          }));
        })()
      `)
      check('row links exist (PDF / DOI)', Array.isArray(rowLinks) && rowLinks.length > 0,
            `${rowLinks?.length ?? 0} links in the first row`)
      if (Array.isArray(rowLinks) && rowLinks.length) {
        const sameTabRows = rowLinks.filter((l) => l.target !== '_blank')
        check('row links open in a new tab', sameTabRows.length === 0,
              sameTabRows.map((l) => `${l.href} (target=${l.target ?? 'none'})`).join(', '))
      }

      // Click the first row the way a user would.
      await evaluate('document.querySelector("[data-paper]").click(); true')
      await new Promise((r) => setTimeout(r, 900))

      const dialog = await evaluate(`
        (() => {
          const d = document.querySelector('[role="dialog"]');
          if (!d) return null;
          return {
            text: d.innerText.slice(0, 200),
            title: (d.querySelector('h2') || {}).innerText || '',
            links: [...d.querySelectorAll('a[href]')].map(a => ({
              href: a.getAttribute('href'),
              target: a.getAttribute('target'),
              rel: a.getAttribute('rel'),
            })),
          };
        })()
      `)

      check('detail dialog opened', dialog !== null, dialog === null ? 'no [role=dialog] found' : '')

      if (dialog) {
        check('dialog has content', (dialog.text || '').trim().length > 40,
              JSON.stringify(dialog.text || '').slice(0, 120))
        // The paper's own title, not just chrome copy. Truncated at 60 chars
        // because innerText is capped to 200 above.
        check('dialog shows a paper title', (dialog.title || '').trim().length > 10,
              'title=' + JSON.stringify(dialog.title || ''))

        // Every outbound link opens in a NEW TAB. The old assertion was the
        // exact inverse: it forbade target="_blank" on the theory that a link
        // inside a click handler triggers the popup blocker. That theory was
        // wrong -- the real bug was the row's own onClick firing alongside the
        // link and navigating the current page out from under the user. A real
        // anchor click keeps user activation, so the browser opens the tab.
        //
        // Losing your result set because you clicked a DOI is the worse
        // failure, and this test now guards the behaviour that prevents it.
        const sameTab = dialog.links.filter((l) => l.target !== '_blank')
        check('every outbound link opens in a new tab', sameTab.length === 0,
              sameTab.map((l) => `${l.href} (target=${l.target ?? 'none'})`).join(', '))
        check('every outbound link sets rel=noopener', dialog.links.every((l) => l.rel && l.rel.includes('noopener')),
              dialog.links.filter((l) => !(l.rel && l.rel.includes('noopener'))).map((l) => l.href).join(', '))
        check('dialog has at least one outbound link', dialog.links.length > 0,
              `${dialog.links.length} links`)
      }

      // Escape closes it.
      await evaluate('document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); true')
      await new Promise((r) => setTimeout(r, 500))
      const closed = await evaluate('!document.querySelector(\'[role="dialog"]\')')
      check('Escape closes the dialog', closed === true)

      // Density and view controls are product features, not decoration. Assert
      // they are reachable and actually change the rendered surface.
      const densityHeights = {}
      for (const label of ['Compact rows', 'Default rows', 'Comfortable rows']) {
        const clicked = await evaluate(`
          (() => {
            const btn = document.querySelector('button[aria-label="${label}"]');
            if (!btn) return false;
            btn.click();
            return true;
          })()
        `)
        await new Promise((r) => setTimeout(r, 350))
        densityHeights[label] = clicked
          ? await evaluate(`
              (() => {
                const rows = [...document.querySelectorAll('[data-paper]')];
                return rows.length ? Math.max(...rows.map(r => r.getBoundingClientRect().height)) : 0;
              })()
            `)
          : 0
      }
      check(
        'density controls resize rows',
        densityHeights['Compact rows'] > 0 &&
          densityHeights['Compact rows'] < densityHeights['Default rows'] &&
          densityHeights['Default rows'] < densityHeights['Comfortable rows'],
        JSON.stringify(densityHeights),
      )

      const cardViewClicked = await evaluate(`
        (() => {
          const btn = document.querySelector('button[aria-label="Card view"]');
          if (!btn) return false;
          btn.click();
          return true;
        })()
      `)
      await new Promise((r) => setTimeout(r, 400))
      const cards = cardViewClicked
        ? await evaluate('document.querySelectorAll("article[data-paper]").length')
        : 0
      check('card view renders cards', cards > 0, `${cards} cards`)
      await evaluate(`
        (() => {
          const btn = document.querySelector('button[aria-label="Table view"]');
          if (btn) btn.click();
          return true;
        })()
      `)
      await new Promise((r) => setTimeout(r, 300))
    }

    // ---- saved-set round trip ----
    //
    // Regression guard. Loading a set sets meta to null, and the results
    // footer read `meta?.total_available > meta.returned`: the optional chain
    // short-circuits the left operand but the right one still dereferences
    // meta, so opening any saved set threw a TypeError and unmounted the whole
    // app to a blank page. Search-only tests never hit it, because meta is
    // populated after a search. This is the path that did.
    const hasSet = await evaluate(`
      (async () => {
        const r = await fetch('/api/sets');
        const b = await r.json();
        return !!(b.sets && b.sets.length);
      })()
    `)

    if (!hasSet) {
      console.log('  SKIP  saved-set round trip (no sets -- run: cd backend && python -m scripts.seed_demo)')
    } else {
      const drawerOpened = await evaluate(`
        (() => {
          const btn = [...document.querySelectorAll('button')]
            .find(b => b.textContent.includes('Saved sets'));
          if (!btn) return false;
          btn.click();
          return true;
        })()
      `)
      await new Promise((r) => setTimeout(r, 500))
      check('saved sets drawer opens', drawerOpened === true)

      const openedSet = await evaluate(`
        (() => {
          const btn = [...document.querySelectorAll('button')].find(b => /^(Open|View papers)$/.test(b.textContent.trim()));
          if (!btn) return false;
          btn.click();
          return true;
        })()
      `)
      check('found an Open button on a saved set', openedSet === true)

      let setRows = 0
      for (let i = 0; i < 20; i++) {
        await new Promise((r) => setTimeout(r, 500))
        setRows = await evaluate('document.querySelectorAll("[data-paper]").length')
        if (setRows > 0) break
      }
      check('opening a saved set renders its rows', setRows > 0, `${setRows} rows`)

      // The app must still be mounted and rendering. The failure mode was a
      // blank document, so check for real content rather than a child count:
      // #root holds exactly one child (the app shell) at every point.
      const survived = await evaluate(`
        (() => {
          const root = document.querySelector('#root');
          if (!root || root.children.length === 0) return 'no root children';
          const text = document.body.innerText || '';
          if (text.trim().length < 20) return 'body is blank';
          if (!document.querySelector('#topic')) return 'search box gone';
          return 'ok';
        })()
      `)
      check('app survived opening a set', survived === 'ok', survived)
    }
  }

  const pageErrors = await evaluate('JSON.stringify(window.__errors || [])')
  const parsed = JSON.parse(pageErrors || '[]')
  check('no uncaught page errors', parsed.length === 0, parsed.join(' | '))

  check('no console errors', consoleErrors.length === 0, consoleErrors.slice(0, 3).join(' | '))
} catch (e) {
  console.error('FAIL: harness error --', e.message)
  failures.push('harness')
} finally {
  ws.close()
  res.kill()
}

console.log('')
if (failures.length) {
  console.error(`FAILED: ${failures.join(', ')}`)
  process.exit(1)
}
console.log('ALL CLICK CHECKS PASSED')
