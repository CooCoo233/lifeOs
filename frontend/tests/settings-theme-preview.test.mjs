import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const view = read('../src/views/SettingsView.vue')
const base = read('../src/assets/styles/base.css')

test('主题外观入口平滑滚动而非猛跳', () => {
  assert.match(view, /@click\.prevent="goToTheme"/)
  assert.match(view, /scrollIntoView\(\{ behavior: reduced \? 'auto' : 'smooth'/)
  assert.match(view, /prefers-reduced-motion/)
})

test('到达后四主题依次播放悬浮预览', () => {
  assert.match(view, /previewIndex/)
  assert.match(view, /'theme-card--previewing': previewIndex === index/)
  assert.match(view, /setInterval|setTimeout/)
  for (const id of ['fresh', 'sea', 'night', 'warm']) {
    assert.match(base, new RegExp(`\\.theme-card\\[data-hover-theme='${id}'\\]\\.theme-card--previewing::after`))
  }
})

test('每张主题卡固定自身主题外观，不随当前主题变', () => {
  // 卡面底色/文字/边框/选中色都由卡自身主题令牌决定
  const own = {
    fresh: ['#f0f8f4', '#1c3041', '#147d4c'],
    night: ['#151d27', '#e9eff4', '#3fb97f'],
    warm: ['#f7f0e4', '#3d2c20', '#b0581e'],
    sea: ['#eef5f9', '#173247', '#1d74b8'],
  }
  for (const [id, colors] of Object.entries(own)) {
    const block = view.match(new RegExp(`\\.theme-card\\[data-hover-theme='${id}'\\] \\{([^}]*)\\}`))
    assert.ok(block, `${id} 卡缺少自身主题令牌块`)
    for (const c of colors) assert.ok(block[1].includes(c), `${id} 卡令牌缺 ${c}`)
  }
  // 选中标记保留：--sel 仍存在且文案带「当前」
  assert.match(view, /theme-card--sel/)
  assert.match(view, /' · 当前'/)
})
