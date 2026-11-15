import { randomBytes } from 'node:crypto'
import { existsSync, mkdirSync, mkdtempSync, realpathSync } from 'node:fs'
import { join } from 'node:path'
import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const frontend = realpathSync(fileURLToPath(new URL('../../../', import.meta.url)))
const cli = join(frontend, 'node_modules', '@playwright', 'test', 'cli.js')
if (!existsSync(cli)) {
  console.error('Playwright Test is not installed. See frontend/docs/E2E_TESTING.md.')
  process.exit(1)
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

const child = spawn(process.execPath, [cli, 'test', ...args.filter((arg) => arg !== '--candidates')], {
  cwd: frontend,
  stdio: 'inherit',
  env: {
    ...process.env,
    LIFEOS_E2E_RUN_DIR: run,
    LIFEOS_E2E_PASSWORD: randomBytes(24).toString('hex'),
    LIFEOS_E2E_SECRET: randomBytes(32).toString('hex'),
    LIFEOS_E2E_CANDIDATES: args.includes('--candidates') ? '1' : '0',
  },
})

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.once(signal, () => child.kill(signal))
}
child.once('error', (error) => {
  console.error(error.message)
  process.exitCode = 1
})
child.once('exit', (code) => { process.exitCode = code ?? 1 })
