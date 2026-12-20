<script setup lang="ts">
import BaseSelect from '@/components/common/BaseSelect.vue'
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { App, Button } from 'ant-design-vue'
import { canWriteF3 } from '@/config/api'
import SectionCard from '@/components/common/SectionCard.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DeleteImpactDialog from '@/components/common/DeleteImpactDialog.vue'
import TaskV2Editor from '@/components/tasks/TaskV2Editor.vue'
import PlanningDetail from '@/components/planning/PlanningDetail.vue'
import BaseBadge from '@/components/common/BaseBadge.vue'
import { taskPriorityLabels } from '@/data/taskLabels'
import TaskActionPanel from '@/components/tasks/TaskActionPanel.vue'
import PlanningRelationPanel from '@/components/planning/PlanningRelationPanel.vue'
import { relationPageSize, useRelationCandidates } from '@/composables/useRelationCandidates'
import { useAuthStore } from '@/stores/auth'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { taskStatusLabels, useTaskV2Store } from '@/stores/taskV2'
import { useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { formatBusinessTimestamp } from '@/utils/date'

const route = useRoute()
const auth = useAuthStore()
const { message } = App.useApp()
const store = useTaskV2Store()
const plans = useLongTermPlansStore()
const { findHabits } = useRelationCandidates()
const id = computed(() => String(route.params.id))
const editing = ref(false)
const editTrigger = ref<HTMLButtonElement>()
const deleteTrigger = ref<HTMLButtonElement>()
const returnArea = ref<HTMLElement>()
const deletion = ref<{ kind: 'tasks'; id: string; name: string }>()
const selectedPlan = ref('')
const selectedPlanName = ref('')
const source = computed(() => {
  const { from, sourceId } = route.query
  if (typeof sourceId !== 'string' || !/^[\w-]+$/u.test(sourceId)) return
  if (from === 'goal') return { name: 'goal-detail', id: sourceId, label: '返回来源目标' }
  if (from === 'plan') return { name: 'plan-detail', id: sourceId, label: '返回来源计划' }
})
const dailySource = computed(() => route.query.from === 'daily' && typeof route.query.date === 'string'
  && /^\d{4}-\d{2}-\d{2}$/u.test(route.query.date) ? route.query.date : undefined)
const taskListReturn = computed(() => ({
  name: 'tasks',
  query: route.query.from === 'tasks' ? { status: route.query.status, page: route.query.page, focus: id.value } : undefined,
}))
watch([id, () => auth.sessionId, source], () => {
  editing.value = false
  deletion.value = undefined
  selectedPlanName.value = ''
  selectedPlan.value = source.value?.name === 'plan-detail' ? source.value.id : ''
}, { immediate: true, flush: 'sync' })
const { data: task, error, retry } = useWorkspaceQuery(() => id.value, () => store.detail(id.value), () => editing.value)
const { data: edges, error: edgeError } = useWorkspaceQuery(
  () => task.value ? id.value : '', () => store.habits(id.value),
)
const { data: categories } = useWorkspaceQuery(() => task.value ? 'categories' : '', plans.categories)
const { data: planEdges, error: planEdgeError, retry: retryPlanEdges } = useWorkspaceQuery(
  () => task.value ? selectedPlan.value : '', () => plans.edges('plan-tasks', selectedPlan.value),
)
const catalogOpen = ref(false)
const catalogOffset = ref(0)
watch([id, () => auth.sessionId], () => {
  catalogOpen.value = false
  catalogOffset.value = 0
})
const { data: catalog, error: catalogError, retry: retryCatalog } = useWorkspaceQuery(
  () => catalogOpen.value ? `plan-picker:${catalogOffset.value}` : '',
  () => plans.list({ limit: relationPageSize + 1, offset: catalogOffset.value }),
)
const currentPlans = computed(() => catalog.value?.slice(0, relationPageSize) ?? [])
watch([selectedPlan, currentPlans], ([value, rows]) => {
  const plan = rows.find(row => row.id === value)
  if (plan) selectedPlanName.value = plan.name
})
const planOptions = computed(() => [
  { value: '', label: '请选择' },
  ...(selectedPlan.value && !currentPlans.value.some(row => row.id === selectedPlan.value)
    ? [{ value: selectedPlan.value, label: selectedPlanName.value || '来源计划' }] : []),
  ...currentPlans.value.map(row => ({ value: row.id, label: row.name })),
])
const knownPlan = computed(() => selectedPlan.value && planEdges.value?.some(row => 'task_id' in row && row.task_id === id.value))
const linkedHabits = computed(() => edges.value?.flatMap(row => row.habit_id
  ? [{ id: row.habit_id, name: row.name, status: row.status }] : []))
function closeDeletion() {
  deletion.value = undefined
  void nextTick(() => (deleteTrigger.value ?? returnArea.value)?.focus())
}
</script>

<template>
  <PlanningDetail :title="task?.title" :subtitle="task?.description ?? ''">
    <template #back>
      <span ref="returnArea" tabindex="-1">
        <span aria-hidden="true">‹ </span>
        <RouterLink v-if="source" :to="{ name: source.name, params: { id: source.id } }">{{ source.label }}</RouterLink>
        <RouterLink v-else-if="dailySource" :to="{ name: 'plans', query: { date: dailySource, view: route.query.view === 'all' ? 'all' : undefined } }">返回任务安排</RouterLink>
        <RouterLink v-else-if="route.query.from === 'dashboard'" :to="{ name: 'dashboard', query: { date: route.query.date } }">返回总览</RouterLink>
        <RouterLink v-else :to="taskListReturn">返回任务列表</RouterLink>
      </span>
    </template>
    <DataLoadNotice v-if="!task" :error="error" loading-text="正在加载任务" @retry="retry" />
    <SectionCard v-else :key="`${auth.sessionId}:${id}`" :data-task-id="task.id" class="detail" title="任务信息">
      <DataLoadNotice v-if="error" :error="error" loading-text="正在读取最新任务" @retry="retry" />
      <div class="detail__badges">
        <BaseBadge tone="success"><span data-testid="task-status">{{ taskStatusLabels[task.status] }}</span></BaseBadge>
        <BaseBadge tone="success">{{ taskPriorityLabels[task.priority] }}优先级</BaseBadge>
        <BaseBadge v-if="task.pending_confirmation" tone="warning">待确认完成</BaseBadge>
      </div>
      <dl class="detail__facts" role="region" aria-label="任务属性">
        <div><dt>计划执行日</dt><dd>{{ task.scheduled_date ?? '未设置' }}</dd></div>
        <div><dt>截止日期</dt><dd>{{ task.due ?? '未设置' }}</dd></div>
        <div><dt>实际完成</dt><dd>{{ task.outcome !== 'completed' ? '未完成' : task.completion_time_known && task.completed_at
          ? formatBusinessTimestamp(task.completed_at, 'minute') : '完成时间未知' }}</dd></div>
        <div><dt>分类</dt><dd>{{ categories?.find(item => item.id === task?.category_id)?.name ?? (task.category_id ? '原分类' : '无分类') }}</dd></div>
      </dl>
      <p class="detail__note">备注 · {{ task.note || '未填写' }}</p>
      <div v-if="canWriteF3" class="detail__actions">
        <TaskActionPanel :task="task" :open-completion="route.query.from === 'dashboard' && route.query.action === 'complete'" />
        <button ref="editTrigger" type="button" class="form-input" @click="editing = true">编辑任务</button>
        <button ref="deleteTrigger" type="button" class="form-input detail__delete"
          @click="deletion = { kind: 'tasks', id: task.id, name: task.title }">删除任务</button>
      </div>
      <BaseModal v-if="canWriteF3" v-model:open="editing" title="编辑任务" :width="520" :mask-closable="false"
        :after-close="() => editTrigger?.focus()">
        <TaskV2Editor v-if="editing" :task="task" :categories="categories" @close="editing = false"
          @saved="message.success('任务已更新')" />
      </BaseModal>
    </SectionCard>
    <template #aside>
      <template v-if="task">
        <SectionCard title="长期计划关联" class="detail__relation">
          <p>完整关联信息未知。可核对单个计划的当前关系。</p>
          <p v-if="selectedPlan && planEdges">{{ knownPlan ? '已确认与所选计划关联' : '与此计划无关联' }}</p>
          <RouterLink v-if="knownPlan" :to="{ name:'plan-detail', params:{ id:selectedPlan } }">查看已关联的计划</RouterLink>
          <DataLoadNotice v-if="planEdgeError" :error="planEdgeError" loading-text="正在核对关联" @retry="retryPlanEdges()" />
          <button v-if="!catalogOpen" type="button" class="form-input" @click="catalogOpen = true">核对一个计划</button>
          <template v-else>
            <BaseSelect v-if="catalog" show-label v-model="selectedPlan" label="所选计划" :options="planOptions" />
            <DataLoadNotice v-if="!catalog || catalogError" :error="catalogError" loading-text="正在读取长期计划" @retry="retryCatalog()" />
            <div v-if="catalogOffset > 0 || (catalog?.length ?? 0) > relationPageSize" class="detail__catalog-pager" role="group" aria-label="长期计划批次">
              <Button :disabled="catalogOffset === 0 || (!catalog && !catalogError)" @click="catalogOffset -= relationPageSize">上一批</Button>
              <Button :disabled="(catalog?.length ?? 0) <= relationPageSize" @click="catalogOffset += relationPageSize">下一批</Button>
            </div>
          </template>
        </SectionCard>
        <PlanningRelationPanel :key="id" :scope="id" title="关联习惯" entity-label="习惯" :rows="linkedHabits" :read-error="edgeError" :load-options="findHabits"
          :change="(habitId, linked) => store.relation(id, habitId, linked)" />
        <p class="detail__note">该任务关联习惯的完整打卡来源未知。</p>
      </template>
    </template>
  </PlanningDetail>
  <DeleteImpactDialog v-if="deletion" :item="deletion" mode="delete" @close="closeDeletion" />
</template>

<style scoped>
.detail { display: grid; gap: 16px; overflow-wrap: anywhere; }
.detail__badges, .detail__actions { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 10px; }
.detail__facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 18px 0; }
.detail__facts div {
  padding: 14px 16px; background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft); border-radius: 20px;
  box-shadow: 0 4px 16px rgba(var(--color-overlay-rgb), 0.05);
}
.detail__facts dt { color: var(--color-text-secondary); font-size: var(--font-size-xs); font-weight: 650; }
.detail__facts dd { margin: 5px 0 0; font-weight: 600; font-variant-numeric: tabular-nums; }
.detail__note, .detail__relation p { color: var(--color-text-secondary); }
.detail__note {
  padding: 12px 16px; background: color-mix(in srgb, var(--color-primary-soft) 45%, var(--color-surface));
  border: 1px solid var(--color-line-soft); border-radius: 20px; overflow-wrap: anywhere;
}
.detail__actions { margin-top: 18px; }
.detail__actions .form-input, .detail__relation button {
  width: auto; min-height: 38px; padding: 7px 18px; border-radius: var(--radius-pill);
  font-weight: 600; cursor: pointer;
  transition: background-color var(--motion-fast) var(--motion-ease), border-color var(--motion-fast) var(--motion-ease);
}
.detail__actions .form-input:hover, .detail__relation button:hover {
  border-color: var(--color-primary-border); background: var(--color-primary-soft); color: var(--color-primary-deep);
}
.detail__delete { color: var(--color-danger-deep); }
.detail__actions .detail__delete:hover { border-color: var(--color-danger); background: var(--color-danger-soft); color: var(--color-danger-deep); }
.detail__relation p { margin-bottom: 12px; }
.detail__relation a { color: var(--color-primary-deep); font-weight: 650; }
.detail__catalog-pager { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
@media (max-width: 560px) { .detail__facts { grid-template-columns: minmax(0, 1fr); } }
</style>
