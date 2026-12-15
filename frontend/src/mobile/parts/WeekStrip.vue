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
const reduced = ref(false)
const spring = useEdgeSpring(edges, reduced)
const settled = spring.settled
const days = computed(() => weekDates(props.date, props.weekStartsOn))
const index = computed(() => Math.max(0, days.value.indexOf(props.date)))
const away = computed(() => props.date !== props.today)
const names = ['日', '一', '二', '三', '四', '五', '六']

function measure() {
  const root = track.value
  if (!root) return
  const cell = root.querySelectorAll<HTMLElement>('.m-week__cell')[index.value]
  if (!cell) return
  const box = root.getBoundingClientRect()
  const item = cell.getBoundingClientRect()
  edges.value = { left: item.left - box.left, right: item.right - box.left }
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
  : { left: `${spring.left.value}px`, width: `${Math.max(0, spring.right.value - spring.left.value)}px` })
</script>

<template>
  <div class="m-week">
    <div class="m-week__meta">
      <span>{{ Number(date.slice(5, 7)) }}月</span>
      <button class="m-week__back" type="button" :hidden="!away" @click="emit('select', today)">回到今天</button>
    </div>
    <div ref="track" class="m-week__track">
      <div class="m-week__pill" :class="{ 'is-away': away, 'is-live': !settled }" :style="pillStyle" />
      <button
        v-for="day in days"
        :key="day"
        class="m-week__cell"
        :class="{ 'is-on': day === date, 'is-away': away && day === date, 'is-today': day === today }"
        type="button"
        :aria-pressed="day === date"
        @click="emit('select', day)"
      >
        <small>{{ names[getWeekday(day)] }}</small>
        <span>{{ Number(day.slice(-2)) }}</span>
        <i class="m-week__dot" />
      </button>
    </div>
  </div>
</template>
