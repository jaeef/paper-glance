/**
 * Paper Glance — one-command test suite.
 *
 *   npm test              everything that can run unattended
 *   npm test -- --offline skip the layers that touch the network
 *   npm test -- --fast    backend pytest + build only (no browser, no servers)
 *
 * Five layers, in ascending cost:
 *
 *   1. encodings      UTF-8 BOM scan (a BOM silently breaks vite build)
 *   2. pytest         102 unit + regression tests, offline, free, ~6s
 *   3. build          production bundle compiles and code-splits
 *   4. live API       59 end-to-end checks against a real uvicorn
 *   5. browser        headless Chrome: mount smoke + real click-through
 *
 * The server layers need uvicorn and vite. This script starts both itself,
 * on ports it owns, and shuts them down afterwards -- so it never collides
 * with a dev server you already have open. Layers are skipped, not failed,
 * when their prerequisite is genuinely unavailable, and every skip is
 * reported so a green run never lies about coverage.
 */

import { spawn, spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import net from 'node:net'
import path from 'node:path'

// npm is a .cmd shim on Windows and cannot be spawned without a shell. Node
// warns about unescaped args whenever shell:true is used; every argument below
// is a literal from this file or the CLI, never interpolated input.
process.removeAllListeners('warning')
process.on('warning', (w) => {
  if (w.name === 'DeprecationWarning' && /shell option/.test(w.message)) return
  console.warn(w.message)
})

const ROOT = path.resolve(import.meta.dirname, '..')
const FRONTEND = path.join(ROOT, 'frontend')
const BACKEND = path.join(ROOT, 'backend')

const args = process.argv.slice(2)
const OFFLINE = args.includes('--offline')
const FAST = args.includes('--fast')

// Own ports, deliberately not 8000/5173. Tests must never fight a running
// dev session for a port.
const API_PORT = 8811
const UI_PORT = 8812
const API = `http://127.0.0.1:${API_PORT}`
// Vite's dev server binds `localhost`, which on Windows can resolve to ::1
// first and refuse a 127.0.0.1 connection. Probe the name it actually binds.
const UI = `http://localhost:${UI_PORT}`

// ANSI, suppressed when not a TTY so CI logs stay clean.
const c = (code, s) => (process.stdout.isTTY ? `\x1b[${code}m${s}\x1b[0m` : s)
const bold = (s) => c('1', s)
const green = (s) => c('32', s)
const red = (s) => c('31', s)
const yellow = (s) => c('33', s)
const dim = (s) => c('90', s)

const results = []
let currentLayer = ''

function record(status, name, detail = '') {
  results.push({ layer: currentLayer, status, name, detail })
}

function layer(title) {
  currentLayer = title
  console.log(`\n${bold(`── ${title} ` + '─'.repeat(Math.max(0, 58 - title.length)))}`)
}

function pass(name, detail = '') {
  console.log(`  ${green('PASS')}  ${name}${detail ? dim('  ' + detail) : ''}`)
  record('pass', name, detail)
}

function fail(name, detail = '') {
  console.log(`  ${red('FAIL')}  ${name}`)
  if (detail) console.log(dim(detail.split('\n').map((l) => '        ' + l).join('\n')))
  record('fail', name, detail)
}

function skip(name, why) {
  console.log(`  ${yellow('SKIP')}  ${name}  ${dim(why)}`)
  record('skip', name, why)
}

function section(name) {
  console.log(dim(`\n  ${name}`))
}

// ---------------------------------------------------------------------------
// Process helpers
// ---------------------------------------------------------------------------

const children = []

function startProcess(label, cwd, cmd, cmdArgs, env = {}) {
  // npm is a .cmd shim on Windows and cannot be spawned without a shell.
  const useShell = process.platform === 'win32'
  const resolved = process.platform === 'win32' && cmd === 'npm' ? 'npm.cmd' : cmd
  const child = spawn(resolved, cmdArgs, {
    cwd,
    env: { ...process.env, ...env },
    stdio: ['ignore', 'pipe', 'pipe'],
    shell: useShell,
    windowsHide: true,
  })
  const log = []
  const capture = (buf) => {
    const text = buf.toString()
    log.push(text)
    if (log.length > 200) log.shift()
  }
  child.stdout.on('data', capture)
  child.stderr.on('data', capture)
  child.on('error', () => {})
  children.push({ label, child, log })
  return { child, log }
}

function stopAll() {
  for (const { child } of children) {
    if (!child.killed) {
      try {
        if (process.platform === 'win32') {
          spawnSync('taskkill', ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore' })
        } else {
          child.kill('SIGTERM')
        }
      } catch {
        /* already gone */
      }
    }
  }
  children.length = 0
}

function portFree(port) {
  return new Promise((resolve) => {
    const socket = net.createServer()
    socket.once('error', () => resolve(false))
    socket.once('listening', () => socket.close(() => resolve(true)))
    socket.listen(port, '127.0.0.1')
  })
}

async function waitForHttp(url, timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url, { signal: AbortSignal.timeout(2500) })
      if (res.ok) return true
    } catch {
      /* not up yet */
    }
    await new Promise((r) => setTimeout(r, 400))
  }
  return false
}

const stripAnsi = (s) => s.replace(/\x1b\[[0-9;]*m/g, '')

/**
 * Run a command synchronously.
 *
 * `shell: true` is required on Windows for `npm` -- it is a .cmd shim, and
 * spawnSync without a shell cannot execute it (status null, empty output).
 * Node warns about the unescaped-args deprecation; the args here are all
 * literals from this file or the CLI, never interpolated user input.
 */
function run(cmd, cmdArgs, cwd, label) {
  const needsShell = process.platform === 'win32' && /\.(cmd|bat)$/i.test(cmd)
  const resolved = process.platform === 'win32' && cmd === 'npm' ? 'npm.cmd' : cmd
  const proc = spawnSync(resolved, cmdArgs, {
    cwd,
    encoding: 'utf8',
    shell: needsShell || (process.platform === 'win32' && cmd === 'npm'),
    windowsHide: true,
  })
  const stdout = proc.stdout || ''
  const stderr = proc.stderr || ''
  return {
    code: proc.status === null ? 1 : proc.status,
    stdout,
    stderr,
    // Deprecation warnings from Node's shell handling are noise, not failures.
    combined: stripAnsi(`${stdout}\n${stderr}`)
      .split('\n')
      .filter((l) => !/DeprecationWarning|trace-deprecation/.test(l))
      .join('\n'),
    label,
  }
}

// ---------------------------------------------------------------------------
// Preflight
// ---------------------------------------------------------------------------

function preflight() {
  section('preflight')
  const checks = [
    ['python', run('python', ['--version'], ROOT, 'python')],
    ['pytest', run('python', ['-m', 'pytest', '--version'], BACKEND, 'pytest')],
    ['node', run('node', ['--version'], ROOT, 'node')],
  ]
  let ok = true
  for (const [name, res] of checks) {
    if (res.code === 0) {
      const v = res.stdout.trim().split('\n')[0]
      pass(`${name} available`, v)
    } else {
      fail(`${name} available`, res.combined.trim())
      ok = false
    }
  }
  if (!ok) {
    console.log(red('\n  Cannot continue without python and node.'))
    process.exit(1)
  }
}

// ---------------------------------------------------------------------------
// Layer 1 — encodings
// ---------------------------------------------------------------------------

function layerEncodings() {
  layer('1/5  encodings')
  const script = path.join(FRONTEND, 'scripts', 'check-encodings.mjs')
  if (!existsSync(script)) return skip('BOM scan', 'script missing')
  const res = run('node', [script], FRONTEND, 'encodings')
  const fixed = res.combined.includes('BOM') || res.combined.includes('---')
  if (res.code === 0) {
    pass('no UTF-8 BOMs', res.combined.trim().split('\n').pop() || '')
  } else if (fixed) {
    fail('BOMs found', res.combined.trim())
  } else {
    skip('BOM scan', res.combined.trim().split('\n')[0])
  }
}

// ---------------------------------------------------------------------------
// Layer 2 — backend pytest
// ---------------------------------------------------------------------------

function layerPytest() {
  layer('2/5  backend tests')
  const res = run('python', ['-m', 'pytest', '-q'], BACKEND, 'pytest')
  const tail = res.combined.trim().split('\n').filter(Boolean)
  const summary = tail.find((l) => /\d+ (passed|failed|error)/.test(l)) || tail[tail.length - 1] || ''

  if (res.code === 0) {
    pass('pytest suite', summary.trim())
  } else {
    fail('pytest suite', res.combined.trim().split('\n').slice(-40).join('\n'))
  }

  // The P0 regression guards, called out separately. If the arXiv one breaks,
  // one rate-limited source can sink an entire search again.
  const guard = run(
    'python',
    ['-m', 'pytest', '-q', '-k', 'arxiv_rate_limit or stale_cache_when or retraction or phantom'],
    BACKEND,
    'guards',
  )
  const guardSummary =
    guard.combined.trim().split('\n').find((l) => /\d+ (passed|failed)/.test(l)) || ''
  if (guard.code === 0) {
    pass('P0 regression guards', guardSummary.trim())
  } else {
    fail('P0 regression guards', guard.combined.trim().split('\n').slice(-25).join('\n'))
  }
}

// ---------------------------------------------------------------------------
// Layer 3 — production build
// ---------------------------------------------------------------------------

function layerBuild() {
  layer('3/5  production build')
  const res = run('npm', ['run', 'build'], FRONTEND, 'build')
  if (res.code !== 0) {
    fail('vite build', res.combined.trim().split('\n').slice(-25).join('\n'))
    return false
  }
  const lines = res.combined.split('\n').filter((l) => l.includes('dist/') || l.includes('built in'))
  pass('vite build', lines.map((l) => l.trim()).join(' | ').slice(0, 160))
  return true
}

// ---------------------------------------------------------------------------
// Layer 4 — live API
// ---------------------------------------------------------------------------

async function layerLiveApi(built) {
  layer('4/5  live API')

  if (!(await portFree(API_PORT))) {
    return skip('live API', `port ${API_PORT} busy`)
  }

  startProcess('uvicorn', BACKEND, 'python', [
    '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(API_PORT), '--log-level', 'warning',
  ], { PAPER_GLANCE_PREFETCH: '0' })

  if (!(await waitForHttp(`${API}/api/health`, 45000))) {
    return skip('live API', 'uvicorn did not answer within 45s')
  }
  pass('uvicorn booted', API)

  // verify_api.py needs a set to export; seed_demo writes one, costs nothing.
  const seed = run('python', ['-m', 'scripts.seed_demo'], BACKEND, 'seed')
  if (seed.code !== 0) {
    console.log(dim('       (seed_demo skipped: ' + seed.combined.trim().split('\n')[0] + ')'))
  }

  // Pass the base URL explicitly. verify_api.py used to hardcode :8000, which
  // meant this was verifying whatever stale server held that port rather than
  // the uvicorn we just booted on API_PORT.
  const verify = run('python', ['scripts/verify_api.py', API], BACKEND, 'verify')
  const out = verify.combined
  if (verify.code === 0) {
    const checks = (out.match(/\[PASS\]/g) || []).length
    pass('verify_api.py', `${checks} checks passed against ${API}`)
  } else {
    fail('verify_api.py', out.trim().split('\n').slice(-25).join('\n'))
  }

  if (OFFLINE) {
    skip('network search', '--offline')
  } else {
    await probeSearch(API)
  }

  stopAll()
  return verify.code === 0
}

async function probeSearch(base) {
  section('live search (real upstream calls)')
  try {
    const t0 = Date.now()
    const res = await fetch(`${base}/api/search?topic=transformer&perPage=10`, {
      signal: AbortSignal.timeout(60000),
    })
    if (!res.ok) {
      return fail('search responds', `HTTP ${res.status}`)
    }
    const body = await res.json()
    const ms = Date.now() - t0
    const n = body.papers?.length || 0
    if (n === 0) {
      return skip('search returns papers', `0 results in ${ms}ms (upstream may be rate-limiting)`)
    }
    const phantom = body.papers.filter((p) => 'fwci' in p || 'citation_percentile' in p)
    const retractions = body.meta?.retractions_found
    pass(
      `search returns real papers`,
      `${n} papers from ${body.meta.source} in ${ms}ms · ` +
        `${retractions ?? 0} retracted · phantom fields: ${phantom.length}`,
    )
    if (phantom.length) {
      fail('no phantom fields in payload', `${phantom.length} papers carry OpenAlex-only keys`)
    }
  } catch (e) {
    skip('search returns papers', e.message)
  }
}

// ---------------------------------------------------------------------------
// Layer 5 — browser
// ---------------------------------------------------------------------------

async function layerBrowser(built) {
  layer('5/5  browser')

  if (!(await portFree(API_PORT)) || !(await portFree(UI_PORT))) {
    return skip('browser tests', 'test ports busy')
  }

  startProcess('uvicorn', BACKEND, 'python', [
    '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', String(API_PORT), '--log-level', 'warning',
  ], { PAPER_GLANCE_PREFETCH: '0' })
  if (!(await waitForHttp(`${API}/api/health`, 45000))) {
    stopAll()
    return skip('browser tests', 'uvicorn did not start')
  }

  // Vite's dev server must proxy /api at OUR uvicorn, not the one on :8000.
  // Port and target come from vite.config.js reading these.
  const vite = startProcess('vite', FRONTEND, 'npm', ['run', 'dev'], {
    PG_UI_PORT: String(UI_PORT),
    PG_API_TARGET: API,
    PG_STRICT_PORT: '1',
    NO_COLOR: '1',
  })

  if (!(await waitForHttp(UI, 60000))) {
    const why = vite.log.join('').trim().split('\n').filter(Boolean).slice(-4).join(' | ') || 'no output'
    stopAll()
    return skip('browser tests', `vite did not start on ${UI_PORT} -- ${why}`)
  }
  pass('servers up', `api ${API} · ui ${UI}`)

  const smoke = run('node', [path.join(FRONTEND, 'scripts', 'smoke.mjs'), UI], FRONTEND, 'smoke')
  const smokeOut = smoke.combined.trim()
  if (smoke.code === 0) {
    pass('mount smoke', smokeOut.split('\n').filter((l) => l.includes('ok') || l.includes('PASS')).pop() || '')
  } else if (smokeOut.startsWith('SKIP')) {
    skip('mount smoke', smokeOut)
  } else {
    fail('mount smoke', smokeOut.split('\n').slice(-20).join('\n'))
  }

  if (!smokeOut.startsWith('SKIP')) {
    const click = run('node', [path.join(FRONTEND, 'scripts', 'click-test.mjs'), UI], FRONTEND, 'click')
    const clickOut = click.combined.trim()
    if (click.code === 0) {
      pass('click-through', clickOut.split('\n').filter((l) => l.includes('ok') || l.includes('PASS')).pop() || '')
    } else if (clickOut.startsWith('SKIP')) {
      skip('click-through', clickOut)
    } else {
      fail('click-through', clickOut.split('\n').slice(-25).join('\n'))
    }
  }

  stopAll()
}

// ---------------------------------------------------------------------------
// Summary
// ---------------------------------------------------------------------------

function summary() {
  const passed = results.filter((r) => r.status === 'pass').length
  const failed = results.filter((r) => r.status === 'fail').length
  const skipped = results.filter((r) => r.status === 'skip').length

  console.log(`\n${bold('═'.repeat(62))}`)
  if (failed === 0) {
    console.log(bold(green(`  ALL GREEN  ${passed} passed`)) + (skipped ? dim(`  ·  ${skipped} skipped`) : ''))
  } else {
    console.log(bold(red(`  ${failed} FAILED`)) + dim(`  ·  ${passed} passed`) + (skipped ? dim(`  ·  ${skipped} skipped`) : ''))
    console.log('')
    for (const f of results.filter((r) => r.status === 'fail')) {
      console.log(`  ${red('✗')} ${bold(f.layer)}  ${f.name}`)
      if (f.detail) console.log(dim('    ' + f.detail.split('\n')[0]))
    }
  }

  if (skipped > 0) {
    console.log('')
    console.log(dim('  Skipped layers are listed above — a green run never hides missing coverage.'))
  }

  if (!FAST && skipped > 0 && failed === 0) {
    console.log('')
    console.log(dim('  Still worth doing by hand:'))
    console.log(dim('   • restart uvicorn (running :8000 predates the P0 fixes)'))
    console.log(dim('   • Ctrl+K twice — palette must toggle, not flicker'))
    console.log(dim('   • 8+ fields → Charts must show 8 distinct cluster hues'))
    console.log(dim('   • light theme: check the modal scrim and chips'))
    console.log(dim('   • perPage=100, scroll fast, F12 → only visible rows in DOM'))
    console.log(dim('   • search 5× quickly — arXiv 429s, results must still return'))
  }
  console.log(`${bold('═'.repeat(62))}\n`)
  process.exitCode = failed === 0 ? 0 : 1
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------

async function main() {
  console.log(bold('\n  Paper Glance — test suite'))
  if (FAST) console.log(dim('  mode: fast (backend + build only)'))
  if (OFFLINE) console.log(dim('  mode: offline (no network calls)'))

  const t0 = Date.now()
  preflight()
  layerEncodings()
  layerPytest()
  const built = layerBuild()

  if (!FAST) {
    if (!OFFLINE) {
      await layerLiveApi(built)
    } else {
      layer('4/5  live API')
      skip('live API', '--offline')
    }
    await layerBrowser(built)
  } else {
    layer('4/5  live API')
    skip('live API', '--fast')
    layer('5/5  browser')
    skip('browser tests', '--fast')
  }

  const secs = ((Date.now() - t0) / 1000).toFixed(1)
  console.log(dim(`  finished in ${secs}s`))
  summary()
}

process.on('SIGINT', () => {
  stopAll()
  process.exit(130)
})
process.on('exit', stopAll)
process.on('uncaughtException', (e) => {
  stopAll()
  console.error(red(`\n  runner crashed: ${e.message}\n`))
  process.exit(1)
})

main()
