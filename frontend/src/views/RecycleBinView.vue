<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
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
const category = ref<'all' | EntityKind>('all')
const filtered = computed(() => (list.data.value ?? []).filter((i) => category.value === 'all' || i.kind === category.value))
const categories = computed(() => [...new Set((list.data.value ?? []).map((i) => i.kind))])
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
    <p v-else-if="!list.data.value.length" class="recycle__empty">回收站为空，删掉的项目会先在这里停留一段时间。</p>
    <template v-else>
    <div class="recycle__cats" role="group" aria-label="回收站分类">
      <button type="button" :aria-pressed="category === 'all'" @click="category = 'all'">全部（{{ list.data.value.length }}）</button>
      <button v-for="kind in categories" :key="kind" type="button" :aria-pressed="category === kind"
        @click="category = kind">{{ labels[kind] }}（{{ list.data.value.filter((i) => i.kind === kind).length }}）</button>
    </div>
    <p v-if="!filtered.length" class="recycle__empty">这一类暂时没有已删除项目。</p>
    <ul v-else aria-label="回收站条目">
      <li v-for="item in filtered" :key="`${item.kind}:${item.id}`">
        <div>
          <strong>{{ item.name }}</strong>
          <p class="recycle__meta"><span class="recycle__kind">{{ labels[item.kind] }}</span>
            <span class="recycle__state" :class="{ 'recycle__state--ready': item.can_purge }">{{ item.can_purge ? '可申请最终回收' : item.blockers.includes('retention_period') ? '保留期内' : '当前不可回收' }}</span></p>
          <p v-if="item.deleted_at !== null">删除时间 {{ formatBusinessTimestamp(new Date(Math.floor(item.deleted_at / 1000)).toISOString()) }}</p>
        </div>
        <button type="button" :aria-label="`查看详情 · ${item.name}`" @click="view(item, $event)">查看详情</button>
      </li>
    </ul>
    </template>
    <p ref="heading" class="recycle__hint" tabindex="-1">已删除的实体至少保留 30 天。到期只获得申请资格。历史与快照独立保留。</p>
    <footer><RouterLink :to="{ name: 'settings' }">返回设置</RouterLink></footer>
  </SectionCard>
  <DeleteImpactDialog v-if="selected" :key="selected.kind + ':' + selected.id" :item="selected" @close="close" />
</template>

<style scoped>
.recycle { max-width: 720px; margin: 0 auto; border-radius: var(--radius-lg); box-shadow: none; }
.recycle__cats { display: flex; flex-wrap: wrap; gap: 8px; margin-block: 12px; }
.recycle__cats button { min-width: 0; }
.recycle__cats button[aria-pressed='true'] { background: var(--color-primary-soft); color: var(--color-primary-deep); }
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

/* 精修：分类胶囊、行卡、状态标签、空状态与保留说明底盒 */
.recycle { border-color: var(--color-line); box-shadow: var(--shadow-sm); }
.recycle__cats button { border-radius: var(--radius-pill); transition: background-color var(--motion-fast) ease, color var(--motion-fast) ease; }
.recycle__cats button:hover { background: var(--color-primary-soft); color: var(--color-primary-deep); }
.recycle__cats button[aria-pressed='true'] { box-shadow: inset 0 0 0 1px var(--color-primary-border); font-weight: var(--font-weight-semibold); }
.recycle ul { display: grid; gap: 8px; margin: 0; }
.recycle li { align-items: center; padding: 14px 16px; background: var(--color-surface-2);
  border: 1px solid var(--color-line-soft); border-radius: var(--radius-md);
  transition: background-color var(--motion-fast) ease, border-color var(--motion-fast) ease; }
.recycle li:hover { background: var(--color-surface); border-color: var(--color-line); }
.recycle li + li { border-top: 1px solid var(--color-line-soft); }
.recycle__meta { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px; }
.recycle__kind, .recycle__state { padding: 1px 9px; border-radius: var(--radius-pill); font-size: var(--font-size-xs); }
.recycle__kind { background: var(--color-surface-3); color: var(--color-text-secondary); }
.recycle__state { background: var(--color-amber-soft); color: var(--color-amber-deep); }
.recycle__state--ready { background: var(--color-primary-soft); color: var(--color-primary-deep); }
.recycle li button { transition: background-color var(--motion-fast) ease, color var(--motion-fast) ease; }
.recycle li button:hover { background: var(--color-primary-soft); color: var(--color-primary-deep); }
.recycle__empty { margin-top: 14px; padding: 26px 20px; text-align: center; color: var(--color-text-secondary);
  background: var(--color-surface-2); border: 1px dashed var(--color-line); border-radius: var(--radius-md); }
.recycle__hint { padding: 12px 14px; background: var(--color-primary-soft); border-radius: var(--radius-md);
  color: var(--color-text-secondary); }
.recycle footer a { transition: background-color var(--motion-fast) ease, color var(--motion-fast) ease; }
.recycle footer a:hover { background: var(--color-primary-soft); color: var(--color-primary-deep); }


/* 组D对齐：回收站卡圆角 18、分类胶囊与行卡 16、柔和阴影 */
.recycle { border-radius: 18px; box-shadow: 0 6px 24px rgba(var(--color-overlay-rgb), .06); }
.recycle__cats button { min-height: 34px; padding: 5px 16px; }
.recycle li, .recycle__empty, .recycle__hint { border-radius: 16px; }
.recycle li { box-shadow: 0 3px 12px rgba(var(--color-overlay-rgb), .04); }

</style>
