<script setup lang="ts">
import { Button } from 'ant-design-vue'
import { computed, nextTick, ref, watch } from 'vue'
import BaseBadge from '@/components/common/BaseBadge.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseProgress from '@/components/common/BaseProgress.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import { useAppStore, useHabitsStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import type { CompletionSummary, DailyHabit, DateString, HabitInput } from '@/types'
import { addDays, formatFullDate } from '@/utils/date'
import { calculateRecentCompletionRate } from '@/utils/stats'
import HabitFormCard from '@/components/habits/HabitFormCard.vue'
import HabitWeekChart from '@/components/habits/HabitWeekChart.vue'
import { useWriteFeedback } from '@/composables/useWriteFeedback'

const appStore = useAppStore()
const habitsStore = useHabitsStore()
const auth = useAuthStore()

const habits = computed<DailyHabit[]>(() => habitsStore.getDailyHabits(appStore.currentDate))
const summary = computed(() => habitsStore.getDailySummary(appStore.currentDate))
const currentDateText = computed(() => formatFullDate(appStore.currentDate))
const ready = computed(() => habitsStore.isMonthReady(appStore.currentDate))
const loadError = computed(() => habitsStore.getLoadError(appStore.currentDate))
const locked = computed(() => !ready.value || habitsStore.writing)
const { actionError, runAction } = useWriteFeedback(locked)
const leadingHabit = computed(() => habits.value.reduce<DailyHabit | null>((best, habit) => {
  return habit.streak > (best?.streak ?? 0) ? habit : best
}, null))
const recentDayCount = 7
const recentDays = computed<Record<DateString, CompletionSummary>>(() => {
  if (!ready.value) return {}

  return Object.fromEntries(Array.from({ length: recentDayCount }, (_, index) => {
    const date = addDays(appStore.currentDate, index - recentDayCount + 1)
    return [date, habitsStore.getDailySummary(date)]
  }))
})
const recentRate = computed(() => {
  // 日汇总沿用当前习惯清单，因此七天使用同一个分母。
  if (!ready.value || summary.value.total === 0) return null
  return calculateRecentCompletionRate((date) => recentDays.value[date].rate, appStore.currentDate, recentDayCount)
})

/** 表单状态：新增 / 编辑 */
const formOpen = ref(false)
const editingHabit = ref<DailyHabit | null>(null)
const formArea = ref<HTMLElement | null>(null)
const createButton = ref<HTMLButtonElement | null>(null)
let formTrigger: HTMLElement | null = null

/** 删除确认状态：记录正在确认的习惯 ID */
const pendingDeleteId = ref<string | null>(null)
const pendingDeleteHabit = computed(() => habits.value.find((habit) => habit.id === pendingDeleteId.value))
let deleteTrigger: HTMLElement | null = null

function openForm(event: MouseEvent, habit: DailyHabit | null): void {
  actionError.value = ''
  formTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  editingHabit.value = habit
  pendingDeleteId.value = null
  formOpen.value = true
  void nextTick(() => formArea.value?.querySelector('input')?.focus())
}

function closeForm(): void {
  formOpen.value = false
  editingHabit.value = null
  const trigger = formTrigger
  formTrigger = null
  void nextTick(() => trigger?.focus())
}

watch(() => auth.sessionId, () => {
  actionError.value = ''
  pendingDeleteId.value = null
  closeForm()
}, { flush: 'sync' })

function onFormSubmit(input: HabitInput): void {
  const id = editingHabit.value?.id
  void runAction(() => id ? habitsStore.updateHabit(id, input) : habitsStore.addHabit(input), closeForm)
}

function toggle(habitId: string): void {
  void runAction(() => habitsStore.toggleHabit(habitId, appStore.currentDate))
}

function askDelete(event: MouseEvent, habitId: string): void {
  actionError.value = ''
  deleteTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  pendingDeleteId.value = habitId
}

function cancelDelete(): void {
  pendingDeleteId.value = null
  actionError.value = ''
}

function restoreDeleteFocus(): void {
  const target = deleteTrigger?.isConnected ? deleteTrigger : createButton.value
  target?.focus()
  deleteTrigger = null
}

function confirmDelete(habitId: string): void {
  void runAction(() => habitsStore.removeHabit(habitId), cancelDelete)
}
</script>

<template>
  <div class="habits">
    <div class="habits__metrics">
      <SectionCard :title="appStore.isToday ? '今日打卡进度' : '当日打卡进度'" class="habits__stat habits__overview">
        <template #action>
          <button ref="createButton" class="btn btn--primary" type="button" :disabled="locked" @click="openForm($event, null)">
            <BaseIcon symbol-id="icon-plus" />
            新增习惯
          </button>
        </template>
        <div v-if="ready" class="habits__metric">
          <p class="habits__metric-value">{{ summary.done }} <span>/ {{ summary.total }} 项</span></p>
          <BaseProgress v-if="summary.total" :percent="summary.rate" label="当日习惯完成率" />
          <p class="habits__metric-note">
            {{ currentDateText }} · {{ summary.total ? `${summary.rate}%` : '暂无习惯可统计' }}
          </p>
        </div>
        <DataLoadNotice v-else :error="loadError" loading-text="正在加载习惯…" @retry="habitsStore.loadMonth(appStore.currentDate)" />
      </SectionCard>
      <SectionCard v-if="ready" title="最近连续打卡" class="habits__stat">
        <div class="habits__metric">
          <p class="habits__metric-value">{{ leadingHabit?.streak ?? 0 }} <span>天</span></p>
          <p class="habits__metric-note">
            {{ leadingHabit ? `「${leadingHabit.name}」 · 截至所选日最长` : '截至所选日暂无连续打卡' }}
          </p>
        </div>
      </SectionCard>
      <SectionCard v-if="ready" title="近七日完成率" class="habits__stat">
        <div class="habits__metric">
          <p class="habits__metric-value">{{ recentRate === null ? '—' : `${recentRate}%` }}</p>
          <p class="habits__metric-note">含所选日，按当前习惯清单取每日平均</p>
        </div>
      </SectionCard>
    </div>

    <p v-if="actionError && !pendingDeleteHabit" class="habits__error" role="alert">{{ actionError }}</p>
    <div v-if="formOpen" ref="formArea" @keydown.esc.stop="!locked && closeForm()">
      <HabitFormCard
        :mode="editingHabit ? 'edit' : 'create'"
        :habit="editingHabit"
        :disabled="locked"
        @submit="onFormSubmit"
        @cancel="closeForm"
      />
    </div>

    <div v-if="ready" class="habits__grid">
      <SectionCard title="习惯列表">
        <p v-if="habits.length" class="habits__list-hint">点击习惯名称或勾选框打卡，再点一次可取消。</p>
        <ul v-if="habits.length" class="habits__list">
          <li v-for="habit in habits" :key="habit.id" class="habit-row">
            <button
              class="habit-row__toggle"
              type="button"
              :aria-label="`打卡 ${habit.name}`"
              :aria-pressed="habit.completed"
              :aria-describedby="habit.note ? `habit-note-${habit.id}` : undefined"
              :disabled="locked"
              @click="toggle(habit.id)"
            >
              <span class="habit-row__check" aria-hidden="true">
                <BaseIcon v-if="habit.completed" symbol-id="icon-check" :size="20" />
              </span>
              <span class="habit-row__body">
                <span class="habit-row__name">{{ habit.name }}</span>
                <span v-if="habit.note" :id="`habit-note-${habit.id}`" class="habit-row__note">{{ habit.note }}</span>
              </span>
            </button>
            <div class="habit-row__status">
              <BaseBadge :tone="habit.completed ? 'success' : 'neutral'">{{ habit.completed ? '已打卡' : '待打卡' }}</BaseBadge>
              <span class="habit-row__streak">连续 {{ habit.streak }} 天</span>
            </div>
            <div class="habit-row__actions">
              <Button type="text" size="small" :aria-label="`编辑 ${habit.name}`" :disabled="locked" @click="openForm($event, habit)">
                <BaseIcon symbol-id="icon-edit" />
              </Button>
              <Button type="text" size="small" :aria-label="`删除 ${habit.name}`" :disabled="locked" @click="askDelete($event, habit.id)">
                <BaseIcon symbol-id="icon-delete" />
              </Button>
            </div>
          </li>
        </ul>
        <EmptyState v-else title="还没有习惯" hint="点击「新增习惯」，从一件想坚持的小事开始。" />
      </SectionCard>

      <aside class="habits__aside" aria-label="习惯辅助信息">
        <SectionCard title="习惯洞察">
          <HabitWeekChart :days="recentDays" :selected-date="appStore.currentDate" />
        </SectionCard>
        <SectionCard title="给自己的提醒">
          <p class="habits__reminder">从一个小动作开始。今天能做一点，就值得记下来。</p>
        </SectionCard>
      </aside>
    </div>

    <BaseModal
      :open="Boolean(pendingDeleteHabit)"
      title="删除习惯"
      :width="440"
      :closable="!locked"
      :keyboard="!locked"
      :mask-closable="!locked"
      :after-close="restoreDeleteFocus"
      @update:open="!$event && cancelDelete()"
    >
      <p v-if="pendingDeleteHabit" class="habits__delete-copy">
        确认删除「{{ pendingDeleteHabit.name }}」？这也会删除该习惯的打卡记录。
      </p>
      <p v-if="actionError && pendingDeleteHabit" class="habits__error habits__delete-error" role="alert">{{ actionError }}</p>
      <template #footer>
        <Button :disabled="locked" @click="cancelDelete">取消</Button>
        <Button v-if="pendingDeleteHabit" danger type="primary" :disabled="locked" @click="confirmDelete(pendingDeleteHabit.id)">
          确认删除
        </Button>
      </template>
    </BaseModal>
  </div>
</template>

<style scoped>
.habits,
.habits__aside {
  display: grid;
  gap: var(--space-4);
}

.habits__metrics {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.habits__metrics > :only-child {
  grid-column: 1 / -1;
}

@media (min-width: 1001px) {
  .habits__stat :deep(.panel-head) {
    min-height: var(--control-height);
  }
}

.habits__metric {
  min-width: 0;
  display: grid;
  align-content: start;
  gap: var(--space-2);
}

.habits__metric-note,
.habits__list-hint,
.habit-row__note,
.habit-row__streak {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.habits__metric-value {
  color: var(--color-text);
  font-size: var(--font-size-stat);
  font-weight: var(--font-weight-semibold);
  line-height: var(--line-height-stat);
  font-variant-numeric: tabular-nums;
}

.habits__metric-value span {
  color: var(--color-text-secondary);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-normal);
}

.habits__grid {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
  align-items: start;
  gap: var(--space-4);
}

.habits__list-hint {
  margin-bottom: var(--space-3);
}

.habits__list {
  padding: 0;
  margin: 0;
  list-style: none;
  border-top: var(--border-width) solid var(--color-line-soft);
}

.habit-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 5em max-content;
  align-items: center;
  gap: var(--space-3);
  min-height: 64px;
  padding-block: var(--space-3);
}

.habit-row + .habit-row {
  border-top: var(--border-width) solid var(--color-line-soft);
}

.habit-row__toggle {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-width: 0;
  padding: 0;
  color: inherit;
  background: transparent;
  border: 0;
  border-radius: var(--radius-sm);
  text-align: left;
  cursor: pointer;
}

.habit-row__toggle:disabled {
  cursor: default;
}

.habit-row__check {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: var(--space-6);
  height: var(--space-6);
  color: var(--color-primary-deep);
  background: var(--color-surface);
  border: var(--border-width) solid var(--color-line-strong);
  border-radius: var(--radius-sm);
}

.habit-row__toggle:not(:disabled):hover .habit-row__check {
  border-color: var(--color-primary);
}

.habit-row__toggle[aria-pressed='true'] .habit-row__check {
  background: var(--color-primary-soft);
  border-color: var(--color-primary-border);
}

.habit-row__body,
.habit-row__status {
  display: grid;
  gap: var(--space-1);
}

.habit-row__body {
  min-width: 0;
  overflow-wrap: anywhere;
}

.habit-row__name {
  font-weight: var(--font-weight-semibold);
}

.habit-row__status {
  justify-items: start;
}

.habit-row__actions {
  display: flex;
  gap: var(--space-1);
}

.habit-row__actions .ant-btn {
  display: grid;
  place-items: center;
  min-width: var(--control-height-sm);
  min-height: var(--control-height-sm);
  padding: 0;
  color: var(--color-text-secondary);
}

.habit-row__actions .ant-btn:disabled {
  color: var(--color-text-muted);
}

.habits__metric-note,
.habits__delete-copy {
  overflow-wrap: anywhere;
}

.habits__reminder {
  padding: var(--space-3);
  color: var(--color-primary-deep);
  background: var(--color-primary-soft);
  border-radius: var(--radius-sm);
  font-size: var(--font-size-sm);
}

.habits__error {
  color: var(--color-danger-deep);
}

.habits__delete-error {
  margin-top: var(--space-2);
}

@media (max-width: 900px) {
  .habits__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 1000px) {
  .habits__metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .habits__overview {
    grid-column: 1 / -1;
  }
}

@media (max-width: 640px) {
  .habits__stat {
    padding: var(--space-4);
  }

  .habit-row {
    column-gap: var(--space-2);
  }

  .habit-row__toggle {
    gap: var(--space-2);
  }
}

@media (max-width: 400px) {
  .habit-row {
    grid-template-columns: minmax(0, 1fr) max-content;
    row-gap: var(--space-2);
  }

  .habit-row__toggle {
    grid-column: 1 / -1;
  }

  .habit-row__status {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1) var(--space-2);
    padding-inline-start: calc(var(--space-6) + var(--space-2));
  }
}
</style>
