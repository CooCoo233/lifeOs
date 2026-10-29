<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAppStore, useHabitsStore } from '@/stores'
import type { DailyHabit, HabitInput } from '@/types'
import { formatFullDate } from '@/utils/date'
import HabitFormCard from '@/components/habits/HabitFormCard.vue'

const appStore = useAppStore()
const habitsStore = useHabitsStore()

const habits = computed<DailyHabit[]>(() => habitsStore.getDailyHabits(appStore.currentDate))
const summary = computed(() => habitsStore.getDailySummary(appStore.currentDate))
const currentDateText = computed(() => formatFullDate(appStore.currentDate))

/** 表单状态：新增 / 编辑 */
const formOpen = ref(false)
const editingHabit = ref<DailyHabit | null>(null)

/** 删除确认状态：记录正在确认的习惯 ID */
const pendingDeleteId = ref<string | null>(null)

function openCreate(): void {
  editingHabit.value = null
  pendingDeleteId.value = null
  formOpen.value = true
}

function openEdit(habit: DailyHabit): void {
  editingHabit.value = habit
  pendingDeleteId.value = null
  formOpen.value = true
}

function closeForm(): void {
  formOpen.value = false
  editingHabit.value = null
}

function onFormSubmit(input: HabitInput): void {
  if (editingHabit.value) {
    habitsStore.updateHabit(editingHabit.value.id, input)
  } else {
    habitsStore.addHabit(input)
  }
  closeForm()
}

function toggle(habitId: string): void {
  habitsStore.toggleHabit(habitId, appStore.currentDate)
}

function askDelete(habitId: string): void {
  pendingDeleteId.value = habitId
}

function cancelDelete(): void {
  pendingDeleteId.value = null
}

function confirmDelete(habitId: string): void {
  habitsStore.removeHabit(habitId)
  pendingDeleteId.value = null
}
</script>

<template>
  <div class="habits">
    <section class="habits__summary">
      <div class="habits__summary-text">
        <p class="habits__date">{{ currentDateText }}</p>
        <h3 class="habits__rate">
          {{ summary.rate }}%
          <span class="habits__count">{{ summary.done }} / {{ summary.total }} 已完成</span>
        </h3>
      </div>
      <div class="habits__summary-side">
        <div
          class="progress"
          role="progressbar"
          :aria-valuenow="summary.rate"
          aria-valuemin="0"
          aria-valuemax="100"
        >
          <i :style="{ width: `${summary.rate}%` }" />
        </div>
        <button class="btn btn--primary" type="button" @click="openCreate">+ 新增习惯</button>
      </div>
    </section>

    <HabitFormCard
      v-if="formOpen"
      class="habits__form"
      :mode="editingHabit ? 'edit' : 'create'"
      :habit="editingHabit"
      @submit="onFormSubmit"
      @cancel="closeForm"
    />

    <section v-if="habits.length > 0" class="habits__list" aria-label="习惯列表">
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
            <button class="btn btn--sm btn--ghost" type="button" @click="openEdit(habit)">编辑</button>
            <button class="btn btn--sm btn--ghost" type="button" @click="askDelete(habit.id)">删除</button>
          </template>
          <template v-else>
            <span class="habit-row__confirm-text">确认删除「{{ habit.name }}」？</span>
            <button class="btn btn--sm btn--danger" type="button" @click="confirmDelete(habit.id)">确认删除</button>
            <button class="btn btn--sm" type="button" @click="cancelDelete">取消</button>
          </template>
        </div>
      </article>
    </section>

    <section v-else class="habits__empty empty-state">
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

.habits__summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-5);
  padding: var(--space-5);
  background: var(--color-surface);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-sm);
}

.habits__date {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.habits__rate {
  margin-top: var(--space-1);
  font-size: 32px;
  line-height: 1.1;
}

.habits__count {
  margin-left: var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-base);
  font-weight: 400;
}

.habits__summary-side {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: var(--space-3);
  min-width: 240px;
}

.progress {
  width: 100%;
  height: 8px;
  overflow: hidden;
  background: var(--color-surface-3);
  border-radius: var(--radius-pill);
}

.progress > i {
  display: block;
  height: 100%;
  background: var(--color-primary);
  border-radius: inherit;
  transition: width 0.22s ease;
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

@media (max-width: 768px) {
  .habits__summary {
    flex-direction: column;
    align-items: stretch;
  }

  .habits__summary-side {
    min-width: 0;
    align-items: stretch;
  }

  .habit-row {
    flex-wrap: wrap;
  }

  .habit-row__actions {
    width: 100%;
    justify-content: flex-end;
  }
}
</style>