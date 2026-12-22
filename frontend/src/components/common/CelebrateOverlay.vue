<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { showCelebrate } from '@/stores/localPrefs'
import { CELEBRATE_PIECES, nextCelebrateLevel } from '@/utils/celebrate'

/**
 * 全完成小庆祝：只在从未全完补到全完那一下飘；播放期间防抖不重飘，
 * 播完解锁，取消一个再补满可以再来；设置里「全完成庆祝」可关。
 */
interface Piece { left: number; color: string; sway: number; spin: number; fall: number; delay: number; round: boolean }
const pieces = ref<Piece[]>([])
const showing = ref(false)
let playing = false
let timer: number | undefined
let triggerCount = 0
let lastTriggerAt = 0
const level = ref(1)

function celebrate(wasAll: boolean, nowAll: boolean) {
  if (playing || wasAll || !nowAll || !showCelebrate.value) return
  const colors = ['var(--color-primary)', 'var(--color-amber)', '#5b8def', '#e56b8c', '#39b5a8']
  const next = nextCelebrateLevel(triggerCount, lastTriggerAt, Date.now())
  triggerCount = next.count; lastTriggerAt = next.lastAt; level.value = next.level
  pieces.value = Array.from({ length: CELEBRATE_PIECES[next.level - 1] }, (_, i) => ({
    left: Math.round(Math.random() * 96) + 2,
    color: colors[i % colors.length],
    sway: Math.round(Math.random() * 90 - 45),
    spin: Math.round(360 + Math.random() * 540),
    fall: 1.9 + Math.random() * 0.9,
    delay: Math.random() * 0.45,
    round: i % 3 === 0,
  }))
  showing.value = false
  requestAnimationFrame(() => { showing.value = true })
  playing = true
  window.clearTimeout(timer)
  timer = window.setTimeout(() => {
    showing.value = false
    pieces.value = []
    playing = false
  }, next.level >= 5 ? 4500 : 3000)
}

/* 切换路由就归零：没在玩彩带、只是换页的人不该被累计「说教」。 */
function reset() { triggerCount = 0; lastTriggerAt = 0; level.value = 1 }
onBeforeUnmount(() => window.clearTimeout(timer))
defineExpose({ celebrate, reset })
</script>

<template>
  <div v-if="pieces.length" class="celebrate" :class="{ show: showing, full: level >= 5 }" aria-hidden="true">
    <span v-for="(piece, index) in pieces" :key="index" class="confetti"
      :style="{
        left: `${piece.left}%`, background: piece.color,
        '--sway': `${piece.sway}px`, '--spin': `${piece.spin}deg`,
        '--fall': `${piece.fall.toFixed(2)}s`, '--delay': `${piece.delay.toFixed(2)}s`,
        ...(piece.round ? { borderRadius: '50%', width: '9px', height: '9px' } : {}),
      }" />
    <div class="celebrate-card" role="status">{{ level >= 5 ? '不是哥们还玩上了？' : '今日打卡全部完成，辛苦啦' }}</div>
  </div>
</template>

<style scoped>
.celebrate { position: fixed; inset: 0; pointer-events: none; z-index: 1200; overflow: hidden; }
.celebrate .confetti {
  position: absolute; top: -14px; width: 8px; height: 13px; border-radius: 2px; opacity: 0;
}
.celebrate.show .confetti {
  animation: confetti-fall var(--fall, 2.2s) cubic-bezier(.25, .6, .45, 1) var(--delay, 0s) forwards;
}
@keyframes confetti-fall {
  0% { opacity: 0; transform: translate(0, -10px) rotate(0); }
  12% { opacity: 1; }
  100% { opacity: .9; transform: translate(var(--sway, 0), 112vh) rotate(var(--spin, 540deg)); }
}
.celebrate.full .confetti { width: 11px; height: 17px; }
.celebrate.full .celebrate-card { top: 42%; font-size: 22px; padding: 16px 28px; }
.celebrate-card {
  position: absolute; left: 50%; top: 86px; transform: translateX(-50%);
  background: var(--color-surface); border: 1px solid var(--color-primary-border);
  color: var(--color-primary-deep); font-weight: 700; padding: 11px 20px;
  border-radius: 999px; box-shadow: 0 16px 36px -14px rgba(0, 0, 0, .35); white-space: nowrap;
}
@media (prefers-reduced-motion: reduce) {
  .celebrate.show .confetti { animation: none !important; opacity: .85; top: 64px; }
}
</style>
