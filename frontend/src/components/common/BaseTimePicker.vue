<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue'
const props = defineProps<{ id?: string; label: string; disabled?: boolean; invalid?: boolean; describedBy?: string; placeholder?: string }>()
const model = defineModel<string>({ required: true })
const open = ref(false)
const root = ref<HTMLElement | null>(null)
const touched = ref(false)
const hintId = useId()
/* 99:99 这类完整但越界的输入：提示无效、原样保留，绝不夹到 23:59 或清空代改。 */
const invalidTime = computed(() => touched.value && Boolean(model.value)
  && !/^([01]\d|2[0-3]):[0-5]\d$/.test(model.value))
function onOutside(event: PointerEvent) {
  if (open.value && root.value && event.target instanceof Node && !root.value.contains(event.target)) open.value = false
}
watch(open, (value) => {
  if (value) document.addEventListener('pointerdown', onOutside, true)
  else document.removeEventListener('pointerdown', onOutside, true)
})
onBeforeUnmount(() => document.removeEventListener('pointerdown', onOutside, true))
function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && open.value) {
    event.stopPropagation()
    event.preventDefault()
    open.value = false
  }
}
const hours = Array.from({ length: 24 }, (_, i) => String(i).padStart(2, '0'))
const minutes = Array.from({ length: 12 }, (_, i) => String(i * 5).padStart(2, '0'))
const hour = computed(() => model.value.slice(0, 2))
const minute = computed(() => model.value.slice(3, 5))
function pickHour(h: string) { model.value = `${h}:${minute.value || '00'}` }
function pickMinute(m: string) { model.value = `${hour.value || '09'}:${m}`; open.value = false }
function onInput(e: Event) {
  const v = (e.target as HTMLInputElement).value.replace(/[^\d:]/g, '').slice(0, 5)
  model.value = v
}
function normalize() {
  touched.value = true
  const m = model.value.match(/^(\d{1,2}):?(\d{2})?$/)
  if (m && Number(m[1]) <= 23 && Number(m[2] ?? 0) <= 59) {
    model.value = `${String(Number(m[1])).padStart(2, '0')}:${String(Number(m[2] ?? 0)).padStart(2, '0')}`
    touched.value = false
  }
  /* 无效输入原样留着等用户改，invalidTime 负责提示。 */
}
</script>
<template>
  <span ref="root" class="base-time-picker" @keydown.capture="onKeydown">
    <label :for="id" class="base-time-picker__label">{{ label }}</label>
    <span class="base-time-picker__field" :class="{ 'is-invalid': invalid || invalidTime }">
      <input :id="id" :value="model" type="text" inputmode="numeric" placeholder="--:--" :disabled="disabled"
        :aria-invalid="invalid || invalidTime || undefined" :aria-describedby="invalidTime ? hintId : describedBy" aria-label="时间，时分"
        @input="onInput" @blur="normalize" @focus="open = true" @click="open = true">
      <button v-if="model && !disabled" type="button" class="clear" aria-label="清除时间" @click="model = ''">×</button>
      <button type="button" class="toggle" :disabled="disabled" aria-label="选择时间" :aria-expanded="open" @click="open = !open">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>
      </button>
    </span>
    <span v-if="invalidTime" :id="hintId" class="base-time-picker__hint" role="alert">时间无效，请按 24 小时制输入，如 09:30</span>
    <span v-if="open && !disabled" class="base-time-picker__panel" role="dialog" aria-label="选择时间">
      <span class="col"><b>时</b><span class="grid hours">
        <button v-for="h in hours" :key="h" type="button" :class="{ sel: hour === h }" @click="pickHour(h)">{{ h }}</button>
      </span></span>
      <span class="col"><b>分</b><span class="grid minutes">
        <button v-for="m in minutes" :key="m" type="button" :class="{ sel: minute === m }" @click="pickMinute(m)">{{ m }}</button>
      </span></span>
      <span class="panel-foot">
        <button type="button" @click="model = ''; open = false">不设时间</button>
        <button type="button" class="done" @click="normalize(); open = false">确定</button>
      </span>
    </span>
  </span>
</template>
<style scoped>
.base-time-picker { display: grid; gap: var(--space-1); position: relative; min-width: 0; }
.base-time-picker__label { color: var(--color-text-secondary); font-size: var(--font-size-sm); font-weight: 600; }
.base-time-picker__field { display: flex; align-items: center; height: var(--control-height, 40px); padding: 0 6px 0 12px; border: 1px solid var(--color-line); border-radius: var(--radius-md); background: var(--color-surface); }
.base-time-picker__field:focus-within { border-color: var(--color-primary); box-shadow: 0 0 0 3px rgba(var(--color-primary-rgb), .12); }
.base-time-picker__field.is-invalid { border-color: var(--color-danger); }
.base-time-picker__field input { flex: 1; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--color-text); font: inherit; font-variant-numeric: tabular-nums; }
.base-time-picker__hint { color: var(--color-danger-deep, var(--color-danger)); font-size: 12.5px; }
.clear, .toggle { border: 0; background: transparent; color: var(--color-text-muted); cursor: pointer; width: 30px; height: 30px; display: grid; place-items: center; border-radius: 8px; }
.toggle svg { width: 17px; height: 17px; }
.clear:hover, .toggle:hover { background: var(--color-primary-soft); color: var(--color-primary-deep); }
.base-time-picker__panel { position: absolute; z-index: 1200; top: calc(100% + 6px); left: 0; width: min(320px, 90vw); display: grid; grid-template-columns: 1fr 1fr; gap: 12px; padding: 14px; border: 1px solid var(--color-line); border-radius: 16px; background: var(--color-surface); box-shadow: 0 16px 40px rgba(0,0,0,.16); }
.col b { display: block; margin-bottom: 8px; color: var(--color-text-muted); font-size: 12px; text-align: center; }
.grid { display: grid; gap: 4px; max-height: 216px; overflow-y: auto; scrollbar-width: thin; }
.hours { grid-template-columns: repeat(4, 1fr); }
.minutes { grid-template-columns: repeat(3, 1fr); }
.grid button { min-height: 34px; border: 1px solid transparent; border-radius: 9px; background: transparent; color: var(--color-text); cursor: pointer; font-variant-numeric: tabular-nums; }
.grid button:hover { background: var(--color-primary-soft); }
.grid button.sel { background: var(--color-primary); color: var(--color-on-primary); font-weight: 700; }
.panel-foot { grid-column: 1 / -1; display: flex; justify-content: space-between; }
.panel-foot button { border: 0; background: transparent; color: var(--color-text-muted); cursor: pointer; padding: 6px 10px; border-radius: 8px; }
.panel-foot .done { color: var(--color-primary-deep); font-weight: 700; }
</style>
