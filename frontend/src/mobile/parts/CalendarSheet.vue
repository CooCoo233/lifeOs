<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import { addMonths, getMonthDays, getWeekday, parseDateString } from '@/utils/date'
import type { DateString } from '@/types'

const props = defineProps<{ value?: string; today: DateString }>()
const emit = defineEmits<{ close: []; pick: [value: string] }>()
const cursor = ref<DateString>(props.value && /^\d{4}-\d{2}-\d{2}$/.test(props.value) ? props.value : props.today)
watch(() => props.value, (value) => { if (value) cursor.value = value })
const days = computed(() => getMonthDays(parseDateString(cursor.value).getUTCFullYear(), parseDateString(cursor.value).getUTCMonth()))
const blanks = computed(() => getWeekday(days.value[0]))
const label = computed(() => `${cursor.value.slice(0, 4)}年${Number(cursor.value.slice(5, 7))}月`)
</script>

<template>
  <BottomSheet title="选择日期" stacked @close="emit('close')">
    <div class="m-cal__nav">
      <button class="m-icon-btn" type="button" aria-label="上个月" @click="cursor = addMonths(cursor, -1)">‹</button>
      <strong>{{ label }}</strong>
      <button class="m-icon-btn" type="button" aria-label="下个月" @click="cursor = addMonths(cursor, 1)">›</button>
    </div>
    <div class="m-cal__grid" aria-label="月历">
      <span v-for="name in ['日', '一', '二', '三', '四', '五', '六']" :key="name" class="m-kicker" style="text-align:center">{{ name }}</span>
      <span v-for="index in blanks" :key="`b${index}`" />
      <button
        v-for="day in days"
        :key="day"
        class="m-cal__day"
        :class="{ 'is-on': day === value, 'is-today': day === today }"
        type="button"
        @click="emit('pick', day)"
      >{{ Number(day.slice(-2)) }}</button>
    </div>
  </BottomSheet>
</template>
