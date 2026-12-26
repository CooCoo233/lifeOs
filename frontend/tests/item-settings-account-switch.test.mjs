import assert from 'node:assert/strict'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../', import.meta.url))
const vite = await createServer({
  root, configFile: false, envFile: false,
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-item-settings-')),
  resolve: { alias: { '@': join(root, 'src') } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  appType: 'custom',
})
after(() => vite.close())
const m = await vite.ssrLoadModule('/src/stores/itemSettings.ts')
const { setApiSessionProvider } = await vite.ssrLoadModule('/src/utils/apiClient.ts')
setApiSessionProvider(() => ({ token: 'test', shouldRefresh: false,
  renew: async () => null, invalidate: () => {} }))

function setup(t) {
  const storage = new Map()
  const desc = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: (k) => storage.get(k) ?? null,
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  } })
  const calls = []
  const origFetch = globalThis.fetch
  t.after(() => {
    globalThis.fetch = origFetch
    if (desc) Object.defineProperty(globalThis, 'localStorage', desc)
    else delete globalThis.localStorage
    m.bindItemSettings(undefined)
  })
  return { storage, calls }
}
const json = (body) => Response.json(body)

test('hydrate: A 迟到响应不污染 B，切回 A 可重新加载', async (t) => {
  const { storage, calls } = setup(t)
  let release
  globalThis.fetch = (url, opts = {}) => {
    calls.push({ url: String(url), method: opts.method ?? 'GET' })
    return new Promise((resolve) => { release = () => resolve(json({
      persisted: true, expectation_kind: 'long', daily_target: 9, unit: '页',
      frequency: { type: 'weekly', count: 3 }, habit_type: 'continuous',
    })) })
  }
  m.bindItemSettings(101)
  const pending = m.hydrateItemSettings('habit', ['h-switch'])
  m.bindItemSettings(202)
  m.saveItemSettings('habit', 'h-switch', { unit: '杯', dailyTarget: 2 })
  const bBefore = storage.get('lifeos.web.item-settings.v1.202')
  release()
  await pending
  assert.equal(m.itemSettings('habit', 'h-switch').unit, '杯')
  assert.equal(storage.get('lifeos.web.item-settings.v1.202'), bBefore)
  assert.equal(calls.filter((c) => c.method === 'PUT').length, 0)
  // 切回 A：无错误 hydratedKeys 残留，能重新 hydrate
  m.bindItemSettings(101)
  globalThis.fetch = async (url, opts = {}) => {
    calls.push({ url: String(url), method: opts.method ?? 'GET' })
    return json({ persisted: true, expectation_kind: 'long', daily_target: 9, unit: '页',
      frequency: { type: 'weekly', count: 3 }, habit_type: 'continuous' })
  }
  await m.hydrateItemSettings('habit', ['h-switch'])
  assert.equal(m.itemSettings('habit', 'h-switch').unit, '页')
  assert.equal(m.itemSettings('habit', 'h-switch').expectMode, 'long')
})

test('hydrate persisted=false: 同账号补传，切号后不补传', async (t) => {
  const { calls } = setup(t)
  m.bindItemSettings(303)
  m.saveItemSettings('habit', 'h-local', { unit: '千米' })
  globalThis.fetch = async (url, opts = {}) => {
    calls.push({ url: String(url), method: opts.method ?? 'GET' })
    return json(opts.method === 'PUT' ? { ok: true } : { persisted: false })
  }
  await m.hydrateItemSettings('habit', ['h-local'])
  await new Promise((r) => setTimeout(r, 0))
  await new Promise((r) => setTimeout(r, 0))
  assert.equal(calls.filter((c) => c.method === 'PUT').length, 1)
})

test('persist/saveRecoMarker 带 expectedUserId：切号后丢弃，不写 B 不 PUT', async (t) => {
  const { storage, calls } = setup(t)
  globalThis.fetch = async (url, opts = {}) => {
    calls.push({ url: String(url), method: opts.method ?? 'GET' })
    return json({ ok: true })
  }
  m.bindItemSettings(404)
  const owner = 404
  m.bindItemSettings(505)
  m.saveItemSettings('habit', 'h-b', { unit: '杯' })
  const bBefore = storage.get('lifeos.web.item-settings.v1.505')
  m.persistItemSettings('habit', 'h-a', { unit: '页', dailyTarget: 8 }, owner)
  m.saveRecoMarker('goal', 'g-a', 'reco-a', owner)
  assert.equal(m.hasItemSettings('habit', 'h-a'), false)
  assert.equal(m.recoMarkerOf('goal', 'g-a'), undefined)
  assert.equal(storage.get('lifeos.web.item-settings.v1.505'), bBefore)
  assert.equal(calls.filter((c) => c.method === 'PUT').length, 0)
  // 同账号仍正常
  m.persistItemSettings('habit', 'h-b', { unit: '个' }, 505)
  assert.equal(m.itemSettings('habit', 'h-b').unit, '个')
  await new Promise((r) => setTimeout(r, 0))
  assert.equal(calls.filter((c) => c.method === 'PUT').length, 1)
})
