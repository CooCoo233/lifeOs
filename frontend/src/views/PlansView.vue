<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAppStore, usePlansStore } from '@/stores'
import type { PlanInput, PlanItem } from '@/types'
import { formatFullDate } from '@/utils/date'
import EmptyState from '@/components/common/EmptyState.vue'
import PlanFormCard from '@/components/plans/PlanFormCard.vue'

const appStore = useAppStore()
const plansStore = usePlansStore()

const plans = computed<PlanItem[]>(() => plansStore.getPlansByDate(appStore.currentDate))
const summary = computed(() => plansStore.getDailySummary(appStore.currentDate))
const currentDateText = computed(() => formatFullDate(appStore.currentDate))

/** 表单状态：新增 / 编辑 */
const formOpen = ref(false)
const editingPlan = ref<PlanItem | null>(null)

/** 删除确认状态：记录正在确认的计划 ID */
const pendingDeleteId = ref<string | null>(null)

function openCreate(): void {
  editingPlan.value = null
  pendingDeleteId.value = null
  formOpen.value = true
}

function openEdit(plan: PlanItem): void {
  editingPlan.value = plan
  pendingDeleteId.value = null
  formOpen.value = true
}

function closeForm(): void {
  formOpen.value = false
  editingPlan.value = null
}

function onFormSubmit(input: PlanInput): void {
  if (editingPlan.value) {
    plansStore.updatePlan(editingPlan.value.id, input)
  } else {
    plansStore.addPlan(appStore.currentDate, input)
  }
  closeForm()
}

function toggle(planId: string): void {
  plansStore.togglePlan(planId)
}

function askDelete(planId: string): void {
  pendingDeleteId.value = planId
}

function cancelDelete(): void {
  pendingDeleteId.value = null
}

function confirmDelete(planId: string): void {
  plansStore.removePlan(planId)
  pendingDeleteId.value = null
}
</script>

<template>
  <div class="plans">
    <section class="plans__summary">
      <div class="plans__summary-text">
        <p class="plans__date">{{ currentDateText }}</p>
        <h3 class="plans__rate">
          {{ summary.rate }}%
          <span class="plans__count">{{ summary.done }} / {{ summary.total }} 已完成</span>
        </h3>
      </div>
      <div class="plans__summary-side">
        <div
          class="progress"
          role="progressbar"
          :aria-valuenow="summary.rate"
          aria-valuemin="0"
          aria-valuemax="100"
        >
          <i :style="{ width: `${summary.rate}%` }" />
        </div>
        <button class="btn btn--primary" type="button" @click="openCreate">+ 新增计划</button>
      </div>
    </section>

    <PlanFormCard
      v-if="formOpen"
      :mode="editingPlan ? 'edit' : 'create'"
      :plan="editingPlan"
      @submit="onFormSubmit"
      @cancel="closeForm"
    />

    <section v-if="plans.length > 0" class="plans__list" aria-label="计划列表">
      <article
        v-for="plan in plans"
        :key="plan.id"
        class="plan-row"
        :class="{ 'plan-row--done': plan.done }"
      >
        <button
          class="plan-row__check"
          type="button"
          :aria-label="plan.done ? `取消完成 ${plan.title}` : `完成 ${plan.title}`"
          :aria-pressed="plan.done"
          @click="toggle(plan.id)"
        >
          <span aria-hidden="true">{{ plan.done ? '✓' : '' }}</span>
        </button>
        <time v-if="plan.time" class="plan-row__time">{{ plan.time }}</time>
        <span v-else class="plan-row__time plan-row__time--empty">未设置时间</span>
        <div class="plan-row__body" @click="toggle(plan.id)">
          <p class="plan-row__title">{{ plan.title }}</p>
        </div>
        <div class="plan-row__actions">
          <template v-if="pendingDeleteId !== plan.id">
            <button class="btn btn--sm btn--ghost" type="button" @click="openEdit(plan)">编辑</button>
            <button class="btn btn--sm btn--ghost" type="button" @click="askDelete(plan.id)">删除</button>
          </template>
          <template v-else>
            <span class="plan-row__confirm-text">确认删除『{{ plan.title }}』？</span>
            <button class="btn btn--sm btn--danger" type="button" @click="confirmDelete(plan.id)">确认删除</button>
            <button class="btn btn--sm" type="button" @click="cancelDelete">取消</button>
          </template>
        </div>
      </article>
    </section>

    <EmptyState
      v-else
      title="当前日期还没有安排计划"
      hint="点击右上角「新增计划」，安排几件重要的事"
    />
  </div>
</template>

<style scoped>
.plans {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  max-width: 860px;
  margin: 0 auto;
}

.plans__summary {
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

.plans__date {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.plans__rate {
  margin-top: var(--space-1);
  font-size: 32px;
  line-height: 1.1;
}

.plans__count {
  margin-left: var(--space-2);
  color: var(--color-text-muted);
  font-size: var(--font-size-base);
  font-weight: 400;
}

.plans__summary-side {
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

.plans__list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.plan-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: var(--space-3) var(--space-4);
  background: var(--color-surface);
  border: 1px solid var(--color-line-soft);
  border-radius: var(--radius-md);
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.plan-row:hover {
  border-color: var(--color-line);
}

.plan-row--done {
  background: var(--color-primary-soft);
  border-color: var(--color-primary-border);
}

.plan-row__check {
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

.plan-row__check:hover {
  border-color: var(--color-primary);
}

.plan-row__check:active {
  transform: scale(0.92);
}

.plan-row--done .plan-row__check {
  background: var(--color-primary);
  border-color: var(--color-primary);
}

.plan-row__time {
  flex-shrink: 0;
  width: 84px;
  color: var(--color-primary-deep);
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
}

.plan-row__time--empty {
  color: var(--color-text-muted);
}

.plan-row__body {
  flex: 1;
  min-width: 0;
  cursor: pointer;
}

.plan-row__title {
  font-weight: var(--font-weight-medium);
  overflow-wrap: anywhere;
}

.plan-row--done .plan-row__title {
  color: var(--color-text-secondary);
  text-decoration: line-through;
}

.plan-row__actions {
  display: flex;
  align-items: center;
  gap: var(--space-1);
  flex-shrink: 0;
}

.plan-row__confirm-text {
  color: var(--color-danger);
  font-size: var(--font-size-sm);
}

@media (max-width: 768px) {
  .plans__summary {
    flex-direction: column;
    align-items: stretch;
  }

  .plans__summary-side {
    min-width: 0;
    align-items: stretch;
  }

  .plan-row {
    flex-wrap: wrap;
  }

  .plan-row__actions {
    width: 100%;
    justify-content: flex-end;
  }
}
</style>