import { randomBytes } from 'node:crypto'
import { existsSync, mkdirSync, mkdtempSync, realpathSync, readdirSync } from 'node:fs'
import { basename, join } from 'node:path'
import { spawn } from 'node:child_process'

const frontend = realpathSync('.')
if (!existsSync(join(frontend, 'playwright.b1d.config.ts'))) throw Error('Run from frontend')
if (readdirSync(frontend).some(name => /^\.env(?:$|\.)/.test(name) && name !== '.env.example')) {
  throw Error('Refusing to start when frontend has dotenv candidates')
}
const root = join(frontend, '.e2e')
mkdirSync(root, { recursive: true })
if (realpathSync(root) !== root) throw Error('Linked E2E root')
const dir = mkdtempSync(join(root, 'run-b1d-'))
const env = { ...process.env, PYTHON_DOTENV_DISABLED: '1', PYTHONUTF8: '1',
  DATABASE_URL: 'sqlite:///:memory:', LIFEOS_E2E_RUN_DIR: dir,
  LIFEOS_E2E_PASSWORD: randomBytes(24).toString('hex'),
  LIFEOS_E2E_SECRET: randomBytes(32).toString('hex') }
delete env.DASHSCOPE_API_KEY
const args = process.argv.slice(2)
if (!args.length || args.some(arg => !/^[a-z0-9-]+\.spec\.ts$/.test(arg))) throw Error('Pass spec filenames only')
console.log('B1-D run:', basename(dir))
const child = spawn(process.execPath, ['node_modules/@playwright/test/cli.js',
  'test', '--config=playwright.b1d.config.ts', ...args], { env, stdio: 'inherit' })
child.on('error', error => { console.error(error.message); process.exitCode = 1 })
for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => child.kill(signal))
child.on('exit', (code) => { process.exitCode = code ?? 1 })
