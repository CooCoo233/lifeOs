<script lang="ts">
/* 模块级：线描只在第一次出现时画一遍，切页回来静态（此前写在 setup 里，每次挂载都重画） */
const seenScenes = new Set<string>()
</script>
<script setup lang="ts">
import { computed } from 'vue'
import { themeId } from '@/theme/desktopTheme'

/* 小克空状态小景：只接收 state 与尺寸，主题跟全局。
 * 线描首次出现画一遍（模块级 seenScenes，切页回来静态）；
 * replay 变化（刚打完最后一个勾）强制重播。 */
const props = withDefaults(defineProps<{
  state: 'empty' | 'done' | 'rest' | 'progress'
  size: number
  replay?: number
  /* 横幅版：左小景右一句话，用于休息区内（今天还有应做习惯时文案另给） */
  banner?: boolean
  heading?: string
  text?: string
  /* title=总览标题行右侧固定 112x47；strip=习惯页固定 88 横条；full=旧大图 */
  variant?: 'full' | 'title' | 'strip'
  /* seenScenes key 带日期，跨天重画 */
  date?: string
}>(), { replay: 0, banner: false, heading: '', text: '', variant: 'full', date: '' })
defineEmits<{ create: [] }>()

const animate = computed(() => {
  const key = props.date + ':' + themeId.value + ':' + props.state
  if (props.replay > 0) return true
  if (seenScenes.has(key)) return false
  seenScenes.add(key)
  return true
})
const L = (d: string, x = '') => `<path class="d ${x}" pathLength="1" d="${d}"/>`
const scene: Record<string, Record<string, string>> = {
fresh:{empty:L('M40 122Q180 112 320 122')+L('M158 117q22-22 44 0')+'<circle class="s float" cx="180" cy="88" r="5"/>',
 done:L('M40 122Q180 112 320 122')+`<g class="sway">${L('M180 117C176 96 184 78 180 58')}${L('M180 100q-30 2-34-22q28-2 34 22M181 88q28 0 32-24q-28 0-32 24','f')}<g class="pop">${[0,72,144,216,288].map(a=>`<ellipse class="f" cx="180" cy="38" rx="8" ry="13" transform="rotate(${a} 180 52)"/>`).join('')}<circle class="s" cx="180" cy="52" r="6"/></g></g>`,
 rest:L('M40 122Q180 112 320 122')+L('M180 117q-2-20 4-32')+L('M184 86q-28-4-40 14q24 10 40-14M184 86q26 0 34 20q-24 6-34-20','f')+'<path class="float" d="M222 62h12l-12 12h12M244 42h9l-9 9h9"/>'},
night:{empty:L('M40 118H140V104l40-18 40 18v14H320')+'<rect class="s" x="173" y="102" width="14" height="14"/>'+L('M262 30a20 20 0 1 0 22 30a24 24 0 0 1-22-30z'),
 done:L('M40 118H320')+L('M164 118q-4-36 16-40l-2-18 12 11h10l12-11-2 18q18 8 12 40z','f')+L('M214 116q34 4 30-30')+'<path d="M184 86h.1M204 86h.1" stroke-width="5"/><path class="s pop" d="M276 28q3 15 18 18q-15 3-18 18q-3-15-18-18q15-3 18-18z"/>',
 rest:L('M40 118H320')+L('M132 118c0-44 88-46 92-6q2 6-8 6z','f')+L('M196 92l4-14 10 10 12-6-1 17')+L('M200 100q6 4 12 0M138 118q30 8 66-4')+'<path class="float" d="M238 66h12l-12 12h12M262 44h9l-9 9h9"/>'},
warm:{empty:L('M40 122Q120 96 200 116T320 108')+'<g class="float">'+L('M168 58q28-18 40 4q-24 14-40-4zM168 58l-14-6')+'</g>',
 done:L('M40 122Q120 96 200 116T320 108')+'<g class="float">'+L('M112 72q14-20 28 0q14-20 28 0')+L('M176 50q11-16 22 0q11-16 22 0')+L('M232 30q8-12 16 0q8-12 16 0')+'</g><circle class="s pop" cx="82" cy="52" r="14"/>',
 rest:L('M40 122Q180 112 320 122')+L('M150 96c4 22 56 22 62-4q-18 8-30 0q-16-10-32 4z','f')+L('M204 90q22-8 10-30q-2-14 12-12l12 6')+L('M172 112v8M192 112v8')},
sea:{empty:L('M40 104q20-10 40 0t40 0t40 0t40 0t40 0t40 0t40 0')+'<g class="float"><circle cx="170" cy="76" r="5"/><circle cx="186" cy="56" r="8"/></g>',
 done:L('M40 112q20-10 40 0t40 0t40 0t40 0t40 0t40 0t40 0')+'<g class="float">'+L('M140 70q34-44 76-6l24-18v42l-24-14q-38 36-76-4z','f')+'<circle class="s" cx="160" cy="66" r="4"/></g><g class="pop"><circle cx="118" cy="50" r="6"/><circle cx="104" cy="30" r="9"/></g>',
 rest:L('M40 62q20-10 40 0t40 0t40 0t40 0t40 0t40 0t40 0')+L('M154 102q24-28 54-6l18-12v30l-18-10q-28 22-54-2z','f')+L('M168 98q6 4 12 0')+'<g class="float"><circle cx="140" cy="88" r="4"/><circle cx="128" cy="76" r="5"/></g>'}}
scene.fresh.progress =L('M40 122Q180 112 320 122')+L('M180 117C176 100 184 86 180 70')+L('M180 102q-28 2-32-20q26-2 32 20')+L('M180 70q-12-12 0-28q12 16 0 28','f');
scene.night.progress =L('M40 118H320')+L('M164 118q-4-36 16-40l-2-18 12 11h10l12-11-2 18q18 8 12 40z','f')+L('M262 30a20 20 0 1 0 22 30a24 24 0 0 1-22-30z');
scene.warm.progress =L('M40 122Q120 96 200 116T320 108')+'<g class="float">'+L('M112 72q14-20 28 0q14-20 28 0')+L('M176 50q11-16 22 0q11-16 22 0')+'</g>';
scene.sea.progress =L('M40 104q20-10 40 0t40 0t40 0t40 0t40 0t40 0t40 0')+L('M150 100q6-36 40-40q16 12 10 40','f')+'<path d="M172 78h.1" stroke-width="5"/>';
const copy = {
  empty: ['从第一件小事开始', '建一个想坚持的习惯，这里会慢慢热闹起来。'],
  done: ['今天的都做完了', '剩下的时间，是你自己的。'],
  rest: ['今天是休息日', '没有要打卡的习惯，歇一歇也很好。'],
  progress: ['还差一点，慢慢来', '快到了，一件一件来。'],
} as const
const svg = computed(() => scene[themeId.value][props.state])
</script>

<template>
  <div class="habit-scene" :class="{ 'habit-scene--banner': state === 'done' || banner, 'habit-scene--animate': animate,
    'habit-scene--title': variant === 'title', 'habit-scene--strip': variant === 'strip' }"
    :data-testid="`habit-scene-${state}`">
    <!-- eslint-disable-next-line vue/no-v-html -- 静态线描字符串，无用户输入 -->
    <svg viewBox="0 0 360 150" aria-hidden="true" :style="{ width: size + 'px' }" v-html="svg" />
    <div class="habit-scene__text">
      <h3>{{ heading || copy[state][0] }}</h3>
      <p>{{ text || copy[state][1] }}</p>
      <button v-if="state === 'empty'" type="button" class="habit-scene__go" @click="$emit('create')">新建习惯</button>
    </div>
  </div>
</template>

<style scoped>
.habit-scene { display: grid; justify-items: center; text-align: center; padding: 12px 8px; }
.habit-scene svg {
  max-width: 100%; height: auto; fill: none; stroke: var(--color-primary);
  stroke-width: 2.5; stroke-linecap: round; stroke-linejoin: round;
  background: radial-gradient(closest-side, var(--color-primary-soft), transparent);
}
.habit-scene :deep(.f) { fill: var(--color-primary-soft); }
.habit-scene :deep(.s) { fill: var(--color-amber); stroke: none; }
.habit-scene__text h3 {
  margin: 8px 0 0; font: 700 20px/1.5 Georgia, 'Songti SC', 'STSong', serif; color: var(--color-text);
}
.habit-scene__text p { margin: 0 0 12px; font-size: 14px; color: var(--color-text-secondary); }
.habit-scene__go {
  border: 0; border-radius: 10px; padding: 8px 24px; font-size: 14px; cursor: pointer;
  background: var(--color-primary); color: var(--color-on-primary);
}
/* 全做完横幅：左小景右一句话，不套卡片、不收列表 */
.habit-scene--banner {
  display: flex; align-items: center; gap: 16px; text-align: left; padding: 4px 8px;
}
.habit-scene--banner svg { flex: none; }
.habit-scene--banner .habit-scene__text h3 { margin-top: 0; }
.habit-scene--banner .habit-scene__text p { margin-bottom: 0; }
.habit-scene--animate :deep(.d) { stroke-dasharray: 1 2; animation: habit-scene-draw 1.2s ease-out backwards; }
.habit-scene--animate :deep(.pop) { transform-box: fill-box; transform-origin: center; animation: habit-scene-pop .5s 1s backwards; }
.habit-scene :deep(.sway) { transform-box: fill-box; transform-origin: 50% 100%; animation: habit-scene-sway 4s ease-in-out infinite; }
.habit-scene :deep(.float) { animation: habit-scene-float 4s ease-in-out infinite; }
@keyframes habit-scene-draw { 0% { stroke-dashoffset: 1; opacity: 0; } 1% { opacity: 1; } }
@keyframes habit-scene-pop { from { opacity: 0; transform: scale(0); } }
@keyframes habit-scene-sway { 50% { transform: rotate(4deg); } }
@keyframes habit-scene-float { 50% { transform: translateY(-5px); } }
/* 总览标题行右侧：固定 112x47，状态切换不增减高度，线宽 6（缩小后约 1.9px） */
.habit-scene--title { display: flex; align-items: center; gap: 10px; height: 47px; padding: 0; text-align: right; }
.habit-scene--title svg { width: 112px !important; height: 47px; flex: none; stroke-width: 6; }
.habit-scene--title .habit-scene__text h3 { margin: 0; font-size: 13px; white-space: nowrap; }
.habit-scene--title .habit-scene__text p { display: none; }
.habit-scene--title .habit-scene__go { display: none; }
/* 习惯页固定横条：88px，左小景右一句话 */
.habit-scene--strip { display: flex; align-items: center; gap: 18px; height: 88px; padding: 0 8px; text-align: left; overflow: hidden; }
.habit-scene--strip svg { height: 88px; width: auto; flex: none; }
.habit-scene--strip .habit-scene__text h3 { margin: 0; }
.habit-scene--strip .habit-scene__text p { margin: 0; }
@media (max-width: 640px) {
  .habit-scene--banner svg { width: 80px !important; }
}
@media (prefers-reduced-motion: reduce) {
  .habit-scene :deep(*) { animation: none !important; }
}
</style>
