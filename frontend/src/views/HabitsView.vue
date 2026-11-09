<script setup lang="ts">
import DailySummaryCard from '@/components/common/DailySummaryCard.vue'
import { computed, ref, watch } from 'vue'
import { useAppStore, useHabitsStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import type { DailyHabit, HabitInput } from '@/types'
import { formatFullDate } from '@/utils/date'
import HabitFormCard from '@/components/habits/HabitFormCard.vue'

const appStore = useAppStore()
const habitsStore = useHabitsStore()
const auth = useAuthStore()

const habits = computed<DailyHabit[]>(() => habitsStore.getDailyHabits(appStore.currentDate))
const summary = computed(() => habitsStore.getDailySummary(appStore.currentDate))
const currentDateText = computed(() => formatFullDate(appStore.currentDate))
const ready = computed(() => habitsStore.isMonthReady(appStore.currentDate))
const loadError = computed(() => habitsStore.getLoadError(appStore.currentDate))
const actionError = ref('')
const pending = ref<symbol | null>(null)
const locked = computed(() => !ready.value || pending.value !== null)

/** 表单状态：新增 / 编辑 */
const formOpen = ref(false)
const editingHabit = ref<DailyHabit | null>(null)

/** 删除确认状态：记录正在确认的习惯 ID */
const pendingDeleteId = ref<string | null>(null)

function openCreate(): void {
  actionError.value = ''
  editingHabit.value = null
  pendingDeleteId.value = null
  formOpen.value = true
}

function openEdit(habit: DailyHabit): void {
  actionError.value = ''
  editingHabit.value = habit
  pendingDeleteId.value = null
  formOpen.value = true
}

function closeForm(): void {
  formOpen.value = false
  editingHabit.value = null
}

watch(() => auth.accessToken, () => {
  pending.value = null
  actionError.value = ''
  pendingDeleteId.value = null
  closeForm()
}, { flush: 'sync' })

async function runAction(action: () => Promise<void>, afterSuccess?: () => void): Promise<void> {
  if (locked.value || !auth.accessToken) return
  const operation = Symbol()
  pending.value = operation
  actionError.value = ''
  try {
    await action()
    if (pending.value === operation) afterSuccess?.()
  } catch (error) {
    if (pending.value === operation) {
      actionError.value = error instanceof Error ? error.message : '操作失败，请稍后重试'
    }
  } finally {
    if (pending.value === operation) pending.value = null
  }
}

function onFormSubmit(input: HabitInput): void {
  const id = editingHabit.value?.id
  void runAction(() => id ? habitsStore.updateHabit(id, input) : habitsStore.addHabit(input), closeForm)
}

function toggle(habitId: string): void {
  void runAction(() => habitsStore.toggleHabit(habitId, appStore.currentDate))
}

function askDelete(habitId: string): void {
  pendingDeleteId.value = habitId
}

function cancelDelete(): void {
  pendingDeleteId.value = null
}

function confirmDelete(habitId: string): void {
  void runAction(() => habitsStore.removeHabit(habitId), cancelDelete)
}
</script>

<template>
  <div class="habits">
    <DailySummaryCard v-if="ready" :date="currentDateText" :rate="summary.rate" :done="summary.done" :total="summary.total" label="习惯完成率">
      <template #action><button class="btn btn--primary" type="button" :disabled="locked" @click="openCreate">+ 新增习惯</button></template>
    </DailySummaryCard>

    <section v-if="!auth.accessToken" class="habits__empty empty-state" role="status">
      <p class="empty-state__title">{{ auth.restoreStatus === 'checking' ? '正在验证登录状态…' : '登录后查看习惯' }}</p>
      <p v-if="auth.restoreStatus !== 'checking'" class="empty-state__hint">请使用顶部的登录入口。</p>
    </section>
    <section v-else-if="loadError" class="habits__empty empty-state">
      <p role="alert">{{ loadError }}</p>
      <button class="btn btn--sm" type="button" @click="habitsStore.loadMonth(appStore.currentDate)">重试</button>
    </section>
    <p v-else-if="!ready" class="habits__empty" role="status">正在加载习惯…</p>

    <p v-if="actionError" class="habits__error" role="alert">{{ actionError }}</p>
    <HabitFormCard
      v-if="formOpen"
      class="habits__form"
      :mode="editingHabit ? 'edit' : 'create'"
      :habit="editingHabit"
      :disabled="locked"
      @submit="onFormSubmit"
      @cancel="closeForm"
    />

    <section v-if="ready && habits.length > 0" class="habits__list" aria-label="习惯列表">
      <article
        v-for="habit in habits"
        :key="habit.id"
        class="habit-row"
        :class="{ 'habit-row--done': habit.completed }"
      >
        <button
          class="habit-row__check"
          type="button"
          :aria-label="habit.completed ? `取消完成 ${habit.name}` : `完成 ${habit.name}`"
          :aria-pressed="habit.completed"
          :disabled="locked"
          @click="toggle(habit.id)"
        >
          <span aria-hidden="true">{{ habit.completed ? '✓' : '' }}</span>
        </button>
        <div class="habit-row__body" @click="toggle(habit.id)">
          <p class="habit-row__name">{{ habit.name }}</p>
          <p v-if="habit.note" class="habit-row__note">{{ habit.note }}</p>
        </div>
        <span class="habit-row__streak">连续 {{ habit.streak }} 天</span>
        <div class="habit-row__actions">
          <template v-if="pendingDeleteId !== habit.id">
            <button class="btn btn--sm btn--ghost" type="button" :disabled="locked" @click="openEdit(habit)">编辑</button>
            <button class="btn btn--sm btn--ghost" type="button" :disabled="locked" @click="askDelete(habit.id)">删除</button>
          </template>
          <template v-else>
            <span class="habit-row__confirm-text">确认删除「{{ habit.name }}」？</span>
            <button class="btn btn--sm btn--danger" type="button" :disabled="locked" @click="confirmDelete(habit.id)">确认删除</button>
            <button class="btn btn--sm" type="button" :disabled="locked" @click="cancelDelete">取消</button>
          </template>
        </div>
      </article>
    </section>

    <section v-else-if="ready" class="habits__empty empty-state">
      <p class="empty-state__title">还没有习惯</p>
      <p class="empty-state__hint">点击右上角"新增习惯"，从一件想坚持的小事开始。</p>
    </section>
  </div>
</template>

<style scoped>
.habits {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  max-width: 860px;
  margin: 0 auto;
}

.habits__list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.habit-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  background: var(--color-surface);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md);
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.habit-row:hover {
  border-color: var(--color-line);
}

.habit-row--done {
  background: var(--color-primary-soft);
  border-color: var(--color-primary-border);
}

.habit-row__check {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  flex-shrink: 0;
  color: var(--color-on-primary);
  background: var(--color-surface);
  border: 1.5px solid var(--color-line);
  border-radius: 50%;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, transform 0.1s ease;
}

.habit-row__check:hover {
  border-color: var(--color-primary);
}

.habit-row__check:active {
  transform: scale(0.92);
}

.habit-row--done .habit-row__check {
  background: var(--color-primary);
  border-color: var(--color-primary);
}

.habit-row__body {
  flex: 1;
  min-width: 0;
  cursor: pointer;
}

.habit-row__name {
  font-weight: var(--font-weight-medium);
}

.habit-row__name,
.habit-row__note,
.habit-row__confirm-text {
  overflow-wrap: anywhere;
}

.habit-row--done .habit-row__name {
  color: var(--color-text-secondary);
  text-decoration: line-through;
}

.habit-row__note {
  margin-top: 2px;
  color: var(--color-text-muted);
  font-size: var(--font-size-sm);
}

.habit-row__streak {
  flex-shrink: 0;
  padding: 2px var(--space-2);
  color: var(--color-amber);
  background: var(--color-amber-soft);
  border-radius: var(--radius-pill);
  font-size: var(--font-size-xs);
}

.habit-row__actions {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  flex-shrink: 0;
}

.habit-row__confirm-text {
  color: var(--color-danger);
  font-size: var(--font-size-sm);
}

.habits__empty {
  padding: var(--space-6);
}

.habits__error {
  color: var(--color-danger-deep);
}

@media (max-width: 768px) {
.habit-row {
    flex-wrap: wrap;
  }

  .habit-row__actions {
    width: 100%;
    flex-wrap: wrap;
    justify-content: flex-end;
  }
}
</style>
