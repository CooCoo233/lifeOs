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
