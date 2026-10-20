/**
 * Strip a UTF-8 BOM from the files Vite and PostCSS read.
 *
 * PowerShell's Set-Content -Encoding UTF8 writes EF BB BF. Node then fails to
 * parse package.json as JSON ("Unexpected token '\uFEFF'") and PostCSS refuses
 * to load the config, so `vite build` dies before compiling anything.
 *
 *   node scripts/check-encodings.mjs          report
 *   node scripts/check-encodings.mjs --fix    report and strip
 */

import { readFileSync, writeFileSync, readdirSync, statSync } from 'node:fs'
import path from 'node:path'

const ROOT = path.resolve(import.meta.dirname, '..')
const FIX = process.argv.includes('--fix')
const SKIP = new Set(['node_modules', 'dist', '.git', '.vite'])

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    if (SKIP.has(name)) continue
    const full = path.join(dir, name)
    if (statSync(full).isDirectory()) walk(full, out)
    else if (/\.(json|js|mjs|css|jsx|html)$/.test(name)) out.push(full)
  }
  return out
}

const files = walk(ROOT)
const offenders = []

for (const file of files) {
  const buf = readFileSync(file)
  const hasBom = buf[0] === 0xef && buf[1] === 0xbb && buf[2] === 0xbf
  if (!hasBom) continue
  offenders.push(file)
  if (FIX) {
    writeFileSync(file, buf.subarray(3))
    console.log('  stripped  ' + path.relative(ROOT, file))
  } else {
    console.log('  BOM found  ' + path.relative(ROOT, file))
  }
}

console.log('')
if (offenders.length === 0) {
  console.log(`OK  ${files.length} files checked, no byte-order marks.`)
  process.exit(0)
}

if (!FIX) {
  console.error(`${offenders.length} file(s) start with a BOM. That breaks vite build.`)
  console.error('Run:  node scripts/check-encodings.mjs --fix')
  process.exit(1)
}

console.log(`Fixed ${offenders.length} file(s).`)
