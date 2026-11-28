import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdirSync, mkdtempSync, realpathSync, readdirSync } from 'node:fs'
import { basename, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const frontend = realpathSync(fileURLToPath(new URL('../../../', import.meta.url)))
if (readdirSync(frontend).some((name) => /^\.env(?:$|\.)/.test(name) && name !== '.env.example')) {
  throw new Error('The current-schema runner requires an isolated Vite environment.')
}
const args = process.argv.slice(2)
if (args.some((arg) => arg !== '--list' && !/^[a-z0-9-]+\.spec\.ts$/.test(arg))) {
  throw new Error('Pass spec filenames and optionally --list.')
}
const mode = process.env.VITE_LIFEOS_F3_MODE || 'legacy'
if (!['legacy', 'read', 'core'].includes(mode)) throw new Error('Invalid F3 test mode.')
const root = join(frontend, '.e2e')
mkdirSync(root, { recursive: true })
if (realpathSync(root) !== root) throw new Error('Linked test directory.')
const directory = mkdtempSync(join(root, 'run-v14-'))
const env = {
  ...process.env,
  DATABASE_URL: 'sqlite:///:memory:',
  PYTHON_DOTENV_DISABLED: '1',
  PYTHONUTF8: '1',
  PLAYWRIGHT_TRANSFORM_CACHE_DIR: join(directory, 'playwright-cache'),
  LIFEOS_V14_DIRECTORY: directory,
  LIFEOS_V14_SECRET: randomBytes(32).toString('hex'),
  LIFEOS_V14_PASSWORD: randomBytes(24).toString('hex'),
  LIFEOS_V14_NOW: new Date().toISOString(),
  VITE_LIFEOS_F3_MODE: mode,
  VITE_LIFEOS_SNAPSHOT_API: 'v3',
}
delete env.DASHSCOPE_API_KEY
if (env.LIFEOS_F3_D1_DEFAULT === '1') delete env.VITE_LIFEOS_SNAPSHOT_API
console.log('LifeOS current-schema E2E run:', basename(directory))
const child = spawn(process.execPath, [
  'node_modules/@playwright/test/cli.js', 'test', '--config=playwright.v14.config.ts', ...args,
], { cwd: frontend, stdio: 'inherit', env })
for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => child.kill(signal))
child.on('error', (error) => { console.error(error.message); process.exitCode = 1 })
child.on('exit', (code) => { process.exitCode = code ?? 1 })
