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
import PlanFormCard from '@/components/plans/PlanFormCard.vue'
import { useWriteFeedback } from '@/composables/useWriteFeedback'
import { useAppStore, usePlansStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import type { PlanInput, PlanItem } from '@/types'

const appStore = useAppStore()
const plansStore = usePlansStore()
const auth = useAuthStore()

const plans = computed(() => plansStore.getPlansByDate(appStore.currentDate))
const summary = computed(() => plansStore.getDailySummary(appStore.currentDate))
const ready = computed(() => plansStore.isMonthReady(appStore.currentDate))
const loadError = computed(() => plansStore.getLoadError(appStore.currentDate))
const locked = computed(() => !ready.value || plansStore.writing)
const { actionError, runAction } = useWriteFeedback(locked)
const { actionError: formError, runAction: runFormAction } = useWriteFeedback(locked)

const timedPlans = computed(() => plans.value.filter((plan) => plan.time))
const timelineGroups = computed(() => [
  { key: 'timed', items: timedPlans.value },
  { key: 'untimed', items: plans.value.filter((plan) => !plan.time) },
].filter((group) => group.items.length))
const timeRange = computed(() => {
  const first = timedPlans.value[0]?.time
  const last = timedPlans.value[timedPlans.value.length - 1]?.time
  if (!first || !last) return ''
  return first === last ? first : `${first}–${last}`
})

const editingPlan = ref<PlanItem | null>(null)
const formVersion = ref(0)
const formStatus = ref('')
const formArea = ref<HTMLElement | null>(null)
const createButton = ref<HTMLButtonElement | null>(null)
let editTrigger: HTMLElement | null = null

const pendingDeleteId = ref<string | null>(null)
const pendingDeletePlan = computed(() => plans.value.find((plan) => plan.id === pendingDeleteId.value))
let deleteTrigger: HTMLElement | null = null

function focusForm(): void {
  void nextTick(() => formArea.value?.querySelector<HTMLInputElement>('[name="plan-title"]')?.focus())
}

function resetEdit(): void {
  editingPlan.value = null
  formError.value = ''
  formStatus.value = ''
  editTrigger = null
}

function openCreate(): void {
  resetEdit()
  focusForm()
}

function openEdit(event: MouseEvent, plan: PlanItem): void {
  formError.value = ''
  formStatus.value = ''
  editingPlan.value = plan
  editTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  focusForm()
}

function closeEdit(): void {
  const trigger = editTrigger
  resetEdit()
  void nextTick(() => {
    const target = trigger?.isConnected ? trigger : createButton.value
    target?.focus()
  })
}

watch([() => auth.sessionId, () => appStore.currentDate], ([sessionId], [previousSessionId]) => {
  resetEdit()
  pendingDeleteId.value = null
  actionError.value = ''
  if (sessionId !== previousSessionId) formVersion.value += 1
})

function onFormSubmit(input: PlanInput): void {
  const id = editingPlan.value?.id
  const date = appStore.currentDate
  formStatus.value = ''
  void runFormAction(
    () => id ? plansStore.updatePlan(id, input) : plansStore.addPlan(date, input),
    () => {
      if (id) {
        if (editingPlan.value?.id === id) {
          closeEdit()
          formStatus.value = '计划已更新。'
        }
      } else {
        formVersion.value += 1
        if (date === appStore.currentDate) {
          formStatus.value = '计划已添加。'
          focusForm()
        }
      }
    },
  )
}

function toggle(planId: string): void {
  void runAction(() => plansStore.togglePlan(planId))
}

function askDelete(event: MouseEvent, planId: string): void {
  actionError.value = ''
  deleteTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  pendingDeleteId.value = planId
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

function confirmDelete(planId: string): void {
  void runAction(() => plansStore.removePlan(planId), () => {
    if (editingPlan.value?.id === planId) resetEdit()
    cancelDelete()
  })
}
</script>

<template>
  <div class="plans">
    <div v-if="ready" class="plans__metrics">
      <SectionCard title="当日计划数量" class="plans__stat plans__stat--total">
        <template #action>
          <button ref="createButton" class="btn btn--primary" type="button" :disabled="locked" @click="openCreate">
            <BaseIcon symbol-id="icon-plus" />
            新建计划
          </button>
        </template>
        <p class="plans__stat-value">{{ summary.total }} <span>项</span></p>
        <p class="plans__stat-note">
          {{ timeRange ? `已安排时间 ${timeRange}` : summary.total ? '计划均未设置时间' : '所选日期暂无计划' }}
        </p>
      </SectionCard>
      <SectionCard title="已完成计划" class="plans__stat">
        <p class="plans__stat-value">{{ summary.done }} <span>/ {{ summary.total }} 项</span></p>
        <p class="plans__stat-note">剩余 {{ summary.total - summary.done }} 项</p>
      </SectionCard>
      <SectionCard title="计划完成率" class="plans__stat">
        <p class="plans__stat-value">{{ summary.total ? `${summary.rate}%` : '—' }}</p>
        <BaseProgress v-if="summary.total" class="plans__progress" :percent="summary.rate" label="当日计划完成率" />
        <p v-else class="plans__stat-note">暂无计划可统计</p>
      </SectionCard>
    </div>

    <div class="plans__grid">
      <SectionCard title="计划时间轴">
        <p v-if="actionError && !pendingDeletePlan" class="plans__error plans__timeline-error" role="alert">{{ actionError }}</p>
        <DataLoadNotice v-if="!ready" :error="loadError" loading-text="正在加载计划…" @retry="plansStore.loadMonth(appStore.currentDate)" />
        <template v-else-if="plans.length">
          <p class="plans__timeline-hint">按时间查看安排，完成后可直接标记。</p>
          <div v-for="group in timelineGroups" :key="group.key" class="timeline-group">
            <h4 v-if="group.key === 'untimed'" class="timeline-group__title">未设置时间</h4>
            <ol class="timeline" :aria-label="group.key === 'timed' ? '按时间安排的计划' : '未设置时间的计划'">
              <li
                v-for="plan in group.items"
                :key="plan.id"
                class="timeline__item"
                :class="{ 'timeline__item--timed': plan.time, 'timeline__item--done': plan.done }"
              >
                <template v-if="plan.time">
                  <time class="timeline__time" :datetime="plan.time">{{ plan.time }}</time>
                  <span class="timeline__marker" aria-hidden="true" />
                </template>
                <div class="plan-row">
                  <button
                    class="plan-row__toggle"
                    type="button"
                    :aria-label="`切换完成 ${plan.title}`"
                    :aria-pressed="plan.done"
                    :disabled="locked"
                    @click="toggle(plan.id)"
                  >
                    <span class="plan-row__check" aria-hidden="true">
                      <BaseIcon v-if="plan.done" symbol-id="icon-check" :size="18" />
                    </span>
                    <span class="plan-row__title">{{ plan.title }}</span>
                  </button>
                  <BaseBadge class="plan-row__status" :tone="plan.done ? 'success' : 'neutral'">{{ plan.done ? '已完成' : '待完成' }}</BaseBadge>
                  <div class="plan-row__actions">
                    <Button type="text" size="small" :aria-label="`编辑 ${plan.title}`" :disabled="locked" @click="openEdit($event, plan)">
                      <BaseIcon symbol-id="icon-edit" />
                    </Button>
                    <Button type="text" size="small" :aria-label="`删除 ${plan.title}`" :disabled="locked" @click="askDelete($event, plan.id)">
                      <BaseIcon symbol-id="icon-delete" />
                    </Button>
                  </div>
                </div>
              </li>
            </ol>
          </div>
        </template>
        <EmptyState v-else title="当前日期还没有安排计划" hint="点击「新建计划」，安排几件重要的事。" />
      </SectionCard>

      <aside class="plans__aside" aria-label="计划录入与提示">
        <div ref="formArea" @keydown.esc.stop="editingPlan && !locked && closeEdit()">
          <PlanFormCard
            :key="formVersion"
            :mode="editingPlan ? 'edit' : 'create'"
            :plan="editingPlan"
            :disabled="locked"
            :save-error="formError"
            @submit="onFormSubmit"
            @cancel="closeEdit"
          />
          <p v-if="formStatus" class="plans__form-status" role="status">{{ formStatus }}</p>
        </div>
        <SectionCard title="让计划保持轻量">
          <p class="plans__tip">优先安排最重要的 3–5 件事，给意外留出空间。</p>
        </SectionCard>
      </aside>
    </div>

    <BaseModal
      :open="Boolean(pendingDeletePlan)"
      title="删除计划"
      :width="440"
      :closable="!locked"
      :keyboard="!locked"
      :mask-closable="!locked"
      :after-close="restoreDeleteFocus"
      @update:open="!$event && cancelDelete()"
    >
      <p v-if="pendingDeletePlan" class="plans__delete-copy">确认删除「{{ pendingDeletePlan.title }}」？</p>
      <p v-if="actionError && pendingDeletePlan" class="plans__error plans__delete-error" role="alert">{{ actionError }}</p>
      <template #footer>
        <Button :disabled="locked" @click="cancelDelete">取消</Button>
        <Button v-if="pendingDeletePlan" danger type="primary" :disabled="locked" @click="confirmDelete(pendingDeletePlan.id)">
          确认删除
        </Button>
      </template>
    </BaseModal>
  </div>
</template>

<style scoped>
.plans {
  container-type: inline-size;
}

.plans,
.plans__metrics,
.plans__grid,
.plans__aside {
  display: grid;
  gap: var(--space-4);
}

.plans__metrics {
  grid-template-columns: minmax(0, 1.4fr) repeat(2, minmax(0, 1fr));
  grid-auto-rows: 1fr;
}

.plans__stat :deep(.panel-head) {
  min-height: var(--control-height);
}

.plans__stat-value {
  color: var(--color-text);
  font-size: var(--font-size-stat);
  font-weight: var(--font-weight-semibold);
  line-height: var(--line-height-stat);
  font-variant-numeric: tabular-nums;
}

.plans__stat-value span {
  color: var(--color-text-secondary);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-normal);
}

.plans__stat-note,
.plans__timeline-hint {
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
}

.plans__stat-note,
.plans__progress,
.plans__delete-error {
  margin-top: var(--space-2);
}

.plans__grid {
  grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
  align-items: start;
}

.plans__timeline-hint,
.plans__timeline-error {
  margin-bottom: var(--space-4);
}

.timeline-group + .timeline-group {
  margin-top: var(--space-5);
}

.timeline-group__title {
  margin: 0 0 var(--space-3);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
}

.timeline {
  --timeline-anchor: calc(var(--space-5) + var(--space-1));
  margin: 0;
  padding: 0;
  list-style: none;
}

.timeline__item {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  column-gap: var(--space-2);
}

.timeline__item:not(:last-child) {
  margin-bottom: var(--space-3);
}

.timeline__item--timed {
  grid-template-columns: 5ch var(--space-3) minmax(0, 1fr);
}

.timeline__time {
  align-self: start;
  margin-top: calc(var(--timeline-anchor) - .8em);
  color: var(--color-text-secondary);
  font-size: var(--font-size-sm);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.timeline__marker {
  position: relative;
}

.timeline__marker::before,
.timeline__marker::after {
  position: absolute;
  top: var(--timeline-anchor);
  left: 50%;
  content: '';
}

.timeline__item:not(:last-child) .timeline__marker::before {
  bottom: calc(0px - var(--space-3) - var(--timeline-anchor));
  width: var(--border-width);
  background: var(--color-line-strong);
  transform: translateX(-50%);
}

.timeline__marker::after {
  width: var(--space-2);
  height: var(--space-2);
  background: var(--color-surface);
  border: var(--border-width) solid var(--color-primary);
  border-radius: var(--radius-pill);
  transform: translate(-50%, -50%);
}

.timeline__item--done .timeline__marker::after {
  background: var(--color-primary);
}

.plan-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content max-content;
  align-items: start;
  gap: var(--space-2);
  min-width: 0;
  padding: var(--space-3);
  background: var(--color-surface-2);
  border: var(--border-width) solid var(--color-line-soft);
  border-radius: var(--radius-md);
}

.timeline__item--done .plan-row {
  background: var(--color-primary-soft);
  border-color: var(--color-primary-border);
}

.plan-row__toggle {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  min-width: 0;
  min-height: var(--control-height-sm);
  padding: 0;
  color: inherit;
  background: transparent;
  border: 0;
  border-radius: var(--radius-sm);
  cursor: pointer;
  text-align: left;
}

.plan-row__toggle:disabled {
  cursor: default;
}

.plan-row__check {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: var(--space-5);
  height: var(--space-5);
  color: var(--color-primary-deep);
  background: var(--color-surface);
  border: var(--border-width) solid var(--color-line-strong);
  border-radius: var(--radius-sm);
}

.plan-row__toggle:not(:disabled):hover .plan-row__check,
.plan-row__toggle[aria-pressed='true'] .plan-row__check {
  border-color: var(--color-primary);
}

.plan-row__title {
  min-width: 0;
  overflow-wrap: anywhere;
  font-weight: var(--font-weight-medium);
}

.plan-row__status {
  margin-top: var(--space-1);
}

.plan-row__actions {
  display: flex;
  gap: var(--space-1);
}

.plan-row__actions .ant-btn {
  display: grid;
  place-items: center;
  width: var(--control-height-sm);
  height: var(--control-height-sm);
  padding: 0;
  color: var(--color-text-secondary);
}

.plan-row__actions .ant-btn:disabled {
  color: var(--color-text-muted);
}

.plans__form-status,
.plans__tip {
  color: var(--color-primary-deep);
  font-size: var(--font-size-sm);
}

.plans__form-status {
  margin-top: var(--space-2);
}

.plans__tip {
  padding: var(--space-3);
  background: var(--color-primary-soft);
  border-radius: var(--radius-sm);
}

.plans__delete-copy {
  overflow-wrap: anywhere;
}

.plans__error {
  color: var(--color-danger-deep);
}

@container (max-width: 680px) {
  .plans__metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .plans__stat--total {
    grid-column: 1 / -1;
  }

  .plans__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}

@container (max-width: 460px) {
  .plans__stat,
  .plans__grid > :first-child {
    padding: var(--space-4);
  }

  .timeline__item {
    column-gap: var(--space-1);
  }

  .plan-row {
    grid-template-columns: minmax(0, 1fr) max-content;
    gap: var(--space-1) var(--space-2);
    padding: var(--space-2);
  }

  .plan-row__toggle {
    grid-column: 1 / -1;
  }

  .plan-row__status {
    justify-self: start;
    margin-inline-start: calc(var(--space-5) + var(--space-2));
  }

  .timeline {
    --timeline-anchor: var(--space-5);
  }
}
</style>
