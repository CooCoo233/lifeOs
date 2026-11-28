<script setup lang="ts">
import BaseDatePicker from '@/components/common/BaseDatePicker.vue'
import BaseSelect from '@/components/common/BaseSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { canWriteF3 } from '@/config/api'
import SectionCard from '@/components/common/SectionCard.vue'
import PlanningDetail from '@/components/planning/PlanningDetail.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import PlanningRelationPanel from '@/components/planning/PlanningRelationPanel.vue'
import PlanningProgress from '@/components/planning/PlanningProgress.vue'
import { useFormSubmission, validateFormName } from '@/composables/useFormSubmission'
import { useRelationCandidates } from '@/composables/useRelationCandidates'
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
const categories = useWorkspaceQuery(() => ready() ? 'categories' : '', plans.categories)
const goalsPlans = useWorkspaceQuery(ready, () => store.edges('goal-plans', id.value))
const taskEdges = useWorkspaceQuery(ready, () => store.edges('goal-tasks', id.value))
const habitEdges = useWorkspaceQuery(ready, () => store.edges('goal-habits', id.value))
const milestoneId = ref('')
const milestoneEdges = useWorkspaceQuery(() => ready() ? milestoneId.value : '', () => store.edges('milestone-plans', milestoneId.value))
const linkedPlans = computed(() => goalsPlans.data.value?.flatMap(row => 'plan_id' in row && row.plan_id
  ? [{ id: row.plan_id, name: row.name, to: { name: 'plan-detail', params: { id: row.plan_id } } }] : []))
const milestonePlans = computed(() => milestoneEdges.data.value?.flatMap(row => 'plan_id' in row && row.plan_id
  ? [{ id: row.plan_id, name: row.name, to: { name: 'plan-detail', params: { id: row.plan_id } } }] : []))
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
const draft = reactive({ name: '', description: '', category: '', start: '', end: '', kind: '', position: 0 })
const { busy: saving, run: submitForm } = useFormSubmission(() => editing.value)
const message = ref('')
const newer = ref<Row>()
const verifyPending = ref(false)
let editTrigger: HTMLElement | undefined
let actionTrigger: HTMLElement | undefined
const restoreEditFocus = () => editTrigger?.focus()
const restoreActionFocus = () => actionTrigger?.focus()
const labels: Record<string, string> = {
  start: '开始', pause: '暂停', archive: '归档', resume: '恢复', evaluate: '评估完成条件',
  confirm: '确认完成', decline: '拒绝完成', snooze: '稍后提醒', reopen: '重开',
}
function openEditor(row: Row, event: MouseEvent) {
  if (!canWriteF3) return
  editTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
  editing.value = row
  newer.value = undefined
  message.value = ''
  verifyPending.value = false
  Object.assign(draft, {
    name: row.name, description: row.description ?? '',
    category: 'category_id' in row ? row.category_id ?? '' : '',
    start: 'start_date' in row ? row.start_date ?? '' : '',
    end: 'target_date' in row ? row.target_date ?? '' : row.expected_on ?? '',
    kind: 'time_type' in row ? row.time_type : '',
    position: 'position' in row ? row.position : 0,
  })
  editOpen.value = true
}
async function save() {
  const row = editing.value
  if (!canWriteF3 || !row || saving.value || verifyPending.value) return
  const invalidName = validateFormName(draft.name, '名称')
  if (invalidName) { message.value = invalidName; return }
  await submitForm(async (isCurrent) => {
    message.value = ''
    const common = { expected_revision: row.revision, name: draft.name }
    try {
      const result = 'category_id' in row
        ? await store.edit(row.id, { ...common, time_type: draft.kind as GoalEdit['time_type'], target_date: draft.end || null,
          description: draft.description || null, start_date: draft.start, category_id: draft.category || null })
        : await store.editMilestone(row.id, { ...common, description: draft.description || null, expected_on: draft.end || null })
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
  if (!row) return
  try {
    const current = await ('category_id' in row ? store.detail(row.id) : store.milestone(row.id))
    if (row === editing.value) newer.value = current
  } catch (failure) { if (row === editing.value) message.value = workspaceError(failure) }
}
const action = ref<{ row: Row; name: string }>()
const actionOpen = ref(false)
const remindOn = ref('')
const actionError = ref('')
const commandPending = computed(() => ['sending', 'checking', 'unknown', 'replayable'].includes(recovery.state.kind))
function choose(row: Row, name: string, event: MouseEvent) {
  if (!canWriteF3 || commandPending.value || !row.available_actions.includes(name) || !labels[name]) return
  actionTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
  action.value = { row, name }
  remindOn.value = ''
  actionError.value = ''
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
      <RouterLink :to="{ name: 'goals', query: route.query.from === 'catalog' ? { status: route.query.status, page: route.query.page, focus: id } : undefined }">
        <span aria-hidden="true">‹ </span>返回目标列表
      </RouterLink>
    </template>
  <DataLoadNotice v-if="!entity" :error="error" loading-text="正在加载目标" @retry="retry" />
  <div v-else :key="`${auth.sessionId}:${id}`" class="detail">
    <RouterLink :to="{ name: 'history', query: { kind: 'goals', id } }">查看冻结进度趋势</RouterLink>
    <DataLoadNotice v-if="error" :error="error" loading-text="正在读取最新目标" @retry="retry" />
    <SectionCard title="目标进度">
    <PlanningProgress v-if="progress.data.value" inline :progress="progress.data.value" />
    <DataLoadNotice v-else :error="progress.error.value" loading-text="正在加载进度" @retry="progress.retry()" />

      <p>{{ entity.description }}</p>
      <p>状态：{{ taskStatusLabels[entity.life] }}<span v-if="entity.confirmation === 'pending'"> · 待确认完成</span><span v-if="entity.confirmation === 'completed'"> · 已确认完成</span></p>
      <p v-if="entity.needs_review">待复查</p>
      <p>开始：{{ entity.start_date }} · 目标日期：{{ entity.target_date ?? '未设置' }}</p>
      <p v-if="entity.confirmation_eligible">可评估完成条件</p>
      <div v-if="canWriteF3" class="controls">
        <button type="button" @click="openEditor(entity, $event)">编辑目标</button>
        <template v-for="item in entity.available_actions" :key="item">
          <button v-if="labels[item]" type="button" :disabled="commandPending" @click="choose(entity, item, $event)">{{ labels[item] }}</button>
        </template>
      </div>
    </SectionCard>
    <SectionCard title="里程碑">
      <DataLoadNotice v-if="!children.data.value" :error="children.error.value" loading-text="正在加载里程碑" @retry="children.retry()" />
      <p v-else-if="!children.data.value.length">没有里程碑</p>
      <ul v-else>
        <li v-for="item in children.data.value" :key="item.id">
          <strong>{{ item.name }}</strong> · <span>{{ item.completed ? '已完成' : '未完成' }}</span>
          <p>预计日期：{{ item.expected_on ?? '未设置' }}</p>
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
      <div class="controls">
        <button type="button" :disabled="offset === 0" @click="offset -= 50">上一页</button>
        <button type="button" :disabled="children.data.value?.length !== 50" @click="offset += 50">下一页</button>
      </div>
    </SectionCard>
    <BaseModal v-if="canWriteF3" v-model:open="editOpen"  :title="editing && 'category_id' in editing ? '编辑目标' : '编辑里程碑'" :mask-closable="false" :after-close="restoreEditFocus">
      <form v-if="editing" class="editor" @submit.prevent="save">
        <label>名称 <input v-model="draft.name" required maxlength="40" /></label>
        <label>描述 <textarea v-model="draft.description" maxlength="60" /></label>
        <BaseDatePicker v-model="draft.start" label="开始日期" v-if="'start_date' in editing" />
        <BaseDatePicker v-model="draft.end" label="目标或预计日期" />
        <BaseSelect v-if="'category_id' in editing" show-label v-model="draft.kind" label="类别" :options="[{ value: 'long', label: '长期' }, { value: 'short', label: '短期' }, { value: 'custom', label: '自定义' }]" />
        <BaseSelect v-if="'category_id' in editing" show-label v-model="draft.category" label="分类" :disabled="!categories.data.value" :options="[
            { value: '', label: '无分类' },
            ...(draft.category && !categories.data.value?.some(item => item.id === draft.category) ? [{ value: draft.category, label: '原分类' }] : []),
            ...(categories.data.value ?? []).map(item => ({ value: item.id, label: item.name })),
          ]" />
        <p v-if="message" role="alert">{{ message }}</p>
        <p v-if="newer">已读取最新记录「{{ newer.name }}」（版本 {{ newer.revision }}）。草稿已保留。</p>
        <button v-if="newer && verifyPending" type="button" @click="editing = newer; verifyPending = false; newer = undefined">用当前草稿继续编辑</button>
        <button v-else-if="verifyPending" type="button" @click="reread">读取最新版本</button>
        <button type="submit" :disabled="saving || verifyPending">保存</button>
      </form>
    </BaseModal>
    <template v-if="canWriteF3">
      <BaseModal v-model:open="actionOpen" :title="action ? labels[action.name] ?? '操作' : '操作'"
        :mask-closable="false" :after-close="restoreActionFocus">
        <p v-if="actionError" role="alert">{{ actionError }}</p>
        <BaseDatePicker v-model="remindOn" label="提醒日期" v-if="action?.name === 'snooze'" />
        <button type="button" :disabled="commandPending" @click="command">确认操作</button>
      </BaseModal>
      <p v-if="['unknown', 'replayable'].includes(recovery.state.kind) && (recovery.matches('goals', id)
        || children.data.value?.some(row => recovery.matches('milestones', row.id)))" role="status">
        操作结果待核对 <button type="button" @click="recovery.recheck()">查询收据</button>
        <button v-if="recovery.state.kind === 'replayable'" type="button" @click="recovery.replay()">重试原操作</button>
      </p>
    </template>
  </div>
    <template #aside>
      <div v-if="entity" :key="auth.sessionId + ':' + id" class="detail">
    <PlanningRelationPanel v-if="milestoneId" :key="milestoneId" :scope="milestoneId" title="里程碑关联计划" :rows="milestonePlans"
      :read-error="milestoneEdges.error.value" :load-options="findPlans"
      :change="(target, linked) => store.relation('milestone-plans', milestoneId, target, linked)" />
    <PlanningRelationPanel :scope="id" title="关联长期计划" :rows="linkedPlans" :read-error="goalsPlans.error.value" :load-options="findPlans"
      :change="(target, linked) => store.relation('goal-plans', id, target, linked)" />
    <PlanningRelationPanel :scope="id" title="关联任务" :rows="linkedTasks" :read-error="taskEdges.error.value" :load-options="findTasks"
      :change="(target, linked) => store.relation('goal-tasks', id, target, linked)" />
    <PlanningRelationPanel :scope="id" title="关联习惯" :rows="linkedHabits" :read-error="habitEdges.error.value" :load-options="findHabits"
      :change="(target, linked) => store.relation('goal-habits', id, target, linked)" />

      </div>
    </template>
  </PlanningDetail>
</template>

<style scoped>
.detail, .editor { display: grid; gap: 1rem; overflow-wrap: anywhere; }
.editor label { display: grid; gap: .25rem; }
input, textarea { min-width: 0; max-width: 100%; }
.controls { display: flex; flex-wrap: wrap; gap: .5rem; }
li { margin-block: .5rem; }
</style>
