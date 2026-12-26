<script setup lang="ts">
import BaseSelect from '@/components/common/BaseSelect.vue'
import { Button } from 'ant-design-vue'
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BaseBadge from '@/components/common/BaseBadge.vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import BaseModal from '@/components/common/BaseModal.vue'
import BaseProgress from '@/components/common/BaseProgress.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import WriteRecoveryNotice from '@/components/common/WriteRecoveryNotice.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import PlanFormCard from '@/components/plans/PlanFormCard.vue'
import type { ExpectationDraft } from '@/components/common/ExpectationSettings.vue'
import { expectActiveOn, itemSettings, persistItemSettings, settingsVersion } from '@/stores/itemSettings'
import { useWriteFeedback } from '@/composables/useWriteFeedback'
import { useAppStore, usePlansStore } from '@/stores'
import { useAuthStore } from '@/stores/auth'
import type { PlanInput, PlanItem } from '@/types'
import type { ArrangementResource } from '@/types/historyV14'
import { canWriteF3, f3Mode } from '@/config/api'
import { addDays, isValidDateString } from '@/utils/date'
import { useVersionedWorkspace, useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { taskStatusLabels } from '@/stores/taskV2'
import ArrangementEditor from '@/components/plans/ArrangementEditor.vue'
import CreateMenu from '@/components/common/CreateMenu.vue'
import TaskTemplatePanel from '@/components/tasks/TaskTemplatePanel.vue'

const appStore = useAppStore()
const plansStore = usePlansStore()
const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const workspace = useVersionedWorkspace()
const executionEnabled = f3Mode !== 'legacy'
const templatesOpen = ref(false)
const executionDate = computed(() => {
  const date = route.query.date
  return typeof date === 'string' && isValidDateString(date) ? date : appStore.currentDate
})
const executionView = ref<'pending' | 'all'>(route.query.view === 'all' ? 'all' : 'pending')
const dayPlan = useWorkspaceQuery(
  () => executionEnabled ? `${executionDate.value}:${executionView.value}` : '',
  () => workspace.dayPlan(executionDate.value, executionView.value),
)
const daySummary = useWorkspaceQuery(
  () => executionEnabled && executionDate.value <= appStore.today ? executionDate.value : '',
  () => workspace.dailySummary(executionDate.value),
)
const dayArrangements = useWorkspaceQuery(() => executionEnabled && canWriteF3 ? executionDate.value : '',
  () => workspace.arrangements(executionDate.value))
const arrangementById = computed(() => new Map(dayArrangements.data.value?.map(row => [row.id, row])))
const due = computed(() => daySummary.data.value?.due_tasks?.flatMap(row =>
  typeof row.id === 'string' && typeof row.title === 'string' ? [{ id: row.id, title: row.title }] : [],
))
const editingArrangement = ref<{ arrangement: ArrangementResource; title: string }>()
let arrangementTrigger: HTMLElement | undefined
watch(() => auth.sessionId, () => {
  editingArrangement.value = undefined
  arrangementTrigger = undefined
  executionView.value = 'pending'
  templatesOpen.value = false
}, { flush: 'sync' })

function selectExecutionDate(date: string) {
  if (isValidDateString(date)) void router.replace({ query: { ...route.query, date } })
}
if (executionEnabled) {
  watch(() => route.query.date, (date) => {
    if (typeof date === 'string' && isValidDateString(date)) appStore.setCurrentDate(date)
  }, { immediate: true, flush: 'sync' })
  watch(() => appStore.currentDate, (date) => {
    if (route.name === 'plans' && date !== route.query.date) selectExecutionDate(date)
  }, { flush: 'sync' })
  watch(() => route.query.view, (view) => { executionView.value = view === 'all' ? 'all' : 'pending' })
  watch(executionView, (view) => {
    if (route.name === 'plans' && (route.query.view === 'all') !== (view === 'all')) {
      void router.replace({ query: { ...route.query, view: view === 'all' ? 'all' : undefined } })
    }
  })
}
function openArrangement(id: string, title: string, event: MouseEvent) {
  const row = arrangementById.value.get(id)
  if (!row || !canWriteF3) return
  editingArrangement.value = { arrangement: row, title }
  arrangementTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
}
function closeArrangement() {
  editingArrangement.value = undefined
  const trigger = arrangementTrigger?.isConnected ? arrangementTrigger : document.getElementById('lifeos-work-date')
  void nextTick(() => trigger?.focus())
}

const plans = computed(() => plansStore.getPlansByDate(appStore.currentDate))
type AssignedTask = { key: string; time?: string | null; kind: 'task'; row: NonNullable<typeof dayPlan.data.value>['tasks'][number] }
type IndependentPlan = { key: string; time?: string | null; kind: 'plan'; row: PlanItem }
type TimelineItem = AssignedTask | IndependentPlan
const timeline = computed<TimelineItem[]>(() => [
  ...(dayPlan.data.value?.tasks.map((row): AssignedTask => ({ key: 'task:' + row.task.id, time: row.time, kind: 'task', row })) ?? []),
  ...plans.value.map((row): IndependentPlan => ({ key: 'plan:' + row.id, time: row.time, kind: 'plan', row })),
].sort((a, b) => (a.time || '24:00').localeCompare(b.time || '24:00')))
const summary = computed(() => plansStore.getDailySummary(appStore.currentDate))
// 明天先睹只读已加载月份的数据；跨月未加载时明确显示暂不可用，不假装为空。
const tomorrow = computed(() => addDays(appStore.currentDate, 1))
const tomorrowReady = computed(() => plansStore.isRecordMonthReady(tomorrow.value))
const tomorrowPlans = computed(() => tomorrowReady.value ? plansStore.getPlansByDate(tomorrow.value) : [])
const ready = computed(() => plansStore.isRecordMonthReady(appStore.currentDate))
const loadError = computed(() => plansStore.getLoadError(appStore.currentDate))
const locked = computed(() => !ready.value || plansStore.writing || Boolean(plansStore.writeRecovery))
const createLocked = computed(() => locked.value || plansStore.creationBlocked)
const { actionError, runAction } = useWriteFeedback(locked)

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
const formLocked = computed(() => editingPlan.value ? locked.value : createLocked.value)
const { actionError: formError, runAction: runFormAction } = useWriteFeedback(formLocked)
const formVersion = ref(0)
const recoveryFormOpen = ref(false)
const formOpen = ref(false)
const formStatus = ref('')
const formArea = ref<HTMLElement | null>(null)
const createButton = ref<HTMLButtonElement | null>(null)
let editTrigger: HTMLElement | null = null

const pendingDeleteId = ref<string | null>(null)
watch(() => Boolean(plansStore.writeRecovery && !plansStore.writing), (needsReview) => {
  if (needsReview) pendingDeleteId.value = null
})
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
  recoveryFormOpen.value = plansStore.canRetryCreate
  formOpen.value = true
  focusForm()
}

/* 总新建菜单跨页过来：?create=1 直接打开新建计划 */
watch(() => route.query.create, (create) => {
  if (create === '1') {
    void nextTick(() => openCreate())
    void router.replace({ query: { ...route.query, create: undefined } })
  }
}, { immediate: true })
function openEdit(event: MouseEvent, plan: PlanItem): void {
  formError.value = ''
  formStatus.value = ''
  editingPlan.value = plan
  editTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  formOpen.value = true
  focusForm()
}

function closeEdit(): void {
  const trigger = editTrigger
  formOpen.value = false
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
  if (sessionId !== previousSessionId) {
    recoveryFormOpen.value = false
    formVersion.value += 1
  }
})

function onFormSubmit(input: PlanInput, expectation: ExpectationDraft): void {
  const id = editingPlan.value?.id
  const ownerId = auth.user?.id
  const date = appStore.currentDate
  formStatus.value = ''
  if (!id) recoveryFormOpen.value = true
  void runFormAction(
    () => id
      ? plansStore.updatePlan(id, input).then((ok) => { if (ok) persistItemSettings('plan', id, expectation, ownerId); return ok })
      : plansStore.addPlan(date, input, (plan) => persistItemSettings('plan', plan.id, expectation, ownerId)),
    () => {
      if (id) {
        if (editingPlan.value?.id === id) {
          closeEdit()
          formStatus.value = '计划已更新。'
        }
      } else {
        recoveryFormOpen.value = false
        formOpen.value = false
        formVersion.value += 1
        if (date === appStore.currentDate) {
          formStatus.value = '计划已添加。'
          focusForm()
        }
      }
    },
  )
}

function planStateLabel(plan: PlanItem): string {
  void settingsVersion.value
  if (plan.done) return '已完成'
  const settings = itemSettings('plan', plan.id)
  if (settings.skipDates.includes(plan.date) || settings.marks[plan.date] === 'skipped') return '例外跳过'
  if (settings.marks[plan.date] === 'missed') return '未完成'
  if (expectActiveOn(settings, plan.date)) return plan.date > appStore.today ? '待预期' : '预期'
  return '待完成'
}

function toggle(planId: string): void {
  void runAction(() => plansStore.togglePlan(planId))
}

function askDelete(event: MouseEvent, planId: string): void {
  actionError.value = ''
  deleteTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  pendingDeleteId.value = planId
}

function askDeleteFromForm(): void {
  const plan = editingPlan.value
  if (!plan) return
  deleteTrigger = editTrigger
  formOpen.value = false
  resetEdit()
  actionError.value = ''
  pendingDeleteId.value = plan.id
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
    <header class="plans__intro">
      <p class="plans__intro-title">把一天，安排得刚刚好</p>
      <p class="plans__intro-note">不必排满，留一点空白给生活。</p>
    </header>
    <template v-if="executionEnabled">
      <Teleport defer to="#workspace-actions">
        <Button class="plans__template-trigger" @click="templatesOpen = true">查看周期模板</Button>
        <CreateMenu label="新建计划" aria-label="新建计划" title="新建" :disabled="createLocked"
          :reco-pages="['plans']"
          :items="[
            { label: '新建计划 — 某个时间要做的事', action: () => openCreate() },
            { label: '新建习惯 — 每天重复的小事', action: () => router.push({ path: '/habits', query: { create: '1' } }) },
          ]" />
      </Teleport>
      <div class="plans__metrics plans__metrics--execution">
        <SectionCard title="今日任务执行" class="plans__stat">
          <template v-if="daySummary.data.value?.task_plan.total != null">
            <p class="plans__stat-value" data-testid="scheduled-completion">{{ daySummary.data.value.task_plan.done }}/{{ daySummary.data.value.task_plan.total }}</p>
            <p v-if="daySummary.data.value.task_plan.unknown_count">{{ daySummary.data.value.task_plan.unknown_count }} 条结果未知</p>
          </template>
          <p v-else class="plans__stat-note">当日计划完成统计暂不可用。</p>
          <p class="plans__stat-note">计划执行日或实际安排，按任务去重</p>
        </SectionCard>
        <SectionCard title="实际完成" class="plans__stat">
          <p v-if="daySummary.data.value" class="plans__stat-value">{{ daySummary.data.value.actual_completion_count.knowledge === 'known'
            ? daySummary.data.value.recorded_task_completions + ' 项' : '未知' }}</p>
          <p v-else class="plans__stat-note">实际完成量暂不可用。</p>
          <p class="plans__stat-note">按实际完成日统计<span v-if="daySummary.data.value?.actual_completion_count.knowledge === 'unknown'"> · 已记录 {{ daySummary.data.value.recorded_task_completions }} 次</span></p>
        </SectionCard>
        <SectionCard title="到期事项" class="plans__stat">
          <p v-if="due" class="plans__stat-value plans__stat-value--due">{{ due.length }} 项</p>
          <p v-else class="plans__stat-note">到期记录暂不可用。</p>
          <p class="plans__stat-note">到期单列，不计入计划完成率</p>
        </SectionCard>
      </div>
      <ArrangementEditor v-if="editingArrangement" :arrangement="editingArrangement.arrangement"
        :task-title="editingArrangement.title" @close="closeArrangement" />
      <BaseModal v-model:open="templatesOpen" title="周期模板" :width="680">
        <TaskTemplatePanel v-if="templatesOpen" :key="auth.sessionId ?? 'guest'" directly-open />
        <template #footer><Button @click="templatesOpen = false">关闭</Button></template>
      </BaseModal>
    </template>
    <WriteRecoveryNotice
      v-if="plansStore.writeRecovery"
      v-bind="plansStore.writeRecovery"
      :busy="plansStore.writing"
      @retry="plansStore.retryWriteRecovery"
      @acknowledge="plansStore.acknowledgeWriteRecovery"
    />
    <WriteRecoveryNotice
      v-if="plansStore.createRecovery"
      v-bind="plansStore.createRecovery"
      :busy="plansStore.writing"
      @retry="plansStore.retryCreateRecovery"
      @acknowledge="plansStore.acknowledgeExpiredCreate"
    />
    <div v-if="ready && !executionEnabled" class="plans__metrics">
      <SectionCard title="当日计划数量" class="plans__stat plans__stat--total">
        <template #action>
          <button ref="createButton" class="btn btn--primary" type="button" :disabled="createLocked" @click="openCreate">
            <BaseIcon :icon="icons.plus" />
            {{ plansStore.canRetryCreate ? '恢复计划创建' : '新建计划' }}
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
      <SectionCard v-if="executionEnabled" title="当日执行" class="plans__execution">
        <template #action>
          <div>
            <BaseSelect v-model="executionView" class="plans__execution-filter" label="安排视图" :options="[
              { value: 'pending', label: '任务 · 待执行' }, { value: 'all', label: '任务 · 全部（含历史）' },
            ]" />
          </div>
        </template>
        <DataLoadNotice v-if="!dayPlan.data.value" :error="dayPlan.error.value" loading-text="正在读取任务安排"
          @retry="dayPlan.retry()" />
        <p v-else-if="!dayPlan.data.value.tasks.length" class="plans__stat-note">这一天没有符合条件的任务安排。<span class="plans__warm">空着也是一种安排，慢慢来。</span></p>
        <DataLoadNotice v-if="!ready" :error="loadError" loading-text="正在加载计划…" @retry="plansStore.loadMonth(appStore.currentDate)" />
        <p v-if="actionError && !pendingDeletePlan" class="plans__error" role="alert">{{ actionError }}</p>
        <p v-if="dayArrangements.error.value" role="alert">{{ dayArrangements.error.value }}</p>
        <ol v-if="timeline.length" class="timeline" aria-label="每日任务安排">
          <li v-for="item in timeline" :key="item.key" class="timeline__item timeline__item--timed"
            :class="{
              'timeline__item--done': item.kind === 'plan' ? item.row.done : item.row.task.outcome === 'completed',
              'timeline__item--doing': item.kind === 'task' && item.row.task.status === 'in_progress',
              'timeline__item--skipped': item.kind === 'task' && item.row.task.outcome === 'skipped',
            }"
            :data-task-id="item.kind === 'task' ? item.row.task.id : undefined"
            :data-search-target="item.kind === 'task' ? `tasks:${item.row.task.id}` : `plans:${item.row.id}`">
            <span class="timeline__time">{{ item.time || '无时刻' }}</span>
            <span class="timeline__marker" aria-hidden="true" />
            <div v-if="item.kind === 'task'" class="plan-row">
              <div class="plan-row__task">
                <RouterLink class="plan-row__title" :to="{ name: 'task-detail', params: { id: item.row.task.id }, query: { from: 'daily', date: executionDate, view: executionView } }">{{ item.row.task.title }}</RouterLink>
                <p>{{ item.row.sources.map(source => source === 'scheduled' ? '计划执行日' : '日程安排').join('、') }}</p>
              </div>
              <div class="plans__item-actions">
                <BaseBadge tone="success">任务</BaseBadge>
                <Button v-if="canWriteF3 && item.row.arrangement_id && arrangementById.has(item.row.arrangement_id)" size="small"
                  :aria-label="`编辑安排 · ${item.row.task.title}`"
                  @click="openArrangement(item.row.arrangement_id, item.row.task.title, $event)">编辑安排</Button>
              </div>
              <span v-if="item.row.task.outcome === 'skipped'" class="plan-row__tag plan-row__tag--exception">已跳过 · 例外</span>
              <BaseBadge v-else :tone="item.row.task.status === 'completed' ? 'success' : item.row.task.status === 'in_progress' ? 'info' : 'neutral'">{{ taskStatusLabels[item.row.task.status] }}</BaseBadge>
            </div>
            <div v-else class="plan-row">
              <button class="plan-row__toggle" type="button" :aria-label="`切换完成 ${item.row.title}`"
                :aria-pressed="item.row.done" :disabled="locked" @click="toggle(item.row.id)">
                <span class="plan-row__check" aria-hidden="true"><BaseIcon v-if="item.row.done" :icon="icons.check" :size="16" /></span>
                <span class="plan-row__title">{{ item.row.title }}</span>
              </button>
              <div class="plans__item-actions plans__item-actions--independent">
                <BaseBadge>独立日程</BaseBadge>
                <Button size="small" :aria-label="`编辑 ${item.row.title}`" :disabled="locked" @click="openEdit($event, item.row)">编辑</Button>
                <Button size="small" danger :aria-label="`删除 ${item.row.title}`" :disabled="locked" @click="askDelete($event, item.row.id)">删除</Button>
              </div>
              <span class="plan-row__tag" :class="item.row.done ? 'plan-row__tag--actual' : 'plan-row__tag--expected'">{{ planStateLabel(item.row) }}</span>
            </div>
          </li>
        </ol>
        <EmptyState v-else-if="ready && dayPlan.data.value" title="这一天还空着" hint="没有独立日程或任务安排，留白也很好；想安排时，右侧就可以添加。" />
      </SectionCard>
      <SectionCard v-else title="计划时间轴">
        <p v-if="actionError && !pendingDeletePlan" class="plans__error plans__timeline-error" role="alert">{{ actionError }}</p>
        <DataLoadNotice v-if="!ready" :error="loadError" loading-text="正在加载计划…" @retry="plansStore.loadMonth(appStore.currentDate)" />
        <template v-else-if="plans.length">
          <p class="plans__timeline-hint">按时间查看安排，完成后可直接标记。</p>
          <div v-for="group in timelineGroups" :key="group.key" class="timeline-group">
            <h4 v-if="group.key === 'untimed'" class="timeline-group__title">未设置时间 · 随心完成</h4>
            <ol class="timeline" :aria-label="group.key === 'timed' ? '按时间安排的计划' : '未设置时间的计划'">
              <li
                v-for="plan in group.items"
                :key="plan.id"
                class="timeline__item"
                :class="{ 'timeline__item--timed': plan.time, 'timeline__item--done': plan.done }"
                :data-search-target="`plans:${plan.id}`"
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
                      <BaseIcon v-if="plan.done" :icon="icons.check" :size="18" />
                    </span>
                    <span class="plan-row__title">{{ plan.title }}</span>
                  </button>
                  <span class="plan-row__tag plan-row__status" :class="plan.done ? 'plan-row__tag--actual' : 'plan-row__tag--expected'">{{ planStateLabel(plan) }}</span>
                  <div class="plan-row__actions">
                    <Button type="text" size="small" :aria-label="`编辑 ${plan.title}`" :disabled="locked" @click="openEdit($event, plan)">
                      <BaseIcon :icon="icons.edit" />
                    </Button>
                    <Button type="text" size="small" :aria-label="`删除 ${plan.title}`" :disabled="locked" @click="askDelete($event, plan.id)">
                      <BaseIcon :icon="icons.delete" />
                    </Button>
                  </div>
                </div>
              </li>
            </ol>
          </div>
        </template>
        <EmptyState v-else title="这一天还空着" hint="点击「新建计划」，先安排一件重要的事就好。" />
      </SectionCard>

      <aside class="plans__aside" aria-label="计划录入与提示">
        <button v-if="executionEnabled && plansStore.canRetryCreate && !recoveryFormOpen" ref="createButton"
          class="btn btn--primary" type="button" :disabled="createLocked" @click="openCreate">恢复计划创建</button>
        <p v-if="formStatus" class="plans__form-status" role="status">{{ formStatus }}</p>
        <BaseModal :open="formOpen" :title="editingPlan ? '编辑计划' : plansStore.canRetryCreate && recoveryFormOpen ? '重新输入原计划内容' : '新建计划'" :width="560"
          @update:open="!$event && closeEdit()">
          <div ref="formArea">
            <PlanFormCard
              v-if="formOpen && (editingPlan || !plansStore.createRecovery || recoveryFormOpen)"
              :key="formVersion"
              :recovering="plansStore.canRetryCreate"
              :independent="executionEnabled"
              :summary="ready ? summary.done + ' / ' + summary.total : undefined"
              :mode="editingPlan ? 'edit' : 'create'"
              :plan="editingPlan"
              :target-date="editingPlan?.date ?? plansStore.pendingCreateDate ?? appStore.currentDate"
              :disabled="formLocked"
              :save-error="formError"
              @submit="onFormSubmit"
              @cancel="closeEdit"
              @delete="askDeleteFromForm"
            />
          </div>
        </BaseModal>
        <SectionCard title="明天先睹" class="plans__tomorrow">
          <p class="plans__tomorrow-date">{{ tomorrow }}</p>
          <p v-if="!tomorrowReady" class="plans__stat-note">明天安排暂不可用。</p>
          <p v-else-if="!tomorrowPlans.length" class="plans__stat-note">明天还没有安排，留一点空白也好。</p>
          <ul v-else class="plans__tomorrow-list" aria-label="明天安排">
            <li v-for="plan in tomorrowPlans" :key="plan.id" :class="{ 'plans__tomorrow-item--done': plan.done }">
              <span class="plans__tomorrow-dot" aria-hidden="true" />
              <span class="plans__tomorrow-title">{{ plan.title }}</span>
              <time v-if="plan.time" :datetime="plan.time">{{ plan.time }}</time>
            </li>
          </ul>
        </SectionCard>
        <SectionCard v-if="executionEnabled" title="到期事项" class="plans__due">
          <DataLoadNotice v-if="daySummary.error.value" :error="daySummary.error.value" loading-text="正在读取到期事项" @retry="daySummary.retry()" />
          <p v-else-if="!due">到期记录暂不可用。</p>
          <p v-else-if="!due.length">这一天没有到期事项，可以安心。</p>
          <ul v-else aria-label="到期事项">
            <li v-for="row in due" :key="row.id">
              <RouterLink :to="{ name: 'task-detail', params: { id: row.id }, query: { from: 'daily', date: executionDate, view: executionView } }">{{ row.title }}</RouterLink>
            </li>
          </ul>
          <p class="plans__stat-note">到期日期与安排日期分别记录。</p>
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
      <p v-if="pendingDeletePlan" class="plans__delete-copy">确认删除「{{ pendingDeletePlan.title }}」？删除后移入回收站，可在回收站恢复。</p>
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
.plans__template-trigger { min-width: 178px; height: 40px; }
.plans__intro { display: grid; gap: 2px; padding: 2px 2px 0; }
.plans__intro-title {
  font-family: 'Songti SC', 'STSong', 'SimSun', serif; font-size: 24px; font-weight: 700;
  letter-spacing: .04em; color: var(--color-text);
}
.plans__intro-note { color: var(--color-text-secondary); font-size: 13px; }
.plans__warm { display: block; margin-top: 4px; }
.plans :deep(.panel-title) { font-family: 'Songti SC', 'STSong', 'SimSun', serif; font-size: 16px; font-weight: 700; letter-spacing: .02em; }
.plan-row__tag {
  display: inline-block; padding: 2px 11px; border-radius: var(--radius-pill);
  font-size: 12px; font-weight: 600; white-space: nowrap; justify-self: end;
}
.plan-row__tag--expected {
  border: 1.5px dashed var(--color-primary); background: transparent; color: var(--color-primary-deep);
}
.plan-row__tag--actual {
  border: 1.5px solid var(--color-primary); background: var(--color-primary); color: var(--color-on-primary);
}
.plan-row__tag--exception {
  border: 1.5px dashed var(--color-amber); background: var(--color-amber-soft); color: var(--color-amber-deep);
}
.timeline__item--doing .plan-row { border-color: var(--color-blue); }
.timeline__item--doing .timeline__marker::after {
  border-color: var(--color-blue); box-shadow: 0 0 0 5px var(--color-blue-soft);
}
.timeline__item--skipped .plan-row {
  border-style: dashed; background: var(--color-surface-2); color: var(--color-text-secondary);
}
.timeline__item--skipped .timeline__marker::after {
  border-style: dashed; border-color: var(--color-amber); box-shadow: none; background: transparent;
}
.plans__metrics.plans__metrics--execution { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.plans__metrics--execution .plans__stat { min-height: 125px; padding: 16px 19px; }
.plans__metrics--execution .plans__stat :deep(.panel-head) { min-height: unset; margin-bottom: 13px; }
.plans__metrics--execution .plans__stat :deep(.panel-title) { color: var(--color-text-secondary); font-size: 13px; font-weight: 400; }
.plans__metrics--execution .plans__stat-value { color: var(--color-primary-deep); }
.plans__metrics--execution .plans__stat-value--due { color: var(--color-blue-deep); }
.plans__execution :deep(.panel-head) { padding-bottom: 10px; border-bottom: 1px solid var(--color-line); }
.plans__execution-filter { width: 198px; }
.plans__execution .timeline__item { grid-template-columns: 68px 14px minmax(0, 1fr); column-gap: 14px; }
.plans__execution .plan-row { min-height: 70px; align-items: center; }
.plans__execution .timeline__item--done .plan-row { background: var(--color-completed-surface); border-color: var(--color-line); }
.plans__execution .plan-row__toggle[aria-pressed='true'] .plan-row__check { color: var(--color-on-primary); background: var(--color-primary); }
.plans__item-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
@media (hover: hover) {
  .plans__item-actions--independent .ant-btn { opacity: 0; }
  .plan-row:hover .plans__item-actions--independent .ant-btn,
  .plan-row:focus-within .plans__item-actions--independent .ant-btn { opacity: 1; }
}
.plan-row__task a, .plans__due a { color: var(--color-primary-deep); font-weight: 600; }
.plan-row__task p { color: var(--color-text-secondary); font-size: var(--font-size-xs); }
.plans__due ul { display: grid; gap: 8px; list-style: none; margin: 0; padding: 0; }
.plans__due li { padding: 10px 12px; background: var(--color-blue-soft); border: 1px solid var(--color-line-soft); border-radius: var(--radius-md); overflow-wrap: anywhere; }
.plans__due .plans__stat-note { margin-top: 20px; }
.plans__aside :deep(.editor-form), .plans :deep(.panel) { border-radius: var(--radius-lg); box-shadow: none; }
.plans__aside :deep(.editor-form__actions .ant-btn-primary) { width: 100%; min-height: 40px; }
.plans {
  container-type: inline-size;
}

.plans,
.plans__metrics,
.plans__grid,
.plans__aside {
  display: grid;
  gap: 16px;
}
.plans :deep(.panel) { padding: 18px; border-radius: 18px; border-color: var(--color-line-soft); box-shadow: 0 2px 10px rgba(16, 24, 40, 0.05); }
.plans__stat {
  background: linear-gradient(135deg, var(--color-surface), color-mix(in srgb, var(--color-primary-soft) 42%, var(--color-surface)));
}
.plans__tomorrow-date { color: var(--color-primary-deep); font-weight: 650; font-variant-numeric: tabular-nums; }
.plans__tomorrow-list { display: grid; gap: 8px; margin: 12px 0 0; padding: 0; list-style: none; }
.plans__tomorrow-list li {
  display: flex; align-items: center; gap: 10px; padding: 10px 12px;
  background: var(--color-surface-2); border: 1px solid var(--color-line-soft); border-radius: var(--radius-md);
  overflow-wrap: anywhere;
}
.plans__tomorrow-dot { flex: none; width: 9px; height: 9px; border-radius: 50%; border: 2px solid var(--color-primary); background: var(--color-surface); }
.plans__tomorrow-item--done { background: var(--color-completed-surface); color: var(--color-text-secondary); }
.plans__tomorrow-item--done .plans__tomorrow-dot { background: var(--color-primary); }
.plans__tomorrow-title { min-width: 0; font-weight: 550; }
.plans__tomorrow-list time { margin-inline-start: auto; color: var(--color-text-secondary); font-size: var(--font-size-sm); font-variant-numeric: tabular-nums; }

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
  grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr);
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
  width: 11px;
  height: 11px;
  background: var(--color-surface);
  border: 2px solid var(--color-primary);
  border-radius: var(--radius-pill);
  box-shadow: 0 0 0 4px var(--color-primary-soft);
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
  padding: 14px 16px;
  background: linear-gradient(135deg, var(--color-surface), color-mix(in srgb, var(--color-primary-soft) 28%, var(--color-surface)));
  border: var(--border-width) solid var(--color-line-soft);
  border-radius: 18px;
  transition: border-color var(--motion-fast) var(--motion-ease), box-shadow var(--motion-fast) var(--motion-ease);
}
.plan-row:hover, .plan-row:focus-within { border-color: var(--color-primary-border); box-shadow: var(--shadow-sm); }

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

.plan-row__title { max-width: min(100%, 28em); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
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
  .plans__metrics.plans__metrics--execution { grid-template-columns: minmax(0, 1fr); }
  .plans__execution .timeline__item { grid-template-columns: 44px 10px minmax(0, 1fr); column-gap: 6px; }
  .plan-row__task { grid-column: 1 / -1; }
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
