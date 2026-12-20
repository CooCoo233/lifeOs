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
const createDialog = ref<{ show: (event?: MouseEvent) => void }>()
/* 总新建菜单跨页过来：?create=1 直接打开本页新建 */
watch(() => route.query.create, (create) => {
  if (create === '1') void nextTick(() => createDialog.value?.show())
}, { immediate: true })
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
// 仅用已加载字段拼展示文案，不新增请求。
function rowMeta(row: Entry) {
  return 'kind' in row
    ? [{ staged: '分阶段', ongoing: '持续型', temporary: '临时' }[row.kind],
       `${row.start_date} 开始`, row.end_date ? `${row.end_date} 结束` : '结束未设置']
    : [{ long: '长期目标', short: '短期目标', custom: '自定义' }[row.time_type],
       `${row.start_date} 开始`, row.target_date ? `目标日期 ${row.target_date}` : '目标日期未设置']
}
const currentPhase = computed(() => children.data.value?.find(row => row.state === '进行中')
  ?? children.data.value?.find(row => row.state !== '已完成'))
const stageDone = computed(() => children.data.value?.filter(row => row.state === '已完成').length ?? 0)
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
  <div class="planning-catalog" :class="goal ? 'planning-catalog--goal' : 'planning-catalog--plan'">
    <SectionCard class="planning-list" :title="goal ? '目标列表' : '长期计划列表'">
      <template #action>
        <div class="planning-list__actions">
          <BaseSelect class="planning-list__filter" :model-value="filter" label="状态筛选"
            :options="[{ value: '', label: '全部未归档' }, ...statuses.map(value => ({ value, label: taskStatusLabels[value] }))]"
            @update:model-value="update($event, 1)" />
          <PlanningCreateDialog v-if="canWriteF3" ref="createDialog" :key="kind" :kind="kind" @created="created" />
        </div>
      </template>
      <DataLoadNotice v-if="!rows || error" :error="error" loading-text="正在加载列表" @retry="retry" />
      <p v-else-if="!rows.length" class="planning-list__empty">{{ goal ? '还没有符合条件的目标，想好第一个再写下来也不迟。' : '还没有符合条件的长期计划，从一小段开始就好。' }}</p>
      <ul v-else ref="list" class="planning-list__rows">
        <li v-for="row in rows" :key="row.id" :data-entity-id="row.id"
          :data-search-target="`${goal ? 'goals' : 'longterm'}:${row.id}`" class="planning-list__row"
          :class="{ 'planning-list__row--selected': selected?.id === row.id }">
          <div class="planning-list__main">
            <RouterLink :to="detail(row.id)" @focus="selectedId = row.id">{{ row.name }}</RouterLink>
            <p>{{ row.description || (goal ? '把想抵达的地方写下来，慢慢靠近。' : '长路拆成一段段，走一步算一步。') }}</p>
            <p class="planning-list__meta">
              <span v-for="meta in rowMeta(row)" :key="meta">{{ meta }}</span>
            </p>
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
            <span>{{ goal ? '综合进度' : '任务进度' }}</span>
            <strong v-if="progress.data.value.completion.rate != null" class="planning-preview__rate">{{ progress.data.value.completion.rate }}<span>%</span></strong>
            <strong v-if="progress.data.value.completion.total">{{ progress.data.value.completion.done }} / {{ progress.data.value.completion.total }}</strong>
            <span v-else>暂无可统计事项</span>
          </div>
          <BaseProgress v-if="progress.data.value.completion.rate != null" :percent="progress.data.value.completion.rate" :label="goal ? '综合进度' : '任务进度'" />
        </template>
        <template v-if="!goal && 'kind' in selected">
          <p class="planning-preview__value"><span>周期</span><span>{{ selected.start_date }} 至 {{ selected.end_date ?? '未设置' }}</span></p>
          <p class="planning-preview__value"><span>当前阶段</span><span>{{ children.data.value ? currentPhase?.name ?? '阶段已全部完成' : '未知' }}</span></p>
          <p class="planning-preview__value"><span>阶段进度</span><span>{{ children.data.value ? `${stageDone} / ${children.data.value.length} 个阶段已完成` : '未知' }}</span></p>
          <BaseProgress v-if="children.data.value?.length" :percent="Math.round((stageDone / children.data.value.length) * 100)" label="阶段完成进度" />
        </template>
        <p class="planning-preview__value"><span>{{ goal ? '里程碑' : '关联任务' }}</span><span>{{ goal ? children.data.value?.length ?? '未知' : related.data.value?.length ?? '未知' }}</span></p>
        <p class="planning-preview__value"><span>{{ goal ? '关联计划' : '关联习惯' }}</span><span>{{ (goal ? related.data.value : habits.data.value)?.length ?? '未知' }}</span></p>
        <p class="planning-preview__hint">{{ goal ? '里程碑阈值只计实际完成，预期不计入；进度与完成确认分开显示。' : '一步一步来，进度与完成确认分开显示。' }}</p>
      </SectionCard>
      <SectionCard :title="goal ? '里程碑与关联计划' : '阶段与关联'">
        <template v-if="!goal">
          <h4 class="planning-preview__subhead">阶段</h4>
          <DataLoadNotice v-if="!children.data.value" :error="children.error.value" loading-text="正在加载阶段"
            @retry="children.retry()" />
          <p v-else-if="!children.data.value.length" class="planning-preview__hint">暂无阶段，先从第一小段开始。</p>
          <ul v-else class="planning-preview__children planning-preview__children--stages">
            <li v-for="child in children.data.value" :key="child.id"
              :class="{ 'planning-preview__child--done': child.state === '已完成', 'planning-preview__child--current': currentPhase?.id === child.id }">
              <span class="planning-preview__dot" aria-hidden="true" />
              <span class="planning-preview__child-name">{{ child.name }}</span>
              <span class="planning-preview__child-state">{{ currentPhase?.id === child.id && child.state !== '已完成' ? '当前阶段 · ' : '' }}{{ child.state }}</span>
            </li>
          </ul>
        </template>
        <div class="planning-preview__columns">
          <div v-if="goal" class="planning-preview__column">
            <h4>里程碑</h4>
            <DataLoadNotice v-if="!children.data.value" :error="children.error.value" loading-text="正在加载里程碑"
              @retry="children.retry()" />
            <p v-else-if="!children.data.value.length" class="planning-preview__hint">暂无里程碑，走到哪一步再标记也不迟。</p>
            <ul v-else class="planning-preview__children">
              <li v-for="child in children.data.value" :key="child.id"
                :class="{ 'planning-preview__child--done': child.state === '已完成' }">
                <span class="planning-preview__dot" aria-hidden="true" />
                <span class="planning-preview__child-name">{{ child.name }}</span>
                <span class="planning-preview__child-state">{{ child.state }}</span>
              </li>
            </ul>
            <p class="planning-preview__hint">阈值只计实际完成，预期不计入。</p>
          </div>
          <div v-else class="planning-preview__column">
            <h4>关联习惯</h4>
            <DataLoadNotice v-if="!habits.data.value" :error="habits.error.value" loading-text="正在加载关联习惯"
              @retry="habits.retry()" />
            <p v-else-if="!habits.data.value.length" class="planning-preview__hint">暂无关联习惯</p>
            <ul v-else class="planning-preview__links">
              <li v-for="row in habits.data.value" :key="row.habit_id ?? row.name">{{ row.name }}</li>
            </ul>
          </div>
          <div class="planning-preview__column">
            <h4>{{ goal ? '关联计划' : '关联任务' }}</h4>
            <DataLoadNotice v-if="!related.data.value" :error="related.error.value" loading-text="正在加载关联"
              @retry="related.retry()" />
            <p v-else-if="!related.data.value.length" class="planning-preview__hint">暂无{{ goal ? '关联计划' : '关联任务' }}</p>
            <ul v-else class="planning-preview__links">
              <li v-for="row in related.data.value" :key="row.id">
                <RouterLink :to="{ name: goal ? 'plan-detail' : 'task-detail', params: { id:row.id }, query: goal ? { from:'goal', sourceId:selected.id } : { from:'plan', sourceId:selected.id } }">{{ row.name }} ›</RouterLink>
              </li>
            </ul>
          </div>
        </div>
      </SectionCard>
    </aside>
  </div>
</template>

<style scoped>
.planning-catalog { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); align-items: start; gap: 16px; }
.planning-catalog :deep(.panel) { padding: 20px; border-color: var(--color-line-soft); border-radius: 20px; box-shadow: 0 10px 30px rgba(var(--color-overlay-rgb), 0.06); }
.planning-catalog :deep(.panel-title) { font-size: 18px; overflow-wrap: anywhere; }
.planning-list :deep(.panel-head), .planning-preview :deep(.panel-head) {
  padding-bottom: 12px; margin-bottom: 14px; border-bottom: 1px solid var(--color-line-soft);
}
.planning-preview__button {
  display: inline-flex; align-items: center; min-height: 34px; padding: 5px 14px; flex: none;
  border: 1px solid var(--color-primary-border); border-radius: var(--radius-pill);
  background: var(--color-completed-surface); color: var(--color-primary-deep);
  font-size: var(--font-size-sm); font-weight: 600;
}
.planning-preview__button:hover { background: var(--color-primary-soft); }
.planning-list__filter { width: min(190px, 100%); }
.planning-list__actions { display: flex; align-items: center; gap: 12px; max-width: 100%; }
.planning-list__rows, .planning-preview ul { list-style: none; margin: 0; padding: 0; }
.planning-list__rows { display: grid; gap: 12px; }
.planning-list__row {
  display: flex; align-items: center; justify-content: space-between; gap: 14px; min-height: 76px;
  padding: 16px 18px; border: 1px solid var(--color-line-soft); border-radius: 20px;
  box-shadow: 0 4px 16px rgba(var(--color-overlay-rgb), 0.05);
  background: linear-gradient(135deg, var(--color-surface), color-mix(in srgb, var(--color-primary-soft) 34%, var(--color-surface)));
  transition: border-color var(--motion-fast) var(--motion-ease), box-shadow var(--motion-fast) var(--motion-ease);
}
.planning-list__row:hover, .planning-list__row:focus-within { border-color: var(--color-primary-border); box-shadow: var(--shadow-sm); }
.planning-list__main { min-width: 0; overflow-wrap: anywhere; }
.planning-list__row--selected { border-color: var(--color-primary-border); background: var(--color-completed-surface); }
.planning-list__rows a {
  display: block; max-width: min(100%, 24em); font-size: 16px; font-weight: 650;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.planning-list__rows a:hover { color: var(--color-primary-deep); }
.planning-list__rows p { margin-top: 4px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.planning-list__meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px !important; }
.planning-list__meta span {
  padding: 2px 10px; border-radius: var(--radius-pill); background: var(--color-surface-3);
  color: var(--color-text-secondary); font-size: var(--font-size-xs); font-weight: 550; font-variant-numeric: tabular-nums;
}
.planning-preview__subhead { margin: 0 0 10px; color: var(--color-text-secondary); font-size: var(--font-size-sm); font-weight: 650; }
.planning-preview__children--stages { margin-bottom: 18px; }
.planning-preview__child--current .planning-preview__child-name { color: var(--color-primary-deep); font-weight: 700; }
.planning-preview__child--current .planning-preview__dot { box-shadow: 0 0 0 4px var(--color-primary-soft); }
.planning-list__pick {
  flex: 0 0 auto; padding: 5px 12px; border: 1px solid var(--color-line-soft); border-radius: var(--radius-pill);
  background: var(--color-surface); color: var(--color-text-secondary); font-size: var(--font-size-xs); font-weight: 600; cursor: pointer;
  transition: background-color var(--motion-fast) var(--motion-ease), color var(--motion-fast) var(--motion-ease);
}
.planning-list__pick:hover, .planning-list__pick[aria-pressed="true"] {
  border-color: var(--color-primary-border); background: var(--color-primary-soft); color: var(--color-primary-deep);
}
.planning-list__pager { display: flex; align-items: center; gap: 8px; margin-top: 16px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.planning-list__pager span { margin-inline-end: auto; }
.planning-list__empty { padding: 18px 0; color: var(--color-text-secondary); }
.planning-preview { display: grid; gap: 16px; min-width: 0; }
.planning-preview__value { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin: 12px 0; color: var(--color-text-secondary); }
.planning-preview__value strong { color: var(--color-text); font-size: 18px; font-variant-numeric: tabular-nums; }
.planning-preview__value .planning-preview__rate { margin-inline-start: auto; color: var(--color-primary-deep); font-size: 40px; font-weight: 700; line-height: 1; }
.planning-preview__rate span { font-size: 18px; font-weight: 600; }
.planning-preview__columns { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.planning-preview__column h4 { margin: 0 0 10px; color: var(--color-text-secondary); font-size: var(--font-size-sm); font-weight: 650; }
.planning-preview__children { display: grid; gap: 4px; }
.planning-preview__children li {
  position: relative; display: flex; align-items: baseline; gap: 9px; padding: 7px 8px 7px 4px;
  color: var(--color-text-secondary); overflow-wrap: anywhere;
}
.planning-preview__children li:not(:last-child)::before {
  content: ''; position: absolute; left: 8px; top: 24px; bottom: -8px; width: 1px; background: var(--color-line-strong);
}
.planning-preview__dot {
  position: relative; z-index: 1; flex: none; width: 9px; height: 9px; border-radius: 50%;
  border: 2px solid var(--color-primary); background: var(--color-surface); transform: translateY(1px);
}
.planning-preview__child--done .planning-preview__dot { background: var(--color-primary); }
.planning-preview__child-name { min-width: 0; color: var(--color-text); font-weight: 550; }
.planning-preview__child-state { flex: none; margin-inline-start: auto; font-size: var(--font-size-xs); }
.planning-preview__links { display: grid; gap: 6px; }
.planning-preview__links li { padding: 8px 12px; background: var(--color-surface-2); border: 1px solid var(--color-line-soft); border-radius: var(--radius-md); overflow-wrap: anywhere; }
.planning-preview__links a { color: var(--color-primary-deep); font-weight: 600; }
.planning-preview__hint { margin-top: 6px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
/* 目标：三列卡片 + 下方预览双栏 */
.planning-catalog--goal { grid-template-columns: minmax(0, 1fr); }
.planning-catalog--goal .planning-list__rows { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.planning-catalog--goal .planning-list__row { flex-direction: column; align-items: stretch; min-height: 168px; padding: 20px; }
.planning-catalog--goal .planning-list__rows a { font-size: 18px; }
/* 长期计划：纵向大卡 + 下方预览双栏 */
.planning-catalog--plan { grid-template-columns: minmax(0, 1fr); }
.planning-catalog--plan .planning-list__rows { gap: 16px; }
.planning-catalog--plan .planning-list__row { min-height: 112px; padding: 20px 22px; }
.planning-catalog--plan .planning-list__rows a { font-size: 18px; }
.planning-catalog--plan .planning-preview { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; }
.planning-catalog--goal .planning-list__pick { align-self: flex-start; margin-top: auto; }
.planning-catalog--goal .planning-preview { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; }
@media (max-width: 1100px) {
  .planning-catalog--goal .planning-list__rows { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 970px) {
  .planning-catalog { grid-template-columns: minmax(0, 1fr); }
  .planning-catalog--goal .planning-preview, .planning-catalog--plan .planning-preview { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 640px) {
  .planning-catalog--goal .planning-list__rows { grid-template-columns: minmax(0, 1fr); }
  .planning-preview__columns { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 520px) {
  .planning-list :deep(.panel-head) { flex-wrap: wrap; }
  .planning-list__row { align-items: flex-start; }
  .planning-catalog :deep(.panel) { padding: 16px; }
}
</style>
