<script setup lang="ts">
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import { Button, message as toast } from 'ant-design-vue'
import BaseIcon from '@/components/common/BaseIcon.vue'
import { icons } from '@/assets/icons'
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { canWriteF3 } from '@/config/api'
import SectionCard from '@/components/common/SectionCard.vue'
import PlanningDetail from '@/components/planning/PlanningDetail.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import PlanningRelationPanel from '@/components/planning/PlanningRelationPanel.vue'
import PlanningProgress from '@/components/planning/PlanningProgress.vue'
import PlanningCreateDialog from '@/components/planning/PlanningCreateDialog.vue'
import PlanningEditDialog from '@/components/planning/PlanningEditDialog.vue'
import { useFormSubmission } from '@/composables/useFormSubmission'
import { editFieldChanges, useEditConflict } from '@/composables/useEditConflict'
import { useFormFieldFeedback } from '@/composables/useFormFieldFeedback'
import { businessDate, isValidDateString } from '@/utils/date'
import { useRelationCandidates } from '@/composables/useRelationCandidates'
import { planningChildPageSize, usePlanningChildFocus } from '@/composables/usePlanningChildFocus'
import { useGoalsStore } from '@/stores/goals'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { taskStatusLabels } from '@/stores/taskV2'
import { useAuthStore } from '@/stores/auth'
import { useOperationRecovery } from '@/stores/operationRecovery'
import { useVersionedCache } from '@/stores/versionedCache'
import { useWorkspaceQuery, workspaceError } from '@/stores/versionedWorkspace'
import type { CoreAction, GoalResource, MilestoneResource, GoalEdit } from '@/types/planning'
import type { TaskResourceV2 } from '@/types/taskV2'

const store = useGoalsStore()
const route = useRoute()
const auth = useAuthStore()
const { findTasks, findHabits, findPlans } = useRelationCandidates()
const recovery = useOperationRecovery()
const cache = useVersionedCache()
const plans = useLongTermPlansStore()
const id = computed(() => String(route.params.id))
const editOpen = ref(false)
const { data: entity, error, retry } = useWorkspaceQuery(() => id.value, () => store.detail(id.value), () => editOpen.value)
const ready = () => entity.value?.id === id.value ? id.value : ''
const progress = useWorkspaceQuery(ready, () => store.progress(id.value))
const offset = ref(0)
const children = useWorkspaceQuery(
  () => ready() ? JSON.stringify([id.value, offset.value]) : '',
  () => store.milestones(id.value, offset.value),
)
const {
  list: milestonesList, matched: createdMilestone, error: milestoneLocationError, locate: locateMilestone, retry: retryMilestoneLocation,
} = usePlanningChildFocus('focusMilestone', ready, offset, store.milestones, () => children.data.value)
function milestoneCreated(child: string) {
  toast.success('里程碑已创建')
  void locateMilestone(child)
}
const categories = useWorkspaceQuery(() => ready() ? 'categories' : '', plans.categories)
const goalsPlans = useWorkspaceQuery(ready, () => store.edges('goal-plans', id.value))
const taskEdges = useWorkspaceQuery(ready, () => store.edges('goal-tasks', id.value))
const habitEdges = useWorkspaceQuery(ready, () => store.edges('goal-habits', id.value))
const milestoneId = ref('')
const milestoneEdges = useWorkspaceQuery(() => ready() ? milestoneId.value : '', () => store.edges('milestone-plans', milestoneId.value))
const linkedPlans = computed(() => goalsPlans.data.value?.flatMap(row => 'plan_id' in row && row.plan_id
  ? [{ id: row.plan_id, name: row.name, status: row.status, to: { name: 'plan-detail', params: { id: row.plan_id } } }] : []))
const milestonePlans = computed(() => milestoneEdges.data.value?.flatMap(row => 'plan_id' in row && row.plan_id
  ? [{ id: row.plan_id, name: row.name, status: row.status, to: { name: 'plan-detail', params: { id: row.plan_id } } }] : []))
const linkedTasks = computed(() => taskEdges.data.value?.flatMap(row => 'task_id' in row && row.task_id ? [{
  id: row.task_id, name: row.name, status: taskStatusLabels[row.status as TaskResourceV2['status']] ?? row.status,
  phaseId: 'phase_id' in row ? row.phase_id : undefined,
  to: { name: 'task-detail', params: { id: row.task_id }, query: { from: 'goal', sourceId: id.value } },
}] : []))
const linkedHabits = computed(() => habitEdges.data.value?.flatMap(row => row.habit_id ? [{
  id: row.habit_id, name: row.name, status: row.status, phaseId: 'phase_id' in row ? row.phase_id : undefined,
}] : []))
type Row = GoalResource | MilestoneResource
const editing = ref<Row>()
const draft = reactive({ name: '', description: '', category: '', start: '', end: '', kind: '', position: 0 as number | null })
const { busy: saving, run: submitForm } = useFormSubmission(() => editing.value)
const message = ref('')
const newer = ref<Row>()
const verifyPending = ref(false)
const review = useEditConflict(() => editing.value && editFields(editing.value), draft,
  () => newer.value && editFields(newer.value))
let editTrigger: HTMLElement | undefined
let actionTrigger: HTMLElement | undefined
const restoreEditFocus = () => editTrigger?.focus()
const restoreActionFocus = () => actionTrigger?.focus()
const labels: Record<string, string> = {
  start: '开始', pause: '暂停', archive: '归档', resume: '恢复', evaluate: '评估完成条件',
  confirm: '确认完成', decline: '拒绝完成', snooze: '稍后提醒', reopen: '重开',
}
function editFields(row: Row): typeof draft {
  return {
    name: row.name, description: row.description ?? '',
    category: 'category_id' in row ? row.category_id ?? '' : '',
    start: 'start_date' in row ? row.start_date ?? '' : '',
    end: 'target_date' in row ? row.target_date ?? '' : row.expected_on ?? '',
    kind: 'time_type' in row ? row.time_type : '',
    position: 0,
  }
}
function openEditor(row: Row, event: MouseEvent) {
  if (!canWriteF3) return
  editTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
  editing.value = row
  newer.value = undefined
  message.value = ''
  verifyPending.value = false
  Object.assign(draft, editFields(row))
  editOpen.value = true
}
async function save() {
  const row = editing.value
  if (!canWriteF3 || !row || saving.value || verifyPending.value) return
  const fields = editFieldChanges(editFields(row), draft)
  if (!Object.keys(fields).length) { editOpen.value = false; return }
  await submitForm(async (isCurrent) => {
    message.value = ''
    const common = { expected_revision: row.revision, name: fields.name, description: fields.description === '' ? null : fields.description }
    const end = fields.end === '' ? null : fields.end
    try {
      const result = 'category_id' in row
        ? await store.edit(row.id, { ...common, time_type: fields.kind as GoalEdit['time_type'], target_date: end,
          start_date: fields.start, category_id: fields.category === '' ? null : fields.category })
        : await store.editMilestone(row.id, { ...common, expected_on: end })
      if (!isCurrent()) return
      if (result.kind === 'confirmed') editOpen.value = false
      else {
        message.value = workspaceError(result.error)
        if (result.kind === 'unconfirmed') {
          verifyPending.value = true
          newer.value = result.observed
        }
      }
    } catch (failure) { if (isCurrent()) message.value = workspaceError(failure) }
  })
}
async function reread() {
  const row = editing.value
  if (!row || !editOpen.value) return
  await submitForm(async isCurrent => {
    try {
      const current = await ('category_id' in row ? store.detail(row.id) : store.milestone(row.id))
      if (isCurrent()) newer.value = current
    } catch (failure) { if (isCurrent()) message.value = workspaceError(failure) }
  })
}
function acceptLatest(choice?: 'mine' | 'server') {
  if (!newer.value || !review.apply(choice)) return
  editing.value = newer.value
  verifyPending.value = false
  newer.value = undefined
  message.value = ''
}
const action = ref<{ row: Row; name: string }>()
const actionOpen = ref(false)
const remindOn = ref('')
const actionError = ref('')
const reminder = useFormFieldFeedback<'date'>()
const { id: reminderId, errors: reminderErrors } = reminder
const reminderErrorId = reminderId('date') + '-error'
const commandPending = computed(() => ['sending', 'checking', 'unknown', 'replayable'].includes(recovery.state.kind))
function choose(row: Row, name: string, event: MouseEvent) {
  if (!canWriteF3 || commandPending.value || !row.available_actions.includes(name) || !labels[name]) return
  actionTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
  action.value = { row, name }
  remindOn.value = ''
  actionError.value = ''
  reminder.reset()
  actionOpen.value = true
}
async function command() {
  if (!canWriteF3 || !action.value || commandPending.value) return
  const { row, name } = action.value
  const current = 'category_id' in row ? entity.value : children.data.value?.find(item => item.id === row.id)
  if (!current || current.revision !== row.revision || !current.available_actions.includes(name)) {
    actionError.value = '记录版本已变化，请重新选择操作。'
    return
  }
  if (name === 'snooze') {
    const date = remindOn.value
    if (reminder.isInputInvalid('date') || (date && !isValidDateString(date))) {
      reminder.show({ date: '请选择有效的提醒日期。' })
      return
    }
    if (date && date <= businessDate()) {
      reminder.show({ date: '提醒日期须晚于今天' })
      return
    }
  }
  const owner = auth.sessionId
  const body = { operation_id: crypto.randomUUID(), expected_revision: row.revision }
  const input = { ...body, action: name as CoreAction['action'], ...(name === 'snooze' && remindOn.value ? { remind_on: remindOn.value } : {}) }
  if ('category_id' in row) await store.action(row.id, input)
  else if (name === 'confirm' || name === 'reopen') await store.milestoneAction(row.id, { ...body, action: name })
  if (owner !== auth.sessionId) return
  if ((recovery.state.kind as string) === 'rejected' && 'error' in recovery.state) {
    actionError.value = workspaceError(recovery.state.error)
    cache.invalidate({ kind: 'goal' })
  } else actionOpen.value = false
}
watch([id, () => auth.sessionId], () => {
  editOpen.value = false; editing.value = undefined; newer.value = undefined
  actionOpen.value = false; action.value = undefined; offset.value = 0
  milestoneId.value = ''
}, { flush: 'sync' })
</script>

<template>
  <PlanningDetail :title="entity?.name"
    :subtitle="entity ? '目标 · ' + entity.start_date + ' 开始 · 目标日期 ' + (entity.target_date ?? '未设置') : undefined">
    <template #back>
      <RouterLink class="planning-detail__back" :to="{ name: 'goals', query: route.query.from === 'catalog' ? { status: route.query.status, page: route.query.page, focus: id } : undefined }">
        <BaseIcon :icon="icons.previous" />返回目标列表
      </RouterLink>
    </template>
  <DataLoadNotice v-if="!entity" :error="error" loading-text="正在加载目标" @retry="retry" />
  <div v-else :key="`${auth.sessionId}:${id}`" class="detail">
    <RouterLink class="detail__history" :to="{ name: 'history', query: { kind: 'goals', id } }">查看冻结进度趋势</RouterLink>
    <DataLoadNotice v-if="error" :error="error" loading-text="正在读取最新目标" @retry="retry" />
    <SectionCard title="目标进度">
    <PlanningProgress v-if="progress.data.value" inline :progress="progress.data.value"
      note="里程碑阈值只计实际完成，预期不计入。" />
    <DataLoadNotice v-else :error="progress.error.value" loading-text="正在加载进度" @retry="progress.retry()" />

      <p class="detail__desc">{{ entity.description }}</p>
      <div class="detail__facts">
        <p class="detail__fact--accent">状态：{{ taskStatusLabels[entity.life] }}<span v-if="entity.confirmation === 'pending'"> · 待确认完成</span><span v-if="entity.confirmation === 'completed'"> · 已确认完成</span></p>
        <p v-if="entity.needs_review">待复查</p>
        <p>开始：{{ entity.start_date }} · 目标日期：{{ entity.target_date ?? '未设置' }}</p>
        <p v-if="entity.confirmation_eligible">可评估完成条件</p>
      </div>
      <div v-if="canWriteF3" class="controls">
        <button type="button" @click="openEditor(entity, $event)">编辑目标</button>
        <template v-for="item in entity.available_actions" :key="item">
          <button v-if="labels[item]" type="button" :disabled="commandPending" @click="choose(entity, item, $event)">{{ labels[item] }}</button>
        </template>
      </div>
    </SectionCard>
    <SectionCard title="里程碑">
      <template v-if="canWriteF3" #action>
        <PlanningCreateDialog kind="milestone" :parent="entity" @created="milestoneCreated" />
      </template>
      <p v-if="milestoneLocationError" class="detail__alert" role="alert">{{ milestoneLocationError }}
        <button type="button" @click="retryMilestoneLocation">重新定位</button>
      </p>
      <DataLoadNotice v-if="!children.data.value" :error="children.error.value" loading-text="正在加载里程碑" @retry="children.retry()" />
      <p v-else-if="!children.data.value.length" class="detail__empty">还没有里程碑，走到哪一步再标记也不迟。阈值只计实际完成，预期不计入。</p>
      <ul v-else ref="milestonesList" class="child-list">
        <li v-for="item in children.data.value" :key="item.id" :data-child-id="item.id" class="child-card"
          :class="{ 'child-card--done': item.completed }"
          :data-newly-created="createdMilestone === item.id" tabindex="-1">
          <div class="child-card__head"><strong>{{ item.name }}</strong><span class="child-card__state">{{ item.completed ? '已完成' : '未完成' }}</span></div>
          <p class="child-card__meta">预计日期：{{ item.expected_on ?? '未设置' }}</p>
          <div class="controls">
            <button type="button" @click="milestoneId = item.id">查看里程碑关联</button>
            <template v-if="canWriteF3">
              <button type="button" @click="openEditor(item, $event)">编辑里程碑</button>
              <template v-for="actionName in item.available_actions" :key="actionName">
                <button v-if="labels[actionName]" type="button" :disabled="commandPending" @click="choose(item, actionName, $event)">{{ labels[actionName] }}</button>
              </template>
            </template>
          </div>
        </li>
      </ul>
      <div class="controls detail__pager">
        <button type="button" :disabled="offset === 0" @click="offset -= planningChildPageSize">上一页</button>
        <button type="button" :disabled="children.data.value?.length !== planningChildPageSize" @click="offset += planningChildPageSize">下一页</button>
      </div>
    </SectionCard>
    <PlanningEditDialog v-if="canWriteF3 && editing" v-model:open="editOpen"
      :kind="'category_id' in editing ? 'goal' : 'milestone'" :draft="draft" :parent-name="entity.name"
      :categories="categories.data.value" :draft-key="`planning:edit:${editing.id}`" :saving="saving" :verify-pending="verifyPending" :error="message"
      :latest="newer" :conflicts="review.conflicts.value" @reread="reread" @accept="acceptLatest"
      @edit="Object.assign(draft, $event)" @save="save" @after-close="restoreEditFocus" />
    <template v-if="canWriteF3">
      <BaseModal v-model:open="actionOpen" :title="action ? labels[action.name] ?? '操作' : '操作'"
        :mask-closable="false" :after-close="restoreActionFocus">
        <p v-if="reminderErrors.date || actionError" :id="reminderErrorId" role="alert">{{ reminderErrors.date || actionError }}</p>
        <BaseDatePicker v-if="action?.name === 'snooze'" :id="reminderId('date')" v-model="remindOn" label="提醒日期"
          :invalid="Boolean(reminderErrors.date)" :described-by="reminderErrors.date ? reminderErrorId : undefined"
          @input-validity="reminder.inputValidity('date', $event)" />
        <button type="button" :disabled="commandPending" @click="command">确认操作</button>
      </BaseModal>
      <p class="detail__recovery" v-if="['unknown', 'replayable'].includes(recovery.state.kind) && (recovery.matches('goals', id)
        || children.data.value?.some(row => recovery.matches('milestones', row.id)))" role="status">
        操作结果待核对 <button type="button" @click="recovery.recheck()">查询收据</button>
        <button v-if="recovery.state.kind === 'replayable'" type="button" @click="recovery.replay()">重试原操作</button>
      </p>
    </template>
  </div>
    <template #aside>
      <div v-if="entity" :key="auth.sessionId + ':' + id" class="detail">
    <PlanningRelationPanel v-if="milestoneId" :key="milestoneId" :scope="milestoneId" title="里程碑关联计划" entity-label="长期计划" :rows="milestonePlans"
      :read-error="milestoneEdges.error.value" :load-options="findPlans"
      :change="(target, linked) => store.relation('milestone-plans', milestoneId, target, linked)" />
    <PlanningRelationPanel :scope="id" title="关联长期计划" entity-label="长期计划" :rows="linkedPlans" :read-error="goalsPlans.error.value" :load-options="findPlans"
      :change="(target, linked) => store.relation('goal-plans', id, target, linked)" />
    <PlanningRelationPanel :scope="id" title="关联任务" entity-label="任务" :rows="linkedTasks" :read-error="taskEdges.error.value" :load-options="findTasks"
      :change="(target, linked) => store.relation('goal-tasks', id, target, linked)" />
    <PlanningRelationPanel :scope="id" title="关联习惯" entity-label="习惯" :rows="linkedHabits" :read-error="habitEdges.error.value" :load-options="findHabits"
      :change="(target, linked) => store.relation('goal-habits', id, target, linked)" />

      </div>
    </template>
  </PlanningDetail>
</template>

<style scoped>
.detail { display: grid; gap: 16px; overflow-wrap: anywhere; }
.detail__history {
  justify-self: start; padding: 6px 14px; border: 1px solid var(--color-primary-border); border-radius: var(--radius-pill);
  background: var(--color-completed-surface); color: var(--color-primary-deep); font-size: var(--font-size-sm); font-weight: 600;
}
.detail__history:hover { background: var(--color-primary-soft); }
.detail__desc { margin-top: 14px; color: var(--color-text-secondary); line-height: 1.7; }
.detail__desc:empty { display: none; }
.detail__facts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }
.detail__facts > p, .detail__facts > span {
  padding: 5px 12px; border: 1px solid var(--color-line-soft); border-radius: var(--radius-pill);
  background: var(--color-surface-2); color: var(--color-text-secondary); font-size: var(--font-size-sm);
}
.detail__facts .detail__fact--accent { border-color: var(--color-primary-border); background: var(--color-primary-soft); color: var(--color-primary-deep); font-weight: 600; }
.controls { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
.child-list { position: relative; display: grid; gap: 12px; }
.child-card {
  position: relative; padding: 18px 20px 18px 42px; border: 1px solid var(--color-line-soft); border-radius: 20px;
  box-shadow: 0 4px 16px rgba(var(--color-overlay-rgb), 0.05);
  background: linear-gradient(135deg, var(--color-surface), color-mix(in srgb, var(--color-primary-soft) 30%, var(--color-surface)));
  transition: border-color var(--motion-fast) var(--motion-ease), box-shadow var(--motion-fast) var(--motion-ease);
}
.child-card:hover, .child-card:focus-within { border-color: var(--color-primary-border); box-shadow: var(--shadow-sm); }
.child-card::before {
  content: ''; position: absolute; left: 18px; top: 22px; width: 11px; height: 11px; border-radius: 50%;
  border: 2px solid var(--color-primary); background: var(--color-surface);
}
.child-card:not(:last-child)::after {
  content: ''; position: absolute; left: 23px; top: 38px; bottom: -14px; width: 1px; background: var(--color-line-strong);
}
.child-card--done { background: var(--color-completed-surface); }
.child-card--done::before { background: var(--color-primary); }
.child-card__head { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; }
.child-card__head strong { font-size: 16px; }
.child-card__state {
  padding: 2px 10px; border-radius: var(--radius-pill); background: var(--color-surface-3);
  color: var(--color-text-secondary); font-size: var(--font-size-xs); font-weight: 600;
}
.child-card--done .child-card__state { background: var(--color-primary-soft); color: var(--color-primary-deep); }
.child-card__meta { margin-top: 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); font-variant-numeric: tabular-nums; }
.child-card .controls { margin-top: 12px; }
.detail__empty, .detail__toggle { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.detail__toggle { display: inline-flex; align-items: center; gap: 8px; margin-bottom: 12px; cursor: pointer; }
.detail__toggle input { accent-color: var(--color-primary-deep); }
.detail__pager { justify-content: flex-end; }
.detail__alert { color: var(--color-danger-deep); }
.detail__recovery {
  padding: 14px 18px; border: 1px solid var(--color-amber); border-radius: 20px;
  background: var(--color-amber-soft); color: var(--color-amber-deep);
}
@media (max-width: 560px) { .child-card { padding: 14px 14px 14px 36px; } }
</style>
