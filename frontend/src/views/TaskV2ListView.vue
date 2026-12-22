<script setup lang="ts">
import { App, Button } from 'ant-design-vue'
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BaseModal from '@/components/common/BaseModal.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import BaseProgress from '@/components/common/BaseProgress.vue'
import SectionCard from '@/components/common/SectionCard.vue'
import TaskFilterMenu from '@/components/tasks/TaskFilterMenu.vue'
import TaskV2Editor from '@/components/tasks/TaskV2Editor.vue'
import TaskV2Creator from '@/components/tasks/TaskV2Creator.vue'
import TaskWorkspace from '@/components/tasks/TaskWorkspace.vue'
import CreateMenu from '@/components/common/CreateMenu.vue'
import DeleteImpactDialog from '@/components/common/DeleteImpactDialog.vue'
import { canWriteF3 } from '@/config/api'
import { taskPriorityLabels } from '@/data/taskLabels'
import { useTaskV2Store, taskStatusLabels } from '@/stores/taskV2'
import { useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { useAuthStore } from '@/stores/auth'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import type { TaskResourceV2 } from '@/types/taskV2'
import { ApiError, ApiTransportError } from '@/utils/apiClient'
import { addDays, businessDate, getWeekday } from '@/utils/date'

const store = useTaskV2Store()
const auth = useAuthStore()
const plans = useLongTermPlansStore()
const route = useRoute()
const router = useRouter()
const { message } = App.useApp()
const limit = 25
type Filter = TaskResourceV2['status'] | ''
const quick = [
  { label: '全部', value: '' },
  { label: '未开始', value: 'not_started' },
  { label: '已完成', value: 'completed' },
] as const
const filter = computed<Filter>(() => typeof route.query.status === 'string' && Object.hasOwn(taskStatusLabels, route.query.status)
  ? route.query.status as Filter : '')
const offset = computed(() => {
  if (typeof route.query.page !== 'string' || !/^\d{1,6}$/u.test(route.query.page)) return 0
  return Math.max(0, Number(route.query.page) - 1) * limit
})
function setList(status: Filter, pageOffset = 0) {
  void router.replace({
    name: 'tasks', query: { status: status || undefined, page: pageOffset > 0 ? String(1 + pageOffset / limit) : undefined },
  })
}

const { data: rows, error, retry } = useWorkspaceQuery(
  () => JSON.stringify([filter.value, offset.value]),
  () => store.list({ status: filter.value || undefined, offset: offset.value, limit }),
)
const editing = ref<TaskResourceV2>()
const deletion = ref<{ kind: 'tasks'; id: string; name: string }>()
const creating = ref(false)
const createMounted = ref(false)
const created = ref<TaskResourceV2>()
const createTrigger = ref<HTMLElement>()
const titleLink = ref<HTMLElement>()
let editTrigger: HTMLElement | undefined
let restoredSelection: string | undefined
const { data: categories } = useWorkspaceQuery(() => editing.value ? 'categories' : '', plans.categories)
const creationOptions = useWorkspaceQuery(() => canWriteF3 ? 'task-creation-options' : '', store.creationOptions)
const temporaryOptionsFailure = computed(() => {
  const cause = creationOptions.failure.value
  if (cause instanceof ApiTransportError) return cause.kind === 'network' || cause.kind === 'timeout'
  return cause instanceof ApiError && (cause.status === 408 || cause.status === 429 || cause.status >= 500)
})
const createUnavailable = computed(() => Boolean(creationOptions.error.value) && !temporaryOptionsFailure.value)
const canCreate = computed(() => !createUnavailable.value && (Boolean(creationOptions.data.value) || temporaryOptionsFailure.value))
const showCreate = computed(() => canWriteF3 && !createUnavailable.value
  && (canCreate.value || createMounted.value))
watch(() => auth.sessionId, () => {
  editing.value = undefined; editTrigger = undefined
  creating.value = false; createMounted.value = false; created.value = undefined
})
watch([rows, () => route.query.focus], ([items, selected]) => {
  if (typeof selected !== 'string') { restoredSelection = undefined; return }
  if (restoredSelection === selected || !items?.some((row) => row.id === selected)) return
  restoredSelection = selected
  void nextTick(() => {
    if (route.name !== 'tasks' || route.query.focus !== selected) return
    const row = titleLink.value?.querySelector(`[data-entity-id="${CSS.escape(selected)}"]`)
    row?.querySelector<HTMLAnchorElement>('a')?.focus()
  })
}, { immediate: true })

function openEdit(row: TaskResourceV2, event: MouseEvent) {
  if (!canWriteF3) return
  editTrigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
  editing.value = row
}
function closeEdit() {
  editing.value = undefined
  void nextTick(() => {
    if (editTrigger?.isConnected) editTrigger.focus()
    else titleLink.value?.focus()
    editTrigger = undefined
  })
}
function askDeleteFromForm() {
  const task = editing.value
  if (!task) return
  closeEdit()
  deletion.value = { kind: 'tasks', id: task.id, name: task.title }
}
function closeCreate() {
  creating.value = false
}
function afterCreateClose() {
  if (creating.value) return
  createMounted.value = false
  void nextTick(() => createTrigger.value?.focus())
}
function openCreate(event?: MouseEvent) {
  if (!canWriteF3 || !canCreate.value) return
  createTrigger.value = event?.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
  createMounted.value = true
  creating.value = true
}
/* 总新建菜单跨页过来：?create=1 直接打开新建任务 */
watch(() => route.query.create, (create) => {
  if (create === '1') void nextTick(() => openCreate())
}, { immediate: true })
function finishCreate(task: TaskResourceV2) {
  created.value = task
  closeCreate()
  message.success('任务已创建')
}
// 仅按本页已加载记录做展示分组：逾期置顶，再按今天 / 本周（周一至周日）/ 以后，组内保持服务端顺序。
const groups = computed(() => {
  const today = businessDate()
  const weekEnd = addDays(today, (7 - getWeekday(today)) % 7)
  const all = rows.value ?? []
  const overdue = (row: TaskResourceV2) => Boolean(row.due && row.due < today && row.outcome !== 'completed')
  const bucket = (row: TaskResourceV2) => {
    if (row.outcome === 'completed') return 'completed'
    if (overdue(row)) return 'overdue'
    const date = row.scheduled_date ?? row.due
    if (!date) return 'undated'
    if (date === today) return 'today'
    return date <= weekEnd ? 'week' : 'later'
  }
  const defs = [
    { key: 'overdue', title: '已逾期', hint: '先处理这些，一件件来就好。' },
    { key: 'today', title: '今天', hint: '今天想推进的，都在这里。' },
    { key: 'week', title: '本周', hint: '本周内慢慢安排，不用赶。' },
    { key: 'later', title: '以后', hint: '不急，到了时候再说。' },
    { key: 'undated', title: '无日期安排', hint: '还没定日子，先放着也安心。' },
    { key: 'completed', title: '已完成', hint: '已经做完的，值得肯定。' },
  ]
  return defs.map(def => ({ ...def, rows: all.filter(row => bucket(row) === def.key) }))
    .filter(group => group.rows.length)
})
const pageCompleted = computed(() => rows.value?.filter(row => row.outcome === 'completed').length ?? 0)
function detailLink(row: TaskResourceV2) {
  return {
    name: 'task-detail', params: { id: row.id },
    query: { from: 'tasks', status: filter.value || undefined, page: offset.value ? String(1 + offset.value / limit) : undefined },
  }
}
</script>

<template>
  <TaskWorkspace>
    <template #action>
      <CreateMenu v-if="showCreate" label="新建任务" aria-label="新建任务" title="新建任务"
        :disabled="!canCreate" :reco-pages="['tasks']"
        :items="[{ label: '新建任务 — 记下来，做完划掉', action: () => openCreate() }]" />
    </template>
    <template #notices>
      <DataLoadNotice v-if="canWriteF3 && !showCreate && !createMounted" loading-text="正在确认任务创建服务…"
        :error="createUnavailable ? '当前服务未确认支持安全创建，请检查服务后重试。' : undefined"
        @retry="creationOptions.retry()" />
      <p v-if="created" role="status" class="records__created">
        已创建「{{ created.title }}」 <RouterLink :to="detailLink(created)">查看任务</RouterLink>
      </p>
    </template>
    <template #filters>
      <div class="records__quick" role="group" aria-label="常用任务状态">
        <button v-for="item in quick" :key="item.value" type="button" :aria-pressed="filter === item.value"
          @click="setList(item.value)">{{ item.label }}</button>
      </div>
    </template>
    <template #advanced>
      <TaskFilterMenu>
        <div class="task-filter-options" role="group" aria-label="状态筛选">
          <button type="button" :aria-pressed="filter === ''" @click="setList('')">全部</button>
          <button v-for="(label, status) in taskStatusLabels" :key="status" type="button" :aria-pressed="filter === status"
            @click="setList(status)">{{ label }}</button>
        </div>
      </TaskFilterMenu>
    </template>

    <DataLoadNotice v-if="!rows || error" :error="error" loading-text="正在加载任务…" @retry="retry" />
    <EmptyState v-else-if="!rows.length" :title="filter ? '没有符合条件的记录' : '还没有任务'" />
    <div v-else ref="titleLink" tabindex="-1" class="records__groups">
      <section v-for="group in groups" :key="group.key" class="records__group"
        :class="{ 'records__group--overdue': group.key === 'overdue' }" :aria-labelledby="'records-' + group.key">
        <h4 :id="'records-' + group.key" class="records__group-label">
          <span>{{ group.title }}</span><span class="records__group-count">{{ group.rows.length }}</span>
          <span class="records__group-hint">{{ group.hint }}</span>
        </h4>
        <ul class="records">
      <li v-for="row in group.rows" :key="row.id" :data-entity-id="row.id" :data-search-target="`tasks:${row.id}`"
        class="records__row" :class="{ 'records__row--done': row.outcome === 'completed' }">
        <span class="records__mark" aria-hidden="true">{{ row.outcome === 'completed' ? '✓' : '›' }}</span>
        <div class="records__body">
          <RouterLink :to="detailLink(row)" class="records__title" :title="row.title">{{ row.title }}</RouterLink>
          <p class="records__meta">
            <span>{{ taskPriorityLabels[row.priority] }}优先级</span>
            <span v-if="row.scheduled_date"> · 计划执行 {{ row.scheduled_date }}</span>
            <span> · {{ row.due ? '截止 ' + row.due : '无截止日期' }}</span>
          </p>
        </div>
        <span v-if="canWriteF3" class="records__actions">
          <button class="records__edit" type="button" :aria-label="'编辑任务：' + row.title"
            @click="openEdit(row, $event)">编辑</button>
          <button class="records__delete" type="button" :aria-label="'删除任务：' + row.title"
            @click="deletion = { kind: 'tasks', id: row.id, name: row.title }">删除</button>
        </span>
        <span class="records__status">{{ taskStatusLabels[row.status] }}</span>
      </li>
        </ul>
      </section>
    </div>
    <nav v-if="offset || rows?.length === limit" class="records__pagination" aria-label="分页">
      <Button size="small" :disabled="!offset" @click="setList(filter, offset - limit)">上一页</Button>
      <Button size="small" :disabled="rows?.length !== limit" @click="setList(filter, offset + limit)">下一页</Button>
    </nav>
    <template #aside>
      <SectionCard v-if="showCreate" title="快速记一笔" class="records__quick-card">
        <p>想到什么，先记下来，再慢慢安排。</p>
        <Button type="primary" :disabled="!canCreate" @click="openCreate">＋ 快速记一笔</Button>
      </SectionCard>
      <SectionCard v-if="rows" title="本页概览" class="records__summary">
        <div class="records__summary-head">
          <span>本页已完成 {{ pageCompleted }} / {{ rows.length }}</span>
          <strong>{{ rows.length ? Math.round((pageCompleted / rows.length) * 100) : 0 }}<span>%</span></strong>
        </div>
        <BaseProgress :percent="rows.length ? Math.round((pageCompleted / rows.length) * 100) : 0" label="本页任务完成率" />
        <p>仅统计当前页显示的任务，慢慢来。</p>
      </SectionCard>
    </template>
    <template #dialogs>
      <TaskV2Creator v-if="createMounted" :open="creating" :options="creationOptions.data.value"
        :options-error="creationOptions.error.value" :creation-unavailable="!canCreate" @retry-options="creationOptions.retry()"
        @close="closeCreate" @closed="afterCreateClose" @created="finishCreate" />
      <BaseModal v-if="canWriteF3" :open="Boolean(editing)" title="编辑任务" :width="560" :mask-closable="true"
        @update:open="!$event && closeEdit()">
        <TaskV2Editor v-if="editing" :task="editing" :categories="categories" @close="closeEdit"
          @saved="message.success('任务已更新')" @delete="askDeleteFromForm" />
      </BaseModal>
      <DeleteImpactDialog v-if="deletion" :item="deletion" mode="delete" @close="deletion = undefined" />
    </template>
  </TaskWorkspace>
</template>

<style scoped>
.records__quick { display: flex; flex-wrap: wrap; gap: 7px; }
.records__quick button, .records__edit {
  min-width: 75px; min-height: 28px; padding: 3px 12px;
  border: 0; border-radius: var(--radius-pill);
  color: var(--color-text-secondary); background: var(--color-surface-3);
  font-size: var(--font-size-xs); cursor: pointer;
}
.records__quick button:hover, .records__quick button[aria-pressed="true"], .records__edit {
  color: var(--color-primary-deep); background: var(--color-primary-soft);
}
.records__quick button[aria-pressed="true"] { font-weight: 650; }
.records__groups { display: grid; gap: 20px; }
.records__group-label {
  display: flex; align-items: center; gap: 8px; margin: 0 0 10px 2px;
  color: var(--color-text-secondary); font-size: 13px; font-weight: 650;
}
.records__group-label::before { content: ''; width: 3px; height: 14px; border-radius: 3px; background: var(--color-primary); }
.records__group--overdue .records__group-label { color: var(--color-danger-deep); }
.records__group--overdue .records__group-label::before { background: var(--color-danger); }
.records__group-hint { color: var(--color-text-muted); font-size: var(--font-size-xs); font-weight: 400; }
.records__group-count {
  min-width: 22px; padding: 0 7px; border-radius: var(--radius-pill); text-align: center;
  background: var(--color-surface-3); color: var(--color-text-secondary); font-size: var(--font-size-xs); font-variant-numeric: tabular-nums;
}
.records__group--overdue .records__group-count { background: var(--color-danger-soft); color: var(--color-danger-deep); }
.records { display: grid; gap: 10px; margin: 0; padding: 0; list-style: none; }
.records__row {
  display: grid; grid-template-columns: auto minmax(0, 1fr) auto minmax(48px, 13%);
  align-items: center; gap: 14px; min-height: 68px; padding: 12px 16px;
  border: 1px solid var(--color-line-soft); border-radius: 18px; background: var(--color-surface);
  box-shadow: 0 4px 16px rgba(var(--color-overlay-rgb), 0.05);
  transition: border-color var(--motion-fast) var(--motion-ease), box-shadow var(--motion-fast) var(--motion-ease);
}
.records__group--overdue .records__row {
  border-color: color-mix(in srgb, var(--color-danger) 34%, var(--color-line));
  background: color-mix(in srgb, var(--color-danger-soft) 55%, var(--color-surface));
}
.records__row--done { background: var(--color-completed-surface); }
.records__row:hover, .records__row:focus-within { border-color: var(--color-primary-border); box-shadow: var(--shadow-sm); }
.records__mark {
  display: grid; place-items: center; width: 24px; height: 24px; border-radius: 50%;
  background: var(--color-surface-3); color: var(--color-text-secondary); font-size: 14px;
}
.records__row--done .records__mark { background: var(--color-primary-soft); color: var(--color-primary-deep); font-weight: 700; }
.records__title { max-width: min(100%, 28em); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  overflow: hidden; overflow-wrap: anywhere; font-weight: var(--font-weight-semibold);
}
.records__title:hover { color: var(--color-primary-deep); text-decoration: underline; }
.records__meta { margin-top: 3px; color: var(--color-text-secondary); font-size: var(--font-size-xs); overflow-wrap: anywhere; }
.records__status { grid-column: -2; justify-self: end; color: var(--color-text-secondary); font-size: 12px; white-space: nowrap; }
.records__row--done .records__status { color: var(--color-primary-deep); }
.records__actions { display: flex; gap: 6px; opacity: 0; transition: opacity var(--motion-fast) var(--motion-ease); }
.records__row:hover .records__actions, .records__row:focus-within .records__actions { opacity: 1; }
.records__edit, .records__delete { min-height: 36px; padding-inline: 16px; font-weight: 600; }
.records__delete {
  min-width: 75px; border: 1px dashed color-mix(in srgb, var(--color-danger) 55%, transparent);
  border-radius: var(--radius-pill); background: transparent; color: var(--color-danger-deep);
  font-size: var(--font-size-xs); cursor: pointer;
}
.records__delete:hover { background: var(--color-danger-soft); border-color: var(--color-danger); }
.records__pagination { display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px; }
.records__created { color: var(--color-primary-deep); }
.records__created a { font-weight: 650; text-decoration: underline; }
.records__quick-card p, .records__summary p { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.records__quick-card :deep(.ant-btn) { width: 100%; min-height: 40px; margin-top: 14px; border-radius: var(--radius-md); }
.records__summary-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 8px; color: var(--color-text-secondary); }
.records__summary-head strong { color: var(--color-primary-deep); font-size: 36px; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
.records__summary-head strong span { font-size: 16px; font-weight: 600; }
.records__summary p { margin-top: 10px; }
@media (hover: none) { .records__actions { opacity: 1; } }
@media (max-width: 550px) {
  .records__row { gap: 8px; padding: 10px 12px; }
  .records__edit, .records__delete { min-width: 0; padding-inline: 10px; }
}
</style>
