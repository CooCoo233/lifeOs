<script setup lang="ts">
import { App, Button } from 'ant-design-vue'
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BaseModal from '@/components/common/BaseModal.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import TaskFilterMenu from '@/components/tasks/TaskFilterMenu.vue'
import TaskV2Editor from '@/components/tasks/TaskV2Editor.vue'
import TaskV2Creator from '@/components/tasks/TaskV2Creator.vue'
import TaskWorkspace from '@/components/tasks/TaskWorkspace.vue'
import { canWriteF3 } from '@/config/api'
import { taskPriorityLabels } from '@/data/taskLabels'
import { useTaskV2Store, taskStatusLabels } from '@/stores/taskV2'
import { useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { useAuthStore } from '@/stores/auth'
import { useLongTermPlansStore } from '@/stores/longTermPlans'
import type { TaskResourceV2 } from '@/types/taskV2'
import { ApiError, ApiTransportError } from '@/utils/apiClient'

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
const creating = ref(false)
const createMounted = ref(false)
const created = ref<TaskResourceV2>()
const createTrigger = ref<HTMLElement>()
const titleLink = ref<HTMLUListElement>()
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
    const row = [...(titleLink.value?.children ?? [])].find((item) => item.getAttribute('data-entity-id') === selected)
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
function closeCreate() {
  creating.value = false
}
function afterCreateClose() {
  if (creating.value) return
  createMounted.value = false
  void nextTick(() => createTrigger.value?.focus())
}
function openCreate(event: MouseEvent) {
  if (!canWriteF3 || !canCreate.value) return
  createTrigger.value = event.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
  createMounted.value = true
  creating.value = true
}
function finishCreate(task: TaskResourceV2) {
  created.value = task
  closeCreate()
  message.success('任务已创建')
}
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
      <Button v-if="showCreate" type="primary" aria-label="新建任务" :disabled="!canCreate"
        @click="openCreate">＋ 新建任务</Button>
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
    <ul v-else ref="titleLink" tabindex="-1" class="records">
      <li v-for="row in rows" :key="row.id" :data-entity-id="row.id"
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
        <button v-if="canWriteF3" class="records__edit" type="button" :aria-label="'编辑任务：' + row.title"
          @click="openEdit(row, $event)">编辑</button>
        <span class="records__status">{{ taskStatusLabels[row.status] }}</span>
      </li>
    </ul>
    <nav v-if="offset || rows?.length === limit" class="records__pagination" aria-label="分页">
      <Button size="small" :disabled="!offset" @click="setList(filter, offset - limit)">上一页</Button>
      <Button size="small" :disabled="rows?.length !== limit" @click="setList(filter, offset + limit)">下一页</Button>
    </nav>
    <template #dialogs>
      <TaskV2Creator v-if="createMounted" :open="creating" :options="creationOptions.data.value"
        :options-error="creationOptions.error.value" :creation-unavailable="!canCreate" @retry-options="creationOptions.retry()"
        @close="closeCreate" @closed="afterCreateClose" @created="finishCreate" />
      <BaseModal v-if="canWriteF3" :open="Boolean(editing)" title="编辑任务" :width="520" :mask-closable="false"
        @update:open="!$event && closeEdit()">
        <TaskV2Editor v-if="editing" :task="editing" :categories="categories" @close="closeEdit"
          @saved="message.success('任务已更新')" />
      </BaseModal>
    </template>
  </TaskWorkspace>
</template>

<style scoped>
.records__quick { display: flex; flex-wrap: wrap; gap: 7px; }
.records__quick button, .records__edit {
  min-width: 75px; min-height: 26px; padding: 3px 10px;
  border: 0; border-radius: var(--radius-pill);
  color: var(--color-text-secondary); background: var(--color-surface-3);
  font-size: var(--font-size-xs); cursor: pointer;
}
.records__quick button:hover, .records__quick button[aria-pressed="true"], .records__edit {
  color: var(--color-primary-deep); background: var(--color-primary-soft);
}
.records { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
.records__row {
  display: grid; grid-template-columns: auto minmax(0, 1fr) auto minmax(48px, 13%);
  align-items: center; gap: 14px; min-height: 66px; padding: 9px 13px 9px 15px;
  border: 1px solid var(--color-line); border-radius: var(--radius-md);
}
.records__row--done { background: var(--color-completed-surface); }
.records__row:hover, .records__row:focus-within { border-color: var(--color-primary); }
.records__mark {
  width: 15px; color: var(--color-text-secondary); font-size: 17px;
}
.records__row--done .records__mark { color: var(--color-success); }
.records__title {
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  overflow: hidden; overflow-wrap: anywhere; font-weight: var(--font-weight-semibold);
}
.records__title:hover { color: var(--color-primary-deep); text-decoration: underline; }
.records__meta { color: var(--color-text-secondary); font-size: var(--font-size-xs); overflow-wrap: anywhere; }
.records__status { grid-column: -2; justify-self: end; color: var(--color-text-secondary); font-size: 12px; white-space: nowrap; }
.records__row--done .records__status { color: var(--color-primary-deep); }
.records__edit { min-height: 36px; border-radius: 13px; opacity: 0; }
.records__row:hover .records__edit, .records__row:focus-within .records__edit { opacity: 1; }
.records__pagination { display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px; }
@media (hover: none) { .records__edit { opacity: 1; } }
@media (max-width: 550px) {
  .records__row { gap: 8px; padding-inline: 8px; }
  .records__edit { min-width: 0; }
}
</style>
