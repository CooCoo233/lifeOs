<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref, watch } from 'vue'
import { useEdgeSpring } from '@/mobile/spring'
import { weekDates } from '@/mobile/logic'
import type { DateString, WeekStart } from '@/types'
import { getWeekday } from '@/utils/date'

const props = defineProps<{ date: DateString; today: DateString; weekStartsOn: WeekStart }>()
const emit = defineEmits<{ select: [date: DateString] }>()
const track = ref<HTMLElement>()
const edges = ref<{ left: number; right: number } | null>(null)
/* 胶囊的纵向位置/高度与每格中心（纯展示测量，弹簧仍只驱动左右两条边） */
const pillBox = ref<{ top: number; height: number } | null>(null)
const centers = ref<number[]>([])
const reduced = ref(false)
const spring = useEdgeSpring(edges, reduced)
const days = computed(() => weekDates(props.date, props.weekStartsOn))
const index = computed(() => Math.max(0, days.value.indexOf(props.date)))
const away = computed(() => props.date !== props.today)
const names = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

function measure() {
  const root = track.value
  if (!root) return
  const cells = root.querySelectorAll<HTMLElement>('.day')
  const cell = cells[index.value]
  if (!cell) return
  const box = root.getBoundingClientRect()
  const item = cell.getBoundingClientRect()
  centers.value = [...cells].map((el) => {
    const rect = el.getBoundingClientRect()
    return rect.left - box.left - root.clientLeft + rect.width / 2
  })
  pillBox.value = { top: item.top - box.top - root.clientTop, height: item.height }
  edges.value = { left: item.left - box.left - root.clientLeft, right: item.right - box.left - root.clientLeft }
}

let media: MediaQueryList | undefined
onMounted(() => {
  media = window.matchMedia('(prefers-reduced-motion: reduce)')
  const sync = () => { reduced.value = media?.matches === true }
  sync()
  media.addEventListener('change', sync)
  measure()
  const observer = new ResizeObserver(measure)
  if (track.value) observer.observe(track.value)
  onScopeDispose(() => {
    media?.removeEventListener('change', sync)
    observer.disconnect()
  })
})
watch(() => [props.date, props.weekStartsOn], () => requestAnimationFrame(measure))

const pillStyle = computed(() => spring.left.value === 0 && spring.right.value === 0 && !edges.value
  ? { opacity: 0 }
  : {
      left: `${spring.left.value}px`,
      width: `${Math.max(0, spring.right.value - spring.left.value)}px`,
      top: `${pillBox.value?.top ?? 0}px`,
      height: `${pillBox.value?.height ?? 0}px`,
    })
/* 胶囊流到哪一天，哪一天的文字就变白；流走后恢复深色 */
function onPill(dayIndex: number) {
  const center = centers.value[dayIndex]
  return center !== undefined && center >= spring.left.value && center <= spring.right.value
}
</script>

<template>
  <div>
    <div class="cal-head">
      <span class="month">{{ date.slice(0, 4) }} 年 {{ Number(date.slice(5, 7)) }} 月</span>
      <button class="today-btn" type="button" :hidden="!away" @click="emit('select', today)">回到今天</button>
    </div>
    <div ref="track" class="week" :class="{ away }" role="group" aria-label="选择日期">
      <span class="week-pill" :class="{ away }" :style="pillStyle" aria-hidden="true" />
      <button
        v-for="(day, dayIndex) in days"
        :key="day"
        class="day"
        :class="{ 'on-pill': onPill(dayIndex), 'is-today': day === today }"
        type="button"
        :aria-label="`${Number(day.slice(5, 7))}月${Number(day.slice(-2))}日 ${names[getWeekday(day)]}${day === today ? '，今天' : ''}`"
        :aria-pressed="day === date"
        @click="emit('select', day)"
      >
        <small class="wd">{{ names[getWeekday(day)] }}</small>
        <span class="dn">{{ Number(day.slice(-2)) }}</span>
        <i class="dot" />
      </button>
    </div>
  </div>
</template>

<style scoped>
/* 高度固定：「回到今天」出现/消失不许把日期条顶上顶下 */
.cal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 2px 4px 8px;
  height: 42px;
}
.cal-head .month { font-size: 12.5px; font-weight: 600; color: var(--ink-2); }
.cal-head .today-btn {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--primary);
  padding: 6px 4px;
  min-height: 32px;
}
/* 一周日期条：整行宽，7 天均分 */
.week {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 2px;
  position: relative;
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 20px;
  padding: 8px 6px;
  box-shadow: var(--shadow);
}
/* 选中日的绿色背景是独立胶囊层，切日期时由双弹簧驱动它果冻式流动 */
.week-pill {
  position: absolute;
  left: 0;
  top: 0;
  z-index: 0;
  border-radius: 14px;
  background: var(--primary);
  pointer-events: none;
  will-change: left, width;
  transition: background-color 0.48s ease;
}
/* 选的不是今天：胶囊变浅绿，表示「不在当下」；颜色随流动平滑过渡 */
.week-pill.away { background: var(--pill-away); }
/* 7 格尺寸、边距、行高完全一致，小圆点每格都预留位置（非今天透明），切换不跳 */
.day {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
  padding: 6px 0;
  border-radius: 14px;
  height: 58px;
  position: relative;
  z-index: 1;
}
.day .wd {
  font-size: 11px;
  line-height: 14px;
  color: var(--ink-3);
  font-weight: 500;
  transition: color 0.2s ease;
}
.day .dn {
  font-size: 16.5px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  line-height: 20px;
  transition: color 0.2s ease;
}
.day .dot {
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: transparent;
  transition: background 0.14s ease;
}
.day.is-today .dot { background: var(--primary); }
.day.is-today .dn { color: var(--primary-ink); }
/* 胶囊盖住的那一天文字变白，今天的圆点也跟着变白 */
.day.on-pill { color: var(--on-primary); }
.day.on-pill .wd { color: var(--on-primary-soft); }
.day.on-pill .dn { color: var(--on-primary); }
.day.on-pill .dot { background: transparent; }
.day.on-pill.is-today .dot { background: var(--on-primary); }
/* 浅绿胶囊上用深绿字，保证可读 */
.week.away .day.on-pill { color: var(--primary-ink); }
.week.away .day.on-pill .wd { color: var(--primary-ink); }
.week.away .day.on-pill .dn { color: var(--primary-ink); }
.week.away .day.on-pill.is-today .dot { background: var(--primary-ink); }

@media (prefers-reduced-motion: reduce) {
  .week-pill, .day .wd, .day .dn, .day .dot { transition: none; }
}
</style>
