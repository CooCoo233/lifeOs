import assert from 'node:assert/strict'
import { mkdtemp, readFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { nextTick, ref, watch } from 'vue'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../', import.meta.url))
const vite = await createServer({
  root,
  configFile: false,
  envFile: false,
  cacheDir: await mkdtemp(join(tmpdir(), 'lifeos-draft-')),
  resolve: { alias: { '@': join(root, 'src') } },
  optimizeDeps: { noDiscovery: true, include: [] },
  server: { middlewareMode: true, hmr: false, ws: false, watch: null },
  appType: 'custom',
})
after(() => vite.close())

const store = new Map()
globalThis.localStorage = {
  getItem: (key) => store.get(key) ?? null,
  setItem: (key, value) => store.set(key, String(value)),
  removeItem: (key) => store.delete(key),
}
const draft = await vite.ssrLoadModule('/src/utils/localDraft.ts')
const baseline = { name: '跑步', target: 3, expectation: { expectMode: 'manual', skipDates: [] } }
const edited = { ...baseline, name: '晨跑' }

test('打开即关：与基线相同不存草稿，并清掉旧草稿', () => {
  store.clear()
  draft.saveDraft('u1:habit:edit:h1', edited)
  assert.equal(draft.syncScopedDraft('u1:habit:edit:h1', structuredClone(baseline), baseline, '2026-12-22'), false)
  assert.equal(store.size, 0)
})

test('初始化回填触发 watch 也不产生草稿，改一半才存、改回基线清掉', async () => {
  store.clear()
  const form = ref({ name: '', target: 1 })
  const base = { name: '跑步', target: 3 }
  watch(form, (v) => draft.syncScopedDraft('u1:habit:edit:h1', v, base, '2026-12-22'), { deep: true })
  form.value = { ...base } // 打开表单时的初始化回填
  await nextTick()
  assert.equal(store.size, 0)
  form.value = { ...base, name: '晨' } // 改一半关掉
  await nextTick()
  assert.deepEqual(draft.loadScopedDraft('u1:habit:edit:h1', base, '2026-12-22'), { ...base, name: '晨' })
  form.value = { ...base }
  await nextTick()
  assert.equal(store.size, 0)
})

test('草稿记录基线和日期：跨天或基线变化都丢弃并清除', () => {
  store.clear()
  assert.equal(draft.syncScopedDraft('u1:habit:edit:h1', edited, baseline, '2026-12-22'), true)
  const raw = JSON.parse([...store.values()][0])
  assert.deepEqual(raw.value, { baseline, date: '2026-12-22', value: edited })
  assert.equal(draft.loadScopedDraft('u1:habit:edit:h1', baseline, '2026-12-23'), undefined)
  assert.equal(store.size, 0)
  draft.syncScopedDraft('u1:habit:edit:h1', edited, baseline, '2026-12-22')
  assert.equal(draft.loadScopedDraft('u1:habit:edit:h1', { ...baseline, target: 5 }, '2026-12-22'), undefined)
  assert.equal(store.size, 0)
})

test('旧格式草稿（无基线/日期，可能含今日量）不恢复并清除', () => {
  store.clear()
  draft.saveDraft('u1:habit:edit:h1', { ...edited, todayVal: 3, todayTouched: true, mark: 'confirmed' })
  assert.equal(draft.loadScopedDraft('u1:habit:edit:h1', baseline, '2026-12-22'), undefined)
  assert.equal(store.size, 0)
})

test('换账号看不到：草稿键按用户隔离', () => {
  store.clear()
  draft.syncScopedDraft('u1:habit:create', edited, baseline, '2026-12-22')
  assert.equal(draft.loadScopedDraft('u2:habit:create', baseline, '2026-12-22'), undefined)
  assert.deepEqual(draft.loadScopedDraft('u1:habit:create', baseline, '2026-12-22'), edited)
})

test('习惯/计划表单：键带用户 ID，今日量与标记不进草稿快照', async () => {
  const habit = await readFile(join(root, 'src/components/habits/HabitFormCard.vue'), 'utf8')
  const plan = await readFile(join(root, 'src/components/plans/PlanFormCard.vue'), 'utf8')
  for (const source of [habit, plan]) {
    assert.match(source, /auth\.user\?\.id/)
    assert.match(source, /syncScopedDraft/)
    assert.match(source, /loadScopedDraft/)
  }
  const snapshotBody = habit.slice(habit.indexOf('function snapshot()'), habit.indexOf('function applySnapshot'))
  assert.equal(/todayVal|todayTouched|mark/.test(snapshotBody), false, snapshotBody)
})
