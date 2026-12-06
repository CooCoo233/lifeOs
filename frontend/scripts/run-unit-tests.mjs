import { spawn } from 'node:child_process'
import { readdir } from 'node:fs/promises'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const frontendRoot = fileURLToPath(new URL('..', import.meta.url))
const testsDir = join(frontendRoot, 'tests')

const entries = await readdir(testsDir, { withFileTypes: true })
const files = entries
  .filter((entry) => entry.isFile() && entry.name.endsWith('.test.mjs') && !entry.name.startsWith('.'))
  .map((entry) => join('tests', entry.name))
  .sort()

if (files.length === 0) {
  console.error(`No unit tests found. Expected *.test.mjs files directly in ${testsDir}.`)
  process.exit(1)
}

const child = spawn(process.execPath, ['--test', ...files], {
  cwd: frontendRoot,
  stdio: 'inherit',
})

let settled = false
child.once('error', (error) => {
  if (settled) return
  settled = true
  console.error(error.message)
  process.exit(1)
})
child.once('exit', (code, signal) => {
  if (settled) return
  settled = true
  if (signal) {
    console.error(`Unit tests terminated by signal ${signal}.`)
    process.exit(1)
  }
  process.exit(code ?? 1)
})
