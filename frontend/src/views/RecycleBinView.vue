<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import SectionCard from '@/components/common/SectionCard.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import DeleteImpactDialog from '@/components/common/DeleteImpactDialog.vue'
import { useAuthStore } from '@/stores/auth'
import { useOperationRecovery } from '@/stores/operationRecovery'
import { useVersionedWorkspace, useWorkspaceQuery, workspaceError } from '@/stores/versionedWorkspace'
import { formatBusinessTimestamp } from '@/utils/date'
import { canWriteF3 } from '@/config/api'
import type { EntityKind, RecycleItem } from '@/types/recycleBin'

const auth = useAuthStore()
const workspace = useVersionedWorkspace()
const recovery = useOperationRecovery()
const list = useWorkspaceQuery(() => 'recycle', workspace.recycled)
const selected = ref<RecycleItem>()
const heading = ref<HTMLElement>()
let trigger: HTMLElement | undefined
const labels: Record<EntityKind, string> = {
  goals: '目标', milestones: '里程碑', plans: '长期计划', phases: '阶段', tasks: '任务', habits: '习惯',
  'task-templates': '周期模板', occurrences: '周期执行', arrangements: '任务安排', 'legacy-plans': '每日独立日程',
}
function view(item: RecycleItem, event: MouseEvent) {
  selected.value = item
  trigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : undefined
}
function close(kind: EntityKind, id: string) {
  if (selected.value?.kind !== kind || selected.value.id !== id) return
  selected.value = undefined
  void nextTick(() => (trigger?.isConnected ? trigger : heading.value)?.focus())
}
watch(() => auth.sessionId, () => { selected.value = undefined; trigger = undefined }, { flush: 'sync' })
</script>

<template>
  <SectionCard title="已删除的项目" subtitle="查看已删除项目及当前可用操作。" class="recycle">
    <p v-if="canWriteF3 && !selected && (recovery.operation?.target === 'purge' || recovery.operation?.target === 'restore')
      && ['unknown', 'replayable'].includes(recovery.state.kind)" role="status">
      存在未确认的操作。
      <button type="button" @click="recovery.recheck()">查询原操作收据</button>
      <button v-if="recovery.state.kind === 'replayable'" type="button" @click="recovery.replay()">重试原操作</button>
    </p>
    <p v-if="canWriteF3 && !selected && recovery.operation?.target === 'restore' && recovery.state.kind === 'rejected'"
      role="alert">{{ workspaceError(recovery.state.error) }}</p>
    <DataLoadNotice v-if="!list.data.value" :error="list.error.value" loading-text="正在读取回收站" @retry="list.retry()" />
    <p v-else-if="!list.data.value.length">回收站为空。</p>
    <ul v-else aria-label="回收站条目">
      <li v-for="item in list.data.value" :key="`${item.kind}:${item.id}`">
        <div>
          <strong>{{ item.name }}</strong>
          <p>{{ labels[item.kind] }} · {{ item.can_purge ? '可申请最终回收' : item.blockers.includes('retention_period') ? '保留期内' : '当前不可回收' }}</p>
          <p v-if="item.deleted_at !== null">删除时间 {{ formatBusinessTimestamp(new Date(Math.floor(item.deleted_at / 1000)).toISOString()) }}</p>
        </div>
        <button type="button" :aria-label="`查看详情 · ${item.name}`" @click="view(item, $event)">查看详情</button>
      </li>
    </ul>
    <p ref="heading" class="recycle__hint" tabindex="-1">已删除的实体至少保留 30 天。到期只获得申请资格。历史与快照独立保留。</p>
    <footer><RouterLink :to="{ name: 'settings' }">返回设置</RouterLink></footer>
  </SectionCard>
  <DeleteImpactDialog v-if="selected" :key="selected.kind + ':' + selected.id" :item="selected" @close="close" />
</template>

<style scoped>
.recycle { max-width: 720px; margin: 0 auto; border-radius: var(--radius-lg); box-shadow: none; }
.recycle ul { list-style: none; padding: 0; }
.recycle li { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; padding-block: 16px; overflow-wrap: anywhere; }
.recycle li + li, .recycle footer { border-top: 1px solid var(--color-line); }
.recycle li p { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.recycle button, .recycle footer a {
  flex: none; min-width: 104px; min-height: 34px; padding: 6px 12px; text-align: center;
  border: 0; border-radius: 12px; background: var(--color-surface-3); color: var(--color-text); cursor: pointer;
}
.recycle__hint { margin: 28px 0 18px; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.recycle footer { display: flex; justify-content: flex-end; padding-top: 12px; }
</style>
