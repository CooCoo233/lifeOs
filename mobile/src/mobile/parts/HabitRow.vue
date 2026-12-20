<script setup lang="ts">
import { computed } from 'vue'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import HabitGlyph from '@/mobile/parts/HabitGlyph.vue'
import { habitIcon } from '@/mobile/profile'
import { habitIconList } from '@/mobile/icons'
import { badgeFor } from '@/mobile/offline'
import { frequencyLabel } from '@/mobile/logic'
import type { RowExpect } from '@/mobile/actions'

/**
 * 习惯行（习惯页今日列表 / 休息灰卡 / 总览共用）：
 * 右侧勾只打卡，热区放大、铅笔让开；行上显示连续周期与本周期进度。
 */
const props = defineProps<{
  habit: { id: string; name: string; completed: boolean; streak: number; expect: RowExpect }
  date: string
  resting?: boolean
}>()
const emit = defineEmits<{ edit: []; tap: []; delete: [] }>()

const settings = computed(() => props.habit.expect.settings)
const freq = computed(() => props.habit.expect.freq)
const tint = computed(() => {
  const value = habitIconList.find((item) => item.id === habitIcon(props.habit.id))?.tint
  return value === 'green' ? undefined : value
})
const streakText = computed(() => {
  const cycles = freq.value?.streakCycles
  if (cycles === null || cycles === undefined) return `连续 ${props.habit.streak} 天`
  return `连续 ${cycles} ${freq.value?.streakUnit || '周期'}`
})
const freqText = computed(() => (freq.value ? frequencyLabel(freq.value, settings.value.frequency) : ''))
const progressText = computed(() => {
  if (settings.value.habitType === 'continuous') {
    return `${props.habit.expect.progressShown} / ${settings.value.dailyTarget} ${settings.value.unit}`
  }
  if (settings.value.frequency.type === 'daily' && settings.value.frequency.count > 1) {
    return `${Math.min(settings.value.frequency.count, Math.floor(props.habit.expect.progressRecorded))} / ${settings.value.frequency.count} 次`
  }
  return ''
})
const showPlus = computed(() => settings.value.habitType === 'one_step'
  && settings.value.frequency.type === 'daily' && settings.value.frequency.count > 1
  && props.habit.expect.state !== 'actual' && !props.resting)
const badge = computed(() => badgeFor(`${props.habit.id}:${props.date}`) || badgeFor(props.habit.id))
const checkLabel = computed(() => {
  if (props.resting) return freq.value?.extraDone ? '取消额外完成' : props.habit.completed ? '取消打卡' : '记今日额外完成'
  if (props.habit.expect.state === 'actual') return '取消打卡'
  if (showPlus.value) return '记一次'
  return '打卡'
})
</script>

<template>
  <SwipeRow
    :title="habit.name"
    :actions="[{ id: 'complete', label: habit.completed ? '取消' : '确认', tone: 'done' }, { id: 'delete', label: '删除', tone: 'delete' }]"
    @open="emit('edit')"
    @action="(id) => id === 'delete' ? emit('delete') : emit('tap')"
  >
    <div
      class="habit-row"
      :class="{ done: habit.expect.state === 'actual', skipped: habit.expect.state === 'skipped', resting }"
    >
      <HabitGlyph :id="habitIcon(habit.id)" :tint="tint" />
      <div class="habit-body">
        <span class="m-row-title">{{ habit.name }}<em v-if="badge" class="m-badge" :class="{ 'is-failed': badge === 'failed' }">{{ badge === 'failed' ? '同步失败 · 点按重试' : '待同步' }}</em></span>
        <small class="habit-meta">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M12 3c1 3-2 4.5-2 7a2 2 0 0 0 4 0c0-1-.5-1.8-1-2.5 2.5 1.2 4 3.4 4 6a5 5 0 0 1-10 0c0-4 4-6 5-10.5Z" /></svg>
          {{ streakText }}
          <em v-if="freq?.extraDone" class="state-chip is-extra">额外完成</em>
          <em v-else-if="habit.expect.state === 'expected'" class="state-chip is-expect">预期</em>
          <em v-else-if="habit.expect.state === 'pending-expect'" class="state-chip is-expect">待预期</em>
          <em v-else-if="habit.expect.state === 'missed'" class="state-chip is-missed">未完成</em>
          <em v-else-if="habit.expect.state === 'skipped'" class="state-chip is-skipped">跳过</em>
          <span v-if="freqText" class="freq-text">{{ freqText }}</span>
          <span v-if="progressText" class="progress-text">{{ progressText }}</span>
        </small>
      </div>
      <button class="m-pencil" type="button" aria-label="编辑" @click.stop="emit('edit')">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19Z" /></svg>
      </button>
      <button
        class="m-check"
        :class="{
          'is-on': habit.expect.state === 'actual',
          'is-expect': habit.expect.state === 'expected' || habit.expect.state === 'pending-expect',
          'is-missed': habit.expect.state === 'missed',
          'is-skipped': habit.expect.state === 'skipped',
        }"
        type="button"
        :aria-label="checkLabel"
        :aria-pressed="habit.expect.state === 'actual'"
        @click.stop="emit('tap')"
      >
        <svg v-if="habit.expect.state === 'missed'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
        <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4.5 12.6 5 5L19.5 6.8" /></svg>
        <span v-if="showPlus" class="check-plus" aria-hidden="true">+</span>
      </button>
    </div>
  </SwipeRow>
</template>

<style scoped>
.habit-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px 12px 16px;
  min-height: 72px;
  background: var(--card);
  border-bottom: 1px solid var(--surface-2);
  transition: background 0.2s ease;
}
.habit-row.done { background: var(--done); }
.habit-row.resting { background: var(--surface); }
.habit-row.resting .m-row-title { color: var(--ink-2); }
.habit-row :deep(.m-glyph) { width: 44px; height: 44px; }
.habit-row :deep(.m-glyph svg) { width: 24px; height: 24px; }
.habit-body { flex: 1; min-width: 0; }
.habit-row.done .m-row-title { color: var(--ink-2); }
.habit-meta {
  font-size: 12.5px;
  color: var(--ink-2);
  margin-top: 2px;
  display: flex;
  align-items: center;
  gap: 4px;
  flex-wrap: wrap;
  line-height: 1.45;
}
.habit-meta svg { width: 13px; height: 13px; color: var(--amber); flex: none; }
.m-check.is-expect { border-color: var(--check-border); background: var(--card); color: var(--ink-3); }
.m-check.is-missed { border-color: var(--line); background: var(--surface); color: var(--ink-3); }
.m-check.is-skipped { border-style: dashed; border-color: var(--ink-3); background: transparent; color: transparent; }
.habit-row.skipped .m-row-title { color: var(--ink-3); }
.state-chip {
  font-style: normal; font-size: 11px; font-weight: 700;
  border-radius: 999px; padding: 1px 7px; border: 1px solid var(--line); color: var(--ink-2);
}
.state-chip.is-expect { background: var(--surface); }
.state-chip.is-missed { background: var(--surface-2); color: var(--ink-3); }
.state-chip.is-skipped { border-style: dashed; color: var(--ink-3); }
.state-chip.is-extra { background: var(--primary-soft); color: var(--primary-ink); border-color: var(--primary-border, var(--line)); }
.progress-text { font-variant-numeric: tabular-nums; font-weight: 600; color: var(--ink-2); }
.freq-text { font-variant-numeric: tabular-nums; color: var(--ink-2); }

@media (prefers-reduced-motion: reduce) {
  .habit-row { transition: none; }
}
</style>
