import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import { join } from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../', import.meta.url))

async function filesUnder(dir, found = []) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    if (entry.name === 'node_modules' || entry.name === 'dist') continue
    const path = join(dir, entry.name)
    if (entry.isDirectory()) await filesUnder(path, found)
    else if (/\.(vue|ts|js|mjs|css|json)$/.test(entry.name)) found.push(path)
  }
  return found
}

test('mobile sources do not point at frontend/src', async () => {
  const files = await filesUnder(join(root, 'src'))
  assert.ok(files.length > 0)
  for (const file of files) {
    const text = await readFile(file, 'utf8')
    assert.equal(text.includes('frontend/src'), false, file)
    assert.equal(text.includes('../frontend'), false, file)
  }
})

test('phone routes, theme attribute, and API base stay local to mobile', async () => {
  const router = await readFile(join(root, 'src/router/index.ts'), 'utf8')
  for (const name of ["'dashboard'", "'habits'", "'plans'", "'tasks'", "'me'", "'search'", "'appearance'", "'history'", "'settings'"]) {
    assert.equal(router.includes(name), true, name)
  }
  const theme = await readFile(join(root, 'src/mobile/theme.ts'), 'utf8')
  assert.match(theme, /lifeos\.mobile\.theme/)
  assert.match(theme, /data-lifeos-theme|fresh/)
  const shell = await readFile(join(root, 'src/mobile/MobileApp.vue'), 'utf8')
  assert.match(shell, /data-lifeos-theme/)
  const client = await readFile(join(root, 'src/utils/apiClient.ts'), 'utf8')
  assert.match(client, /VITE_LIFEOS_API_BASE/)
  assert.equal(client.includes('https://'), false)
  const styles = await readFile(join(root, 'src/assets/styles/index.css'), 'utf8')
  assert.match(styles, /mobile\.css/)
  assert.match(styles, /mobile-themes\.css/)
  assert.match(styles, /variables\.css/)
})

test('migrated logic module loads from the mobile project', async () => {
  const vite = await createServer({
    root,
    configFile: join(root, 'vite.config.ts'),
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    appType: 'custom',
  })
  try {
    const logic = await vite.ssrLoadModule('/src/mobile/logic.ts')
    assert.equal(logic.skyForHour(9).period, 'morning')
    assert.equal(logic.weekDates('2026-12-15', 1).length, 7)
    const routes = await vite.ssrLoadModule('/src/router/index.ts')
    const names = routes.router.getRoutes().map((route) => route.name).filter(Boolean)
    for (const name of ['login', 'dashboard', 'habits', 'plans', 'tasks', 'me', 'search', 'appearance', 'history', 'settings']) {
      assert.equal(names.includes(name), true, name)
    }
  } finally {
    await vite.close()
  }
})
