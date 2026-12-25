import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
const read = (p) => readFile(new URL(p, import.meta.url), 'utf8')
const [router, layout] = await Promise.all([
  read('../src/router/index.ts'),
  read('../src/layouts/AppLayout.vue'),
])

test('chunk 加载失败自动刷新一次，sessionStorage 防循环', () => {
  assert.match(router, /router\.onError/)
  assert.match(router, /Failed to fetch dynamically imported module/)
  assert.match(router, /ChunkLoadError/)
  assert.match(router, /sessionStorage/)
  assert.match(router, /30_000/)
  assert.match(router, /window\.location\.assign\(to\.fullPath\)/)
})

test('RouterView Suspense 加载兜底，不空白', () => {
  assert.match(layout, /<RouterView v-slot="\{ Component \}">/)
  assert.match(layout, /<Suspense>/)
  assert.match(layout, /#fallback/)
  assert.match(layout, /正在打开…/)
  assert.match(layout, /prefers-reduced-motion/)
})
