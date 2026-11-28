import { randomBytes } from 'node:crypto'
import { existsSync, mkdirSync, mkdtempSync, readdirSync, realpathSync, rmSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const frontend = realpathSync(fileURLToPath(new URL('../../../', import.meta.url)))
const cli = join(frontend, 'node_modules', '@playwright', 'test', 'cli.js')
if (!existsSync(cli)) {
  console.error('Playwright Test is not installed. See frontend/docs/E2E_TESTING.md.')
  process.exit(1)
}
if (readdirSync(frontend).some((name) => /^\.env(?:$|\.)/.test(name) && name !== '.env.example')) {
  throw new Error('The E2E runner requires an isolated Vite environment.')
}

const args = process.argv.slice(2)
if (args.some((arg) => /^(--(?:config|workers|output|update-snapshots)(?:=|$)|-[cju])/.test(arg))) {
  console.error('The LifeOS runner manages the config, workers, outputs and baseline approval.')
  process.exit(1)
}
const root = join(frontend, '.e2e')
mkdirSync(root, { recursive: true })
if (realpathSync(root) !== root) throw new Error('The E2E directory must not be linked.')
const run = mkdtempSync(join(root, 'run-'))
console.log(`LifeOS E2E run: ${run.split(/[\\/]/).at(-1)}`)

const env = {
  ...process.env,
  DATABASE_URL: 'sqlite:///:memory:',
  PYTHON_DOTENV_DISABLED: '1',
  PYTHONUTF8: '1',
  PLAYWRIGHT_TRANSFORM_CACHE_DIR: join(run, 'playwright-cache'),
  VITE_LIFEOS_F3_MODE: 'legacy',
  VITE_LIFEOS_SNAPSHOT_API: 'v1',
  LIFEOS_E2E_RUN_DIR: run,
  LIFEOS_E2E_PASSWORD: randomBytes(24).toString('hex'),
  LIFEOS_E2E_SECRET: randomBytes(32).toString('hex'),
  LIFEOS_E2E_CANDIDATES: args.includes('--candidates') ? '1' : '0',
}
delete env.DASHSCOPE_API_KEY
const child = spawn(process.execPath, [cli, 'test', ...args.filter((arg) => arg !== '--candidates')], {
  cwd: frontend,
  stdio: 'inherit',
  env,
})

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.once(signal, () => child.kill(signal))
}
child.once('error', (error) => {
  console.error(error.message)
  process.exitCode = 1
})
child.once('close', (code) => {
  const status = code ?? 1
  process.exitCode = status
  if (status === 0 || !existsSync(run)) return
  try {
    const target = realpathSync(run)
    if (target !== run || realpathSync(root) !== root || dirname(target) !== root || !basename(target).startsWith('run-')) {
      throw new Error('Refusing to clean a directory outside the current E2E run.')
    }
    rmSync(target, { recursive: true, maxRetries: 5, retryDelay: 200 })
    console.log(`Removed temporary resources for ${basename(run)}`)
  } catch (error) {
    console.error('Could not clean this E2E run directory:', error)
  }
})
