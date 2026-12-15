<script setup lang="ts">
import { computed, ref } from 'vue'
import { f3Mode } from '@/config/api'
import { useVersionedWorkspace, useWorkspaceQuery } from '@/stores/versionedWorkspace'
import { purgeEntity, restoreEntity } from '@/mobile/actions'
import { reportError, showUndo } from '@/mobile/feedback'
import { retentionDays } from '@/mobile/logic'
import { useDelayedFlag } from '@/mobile/delayed'
import SwipeRow from '@/mobile/parts/SwipeRow.vue'
import EmptyState from '@/mobile/parts/EmptyState.vue'
import BottomSheet from '@/mobile/parts/BottomSheet.vue'
import type { EntityKind, RecycleItem } from '@/types/recycleBin'

const modern = f3Mode !== 'legacy'
const workspace = useVersionedWorkspace()
const list = useWorkspaceQuery(() => modern ? 'recycle' : '', workspace.recycled)
const filter = ref<'all' | 'habits' | 'plans' | 'tasks' | 'goals' | 'long'>('all')
const confirm = ref<RecycleItem[] | null>(null)
const skeleton = useDelayedFlag(() => modern && !list.data.value && !list.error.value)
const labels: Partial<Record<EntityKind, string>> = {
  habits: '习惯', 'legacy-plans': '计划', tasks: '任务', goals: '目标', plans: '长期计划', milestones: '里程碑', phases: '阶段',
}
const groups = [
  ['all', '全部'], ['habits', '习惯'], ['plans', '计划'], ['tasks', '任务'], ['goals', '目标'], ['long', '长期计划'],
] as const
function matches(item: RecycleItem, id = filter.value) {
  if (id === 'all') return true
  if (id === 'habits') return item.kind === 'habits'
  if (id === 'plans') return item.kind === 'legacy-plans'
  if (id === 'tasks') return item.kind === 'tasks'
  if (id === 'goals') return item.kind === 'goals'
  return item.kind === 'plans'
}
const rows = computed(() => (list.data.value ?? []).filter((item) => matches(item)))
function count(id: typeof filter.value) {
  return (list.data.value ?? []).filter((item) => matches(item, id)).length
}
async function restore(item: RecycleItem) {
  try {
    await restoreEntity(item.kind, item.id, item.revision)
    showUndo('已恢复', async () => { throw new Error('恢复已经提交。若要再次删除，请回到原列表。') })
    list.retry()
  } catch (error) { reportError(error) }
}
async function purge(item: RecycleItem) {
  try {
    await purgeEntity(item.kind, item.id, item.revision)
    list.retry()
  } catch (error) { reportError(error) }
}
async function clearAll() {
  const batch = confirm.value
  confirm.value = null
  if (!batch) return
  for (const item of batch) {
    if (!item.can_purge) { reportError(new Error(`${item.name} 还不能彻底删除`)); continue }
    await purge(item)
  }
}
</script>

<template>
  <div data-testid="mobile-recycle">
    <header class="m-subhead"><RouterLink class="m-icon-btn" to="/me" aria-label="返回">‹</RouterLink><h1>回收站</h1></header>
    <p v-if="!modern" class="m-card">当前工作区使用原有接口。删除会直接提交到原来的删除接口，没有回收站列表，这里不会编造已删除项目。</p>
    <template v-else>
      <div class="m-pills">
        <button v-for="[id, label] in groups" :key="id" type="button" :class="{ 'is-on': filter === id }" @click="filter = id">{{ label }}<em>{{ count(id) }}</em></button>
      </div>
      <button class="m-text-btn" type="button" @click="confirm = rows">{{ filter === 'all' ? '清空回收站' : '清空该分类' }}</button>
      <p v-if="list.error.value" class="m-error">{{ list.error.value }} <button type="button" @click="list.retry()">重试</button></p>
      <div v-else-if="skeleton" class="m-skeleton"><i /><i /></div>
      <EmptyState v-else-if="!rows.length" title="这里是空的" body="删掉的内容会在保留期内出现。" />
      <SwipeRow v-for="item in rows" :key="item.kind + item.id" :actions="[{ id: 'restore', label: '恢复', tone: 'restore' }, { id: 'purge', label: '彻底删除', tone: 'purge' }]" @action="(id) => id === 'purge' ? confirm = [item] : restore(item)">
        <div class="m-row">
          <div class="m-row__main">
            <strong class="m-row__title">{{ item.name }}</strong>
            <small class="m-row__meta">{{ labels[item.kind] || item.kind }} · {{ retentionDays(item.eligible_at, Date.now()) === null ? '保留天数未知' : `剩余 ${retentionDays(item.eligible_at, Date.now())} 天` }}</small>
          </div>
        </div>
      </SwipeRow>
    </template>
    <BottomSheet v-if="confirm" title="确认清空" @close="confirm = null">
      <p>{{ confirm.length === 1 ? `彻底删除「${confirm[0].name}」？此操作不能撤销。` : `只清空当前范围的 ${confirm.length} 项，其他分类不受影响。不能彻底删除的项会留下来。` }}</p>
      <div class="m-actions">
        <button class="m-ghost" type="button" @click="confirm = null">取消</button>
        <button class="m-danger" type="button" @click="clearAll">确认</button>
      </div>
    </BottomSheet>
  </div>
</template>
