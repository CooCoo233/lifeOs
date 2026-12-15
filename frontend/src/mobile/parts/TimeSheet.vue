<script setup lang="ts">
import { ref, watch } from 'vue'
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
function save() {
  emit('pick', `${String(hour.value).padStart(2, '0')}:${String(minute.value).padStart(2, '0')}`)
}
</script>

<template>
  <BottomSheet title="选择时间" stacked @close="emit('close')">
    <p class="m-kicker">小时</p>
    <div class="m-time__grid">
      <button v-for="item in hours" :key="item" class="m-time__cell" :class="{ 'is-on': item === hour }" type="button" @click="hour = item">{{ item }}</button>
    </div>
    <p class="m-kicker">分钟</p>
    <div class="m-time__grid">
      <button v-for="item in minutes" :key="item" class="m-time__cell" :class="{ 'is-on': item === minute }" type="button" @click="minute = item">{{ String(item).padStart(2, '0') }}</button>
    </div>
    <template #footer>
      <button class="m-primary" type="button" style="width:100%" @click="save">使用这个时间</button>
    </template>
  </BottomSheet>
</template>
