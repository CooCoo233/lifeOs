<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import { parseClock } from '@/mobile/logic'

const props = defineProps<{ value?: string }>()
const emit = defineEmits<{ close: []; pick: [value: string] }>()
const hour = ref(8)
const minute = ref(0)
watch(() => props.value, (value) => {
  const clock = value ? parseClock(value) : null
  if (!clock) return
  hour.value = Number(clock.slice(0, 2))
  minute.value = Number(clock.slice(3, 5)) - (Number(clock.slice(3, 5)) % 5)
}, { immediate: true })
const hours = Array.from({ length: 24 }, (_, index) => index)
const minutes = [0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55]
const display = computed(() => `${String(hour.value).padStart(2, '0')}:${String(minute.value).padStart(2, '0')}`)
function save() {
  emit('pick', display.value)
}
</script>

<template>
  <BottomSheet title="选择时间" stacked @close="emit('close')">
    <p class="picker-time-display" aria-live="polite">{{ display }}</p>
    <p class="picker-section-label">小时</p>
    <div class="time-grid">
      <button
        v-for="item in hours"
        :key="item"
        class="time-opt"
        :class="{ sel: item === hour }"
        type="button"
        :aria-pressed="item === hour"
        @click="hour = item"
      >{{ item }}</button>
    </div>
    <p class="picker-section-label">分钟 <small>每 5 分钟</small></p>
    <div class="time-grid">
      <button
        v-for="item in minutes"
        :key="item"
        class="time-opt"
        :class="{ sel: item === minute }"
        type="button"
        :aria-pressed="item === minute"
        @click="minute = item"
      >{{ String(item).padStart(2, '0') }}</button>
    </div>
    <template #footer>
      <button class="save" type="button" @click="save">使用这个时间</button>
    </template>
  </BottomSheet>
</template>

<style scoped>
/* 原型时间选择器：顶部大字当前时间，下面小时/分钟网格，选中格实色胶囊。 */
.picker-time-display {
  margin: 14px 0 2px;
  color: var(--primary-ink);
  font-size: 36px;
  font-weight: 800;
  line-height: 1.1;
  letter-spacing: 0.02em;
  text-align: center;
  font-variant-numeric: tabular-nums;
}
.picker-section-label {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin: 16px 2px 8px;
  color: var(--ink-2);
  font-size: 12.5px;
  font-weight: 700;
}
.picker-section-label small { font-weight: 500; color: var(--ink-3); }

.time-grid {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 6px;
}
.time-opt {
  min-height: 42px;
  border: 1.5px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
  color: var(--ink-2);
  font-size: 14px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}
.time-opt:active { background: var(--done); }
.time-opt.sel {
  border-color: var(--primary);
  background: var(--primary);
  color: var(--on-primary);
  font-weight: 700;
  box-shadow: var(--seg-shadow);
}
.time-opt:focus-visible {
  outline: none;
  border-color: var(--primary);
  box-shadow: 0 0 0 3px var(--primary-soft);
}

.save {
  width: 100%;
  min-height: 52px;
  padding: 14px;
  border-radius: 16px;
  background: var(--primary);
  color: var(--on-primary);
  font-size: 15.5px;
  font-weight: 700;
}
.save:active { transform: scale(0.99); }
.save:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px var(--primary-soft);
}

@media (prefers-reduced-motion: reduce) {
  .time-opt { transition: none; }
  .save:active { transform: none; }
}
</style>
