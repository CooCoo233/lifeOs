<script lang="ts">
type CatalogPosition = { session: number; query: string; entry: number; detailId: string; selectedId: string; top: number }
const catalogPositions: Partial<Record<'goal' | 'plan', CatalogPosition>> = {}
</script>

<script setup lang="ts">
import BaseSelect from '@/components/common/BaseSelect.vue'
import { Button, message } from 'ant-design-vue'
import { computed, nextTick, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import BaseProgress from '@/components/common/BaseProgress.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import PlanningCreateDialog from '@/components/planning/PlanningCreateDialog.vue'
import { canWriteF3 } from '@/config/api'
import { useGoalsStore } from '@/stores/goals'
import { useAuthStore } from '@/stores/auth'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import { useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { taskStatusLabels } from '@/stores/taskV2'
import type { GoalResource, PlanResource } from '@/types/planning'

const props = defineProps<{ kind: 'goal' | 'plan' }>()
const route = useRoute()
const router = useRouter()
const goals = useGoalsStore()
const plans = useLongTermPlansStore()
const auth = useAuthStore()
const goal = computed(() => props.kind === 'goal')
const limit = 25
const statuses = ['not_started', 'in_progress', 'on_hold', 'archived'] as const
type Life = typeof statuses[number]
type Entry = GoalResource | PlanResource
const filter = computed<Life | ''>(() => statuses.find(status => status === route.query.status) ?? '')
const page = computed(() => typeof route.query.page === 'string' && /^[1-9]\d{0,4}$/u.test(route.query.page)
  ? Number(route.query.page) : 1)

function update(status: string, number: number) {
  void router.replace({ query: { status: status || undefined, page: number > 1 ? String(number) : undefined } })
}
const { data: rows, error, retry } = useWorkspaceQuery<Entry[]>(
  () => JSON.stringify([filter.value, page.value]),
  () => (goal.value ? goals.list : plans.list)({ life: filter.value || undefined, offset: (page.value - 1) * limit, limit }),
)
const selectedId = ref('')
const selected = computed(() => rows.value?.find(row => row.id === selectedId.value) ?? rows.value?.[0])
const currentId = () => selected.value?.id ?? ''
const progress = useWorkspaceQuery(currentId, () => (goal.value ? goals.progress : plans.progress)(currentId()))
const children = useWorkspaceQuery(currentId, async () => goal.value
  ? (await goals.milestones(currentId())).map(row => ({ id: row.id, name: row.name, state: row.completed ? '已完成' : '未完成' }))
  : (await plans.phases(currentId())).map(row => ({ id: row.id, name: row.name, state: entryState(row) })))
const related = useWorkspaceQuery(currentId, async () => goal.value
  ? (await goals.edges('goal-plans', currentId())).flatMap(row => 'plan_id' in row && row.plan_id ? [{ id: row.plan_id, name: row.name }] : [])
  : (await plans.edges('plan-tasks', currentId())).flatMap(row => 'task_id' in row && row.task_id ? [{ id: row.task_id, name: row.name }] : []))
const habits = useWorkspaceQuery(() => goal.value ? '' : currentId(), () => plans.edges('plan-habits', currentId()))
const list = ref<HTMLElement>()
const listQuery = () => JSON.stringify([filter.value, page.value])
onBeforeRouteLeave(to => {
  if (!auth.sessionId || to.name !== (goal.value ? 'goal-detail' : 'plan-detail') || to.query.from !== 'catalog') return
  catalogPositions[props.kind] = {
    session: auth.sessionId, query: listQuery(), entry: window.history.state?.position,
    detailId: String(to.params.id), selectedId: currentId(), top: window.scrollY,
  }
})
watch([rows, list, () => route.query.focus], ([items, element, focus]) => {
  if (!items || (items.length && !element)) return
  const position = catalogPositions[props.kind]
  const returning = position?.session === auth.sessionId && position?.query === listQuery()
    && (position.detailId === focus || position.entry === window.history.state?.position)
  if (returning) delete catalogPositions[props.kind]
  const selection = items.find(row => row.id === focus)
    ?? (returning ? items.find(row => row.id === position.selectedId) : undefined)
  if (selection) selectedId.value = selection.id
  void nextTick(() => {
    if (!element?.isConnected && items.length) return
    const match = [...(element?.children ?? [])].find(row => row.getAttribute('data-entity-id') === selection?.id)
    match?.querySelector('a')?.focus({ preventScroll: true })
    if (returning) window.scrollTo({ top: position.top, behavior: 'instant' })
  })
}, { flush: 'post', immediate: true })

function entryState(row: Pick<Entry, 'life' | 'confirmation'>) {
  if (row.life === 'archived') return '已归档'
  return row.confirmation === 'pending' ? '待确认完成' : row.confirmation === 'completed' ? '已完成' : taskStatusLabels[row.life]
}
function detail(id: string) {
  return { name: goal.value ? 'goal-detail' : 'plan-detail', params: { id },
    query: { from:'catalog', status:filter.value || undefined, page:page.value > 1 ? String(page.value) : undefined } }
}
function created(id: string, defaultPhaseId?: string) {
  message.success(goal.value ? '目标已创建' : '计划已创建')
  const target = detail(id)
  void router.push({ ...target, query: { ...target.query, focusPhase: defaultPhaseId } })
}
</script>

<template>
  <div class="planning-catalog">
    <SectionCard class="planning-list" :title="goal ? '目标列表' : '长期计划列表'">
      <template #action>
        <div class="planning-list__actions">
          <BaseSelect class="planning-list__filter" :model-value="filter" label="状态筛选"
            :options="[{ value: '', label: '全部未归档' }, ...statuses.map(value => ({ value, label: taskStatusLabels[value] }))]"
            @update:model-value="update($event, 1)" />
          <PlanningCreateDialog v-if="canWriteF3" :key="kind" :kind="kind" @created="created" />
        </div>
      </template>
      <DataLoadNotice v-if="!rows || error" :error="error" loading-text="正在加载列表" @retry="retry" />
      <p v-else-if="!rows.length" class="planning-list__empty">没有符合条件的记录</p>
      <ul v-else ref="list" class="planning-list__rows">
        <li v-for="row in rows" :key="row.id" :data-entity-id="row.id"
          :class="{ 'planning-list__row--selected': selected?.id === row.id }">
          <div>
            <RouterLink :to="detail(row.id)" @focus="selectedId = row.id">{{ row.name }}</RouterLink>
            <p>{{ row.description || ('kind' in row ? { staged:'分阶段', ongoing:'持续', temporary:'临时' }[row.kind] : '目标') }}</p>
          </div>
          <button class="planning-list__pick" type="button" :aria-label="`预览 ${row.name}`"
            :aria-pressed="selected?.id === row.id" @click="selectedId = row.id">
            {{ entryState(row) }} <span v-if="'needs_review' in row && row.needs_review">· 待复查</span><span aria-hidden="true"> ›</span>
          </button>
        </li>
      </ul>
      <nav class="planning-list__pager" aria-label="分页">
        <span>第 {{ page }} 页</span>
        <Button :disabled="page <= 1" @click="update(filter, page - 1)">上一页</Button>
        <Button :disabled="rows?.length !== limit" @click="update(filter, page + 1)">下一页</Button>
      </nav>
    </SectionCard>
    <aside v-if="selected" class="planning-preview" :aria-label="goal ? '所选目标' : '所选长期计划'">
      <SectionCard :title="selected.name">
        <template #action><RouterLink class="planning-preview__button" :to="detail(selected.id)">查看详情</RouterLink></template>
        <DataLoadNotice v-if="!progress.data.value" :error="progress.error.value" loading-text="正在加载进度"
          @retry="progress.retry()" />
        <template v-else>
          <div class="planning-preview__value">
            <span>{{ goal ? '综合进度' : '任务进度' }}<template v-if="progress.data.value.completion.rate != null">（{{ progress.data.value.completion.rate }}%）</template></span>
            <strong v-if="progress.data.value.completion.total">{{ progress.data.value.completion.done }} / {{ progress.data.value.completion.total }}</strong>
            <span v-else>暂无可统计事项</span>
          </div>
          <BaseProgress v-if="progress.data.value.completion.rate != null" :percent="progress.data.value.completion.rate" :label="goal ? '综合进度' : '任务进度'" />
        </template>
        <p class="planning-preview__value"><span>{{ goal ? '里程碑' : '关联任务' }}</span><span>{{ goal ? children.data.value?.length ?? '未知' : related.data.value?.length ?? '未知' }}</span></p>
        <p class="planning-preview__value"><span>{{ goal ? '关联计划' : '关联习惯' }}</span><span>{{ (goal ? related.data.value : habits.data.value)?.length ?? '未知' }}</span></p>
        <p class="planning-preview__hint">进度与完成确认分开显示。</p>
      </SectionCard>
      <SectionCard :title="goal ? '里程碑与关联计划' : '阶段与关联'">
        <DataLoadNotice v-if="!children.data.value" :error="children.error.value" loading-text="正在加载记录"
          @retry="children.retry()" />
        <p v-else-if="!children.data.value.length">暂无{{ goal ? '里程碑' : '阶段' }}</p>
        <ul v-else>
          <li v-for="child in children.data.value" :key="child.id">{{ child.name }} · {{ child.state }}</li>
        </ul>
        <DataLoadNotice v-if="!related.data.value" :error="related.error.value" loading-text="正在加载关联"
          @retry="related.retry()" />
        <p v-else-if="!related.data.value.length" class="planning-preview__hint">暂无{{ goal ? '关联计划' : '关联任务' }}</p>
        <ul v-else class="planning-preview__links">
          <li v-for="row in related.data.value" :key="row.id">
            <RouterLink :to="{ name: goal ? 'plan-detail' : 'task-detail', params: { id:row.id }, query: goal ? { from:'goal', sourceId:selected.id } : { from:'plan', sourceId:selected.id } }">{{ row.name }} ›</RouterLink>
          </li>
        </ul>
      </SectionCard>
    </aside>
  </div>
</template>

<style scoped>
.planning-catalog { display: grid; grid-template-columns: minmax(0, 2.28fr) minmax(0, 1fr); align-items: start; gap: 24px; }
.planning-catalog :deep(.panel) { border-color: var(--color-line); border-radius: 14px; box-shadow: none; padding: 19px 21px; }
.planning-catalog :deep(.panel-title) { font-size: 18px; overflow-wrap: anywhere; }
.planning-list :deep(.panel-head) { margin-bottom: 15px; padding-bottom: 13px; border-bottom: 1px solid var(--color-line); }
.planning-preview__button {
  min-height: 34px; padding: 5px 14px; border: 1px solid var(--color-line); border-radius: 10px;
  background: var(--color-surface); color: var(--color-text); font-size: var(--font-size-sm);
}
.planning-list__filter { width: min(190px, 100%); }
.planning-list__actions { display: flex; align-items: center; gap: 12px; max-width: 100%; }
.planning-list__rows, .planning-preview ul { list-style: none; padding: 0; }
.planning-list__rows { display: grid; gap: 16px; }
.planning-list__rows li {
  display: flex; align-items: center; justify-content: space-between; gap: 10px; min-height: 68px;
  padding: 9px 12px 9px 16px; border: 1px solid var(--color-line); border-radius: var(--radius-md);
}
.planning-list__rows li > div { min-width: 0; overflow-wrap: anywhere; }
.planning-list__row--selected { background: var(--color-completed-surface); }
.planning-list__rows a { font-weight: 600; }
.planning-list__rows p, .planning-list__pick { color: var(--color-text-secondary); font-size: var(--font-size-xs); }
.planning-list__rows p { margin-top: 3px; }
.planning-list__pick { flex: 0 0 auto; background: transparent; border: 0; border-radius: 8px; padding: 6px; cursor: pointer; }
.planning-list__pick:hover { background: var(--color-primary-soft); }
.planning-list__pager { display: flex; align-items: center; gap: 8px; margin: 27px 0 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.planning-list__pager span { margin-inline-end: auto; }
.planning-list__empty { padding: 18px 0; color: var(--color-text-secondary); }
.planning-preview { display: grid; gap: 16px; min-width: 0; }
.planning-preview__button { flex: none; }
.planning-preview__value { display: flex; justify-content: space-between; gap: 8px; margin: 11px 0; color: var(--color-text-secondary); }
.planning-preview__value strong, .planning-preview__links a { color: var(--color-primary-deep); font-weight: 600; }
.planning-preview li { padding-block: 8px; color: var(--color-text-secondary); overflow-wrap: anywhere; }
.planning-preview__hint { margin-top: 10px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
@media (max-width: 970px) { .planning-catalog { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 520px) {
  .planning-list :deep(.panel-head) { flex-wrap: wrap; }
  .planning-list__rows li { align-items: flex-start; }
}
</style>
