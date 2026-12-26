<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import BaseModal from '@/components/common/BaseModal.vue'
import DataLoadNotice from '@/components/common/DataLoadNotice.vue'
import { canWriteF3 } from '@/config/api'
import { useAuthStore } from '@/stores/auth'
import { useOperationRecovery } from '@/stores/operationRecovery'
import { useVersionedWorkspace, useWorkspaceQuery, workspaceError } from '@/stores/versionedWorkspace'
import type { EntityKind, RecycleItem } from '@/types/recycleBin'
import { formatBusinessTimestamp } from '@/utils/date'
import { ApiError } from '@/utils/apiClient'

const props = defineProps<{ item: Pick<RecycleItem, 'kind' | 'id' | 'name'>; mode?: 'delete' }>()
const emit = defineEmits<{ close: [kind: EntityKind, id: string] }>()
const auth = useAuthStore()
const workspace = useVersionedWorkspace()
const recovery = useOperationRecovery()
const current = useWorkspaceQuery(() => props.item.kind + ':' + props.item.id,
  () => workspace.deleteImpact(props.item.kind, props.item.id))
const open = ref(true)
const confirm = ref<'restore' | 'purge' | 'delete'>()
const intentRevision = ref<number>()
const operationId = ref('')
const saving = ref(false)
const newName = ref('')
const result = ref('')
const error = ref('')
const confirmed = computed(() => recovery.state.kind === 'confirmed'
  && 'operation_id' in recovery.state.receipt && recovery.state.receipt.operation_id === operationId.value)
const commandPending = computed(() => ['sending', 'checking', 'unknown', 'replayable'].includes(recovery.state.kind))
const unresolved = computed(() => props.mode !== 'delete'
  && (recovery.matches('purge', props.item.kind + ':' + props.item.id)
    || recovery.matches('restore', props.item.kind + ':' + props.item.id))
  && ['unknown', 'replayable'].includes(recovery.state.kind))
const completed = ref(false)
const kindLabels: Record<EntityKind, string> = {
  goals: '目标', milestones: '里程碑', plans: '长期计划', phases: '阶段', tasks: '任务',
  habits: '习惯', 'task-templates': '周期模板', occurrences: '周期执行',
  arrangements: '任务安排', 'legacy-plans': '计划',
}
const kindLabel = computed(() => kindLabels[props.item.kind])
const reasons: Record<string, string> = {
  retention_period: '尚未满 30 天', business_references: '仍有有效业务引用', not_in_recycle_bin: '资源已不在回收站',
}
const referenceNames: Record<string, string> = {
  plan_tasks: '计划—任务关联', plan_habits: '计划—习惯关联', daily_plan_arrangements: '任务安排',
  goal_tasks: '目标—任务关联', goal_plans: '目标—计划关联', reversible_habit_sources: '可撤销的习惯来源',
  milestones: '里程碑', plan_phases: '阶段', task_occurrences: '周期执行',
  habit_rule_versions: '习惯规则', habit_checkins: '打卡记录', habit_plan_links: '习惯—计划关联',
  goal_habits: '目标—习惯关联', task_habits: '任务—习惯关联',
}
const blockers = ref<string[]>([])
watch(() => recovery.state, (state) => {
  if (state.kind === 'rejected' && recovery.matches('restore', props.item.kind + ':' + props.item.id)) {
    error.value = workspaceError(state.error)
  }
})
watch(confirmed, (value) => {
  if (value) {
    completed.value = true
    result.value = recovery.operation?.target === 'restore' ? `${kindLabel.value}已恢复，历史记录都在。` : '最终回收已确认。'
    error.value = ''
    confirm.value = undefined
  }
})

function isAllowed(action: NonNullable<typeof confirm.value>, detail: RecycleItem) {
  if (action === 'delete') return props.mode === 'delete' && detail.can_soft_delete && detail.deleted_at === null
  return props.mode !== 'delete' && (action === 'restore' ? detail.can_restore : detail.can_purge)
}

function prepare(action: NonNullable<typeof confirm.value>) {
  const detail = current.data.value
  if (!canWriteF3 || !detail || saving.value || commandPending.value) return
  if (!isAllowed(action, detail)) return
  confirm.value = action
  if (action === 'restore' && detail.name_conflict) newName.value = `${detail.name}（恢复）`
  intentRevision.value = detail.revision
  error.value = ''
  blockers.value = []
}

async function commit() {
  const action = confirm.value
  const detail = current.data.value
  if (!canWriteF3 || !action || !detail || saving.value || commandPending.value) return
  if (detail.revision !== intentRevision.value || !isAllowed(action, detail)) {
    error.value = '回收状态已变化，请重新查看详情后确认。'
    confirm.value = undefined
    current.retry()
    return
  }
  const owner = auth.sessionId
  saving.value = true
  try {
    if (action === 'delete') {
      const outcome = await workspace.remove(detail.kind, detail.id)
      if (owner !== auth.sessionId) return
      if (outcome.kind === 'confirmed') {
        completed.value = true
        result.value = `${kindLabel.value}已移入回收站。`
        try {
          const observed = await workspace.deleteImpact(detail.kind, detail.id)
          if (owner === auth.sessionId && observed.deleted_at === null) result.value = `删除已确认，当前${kindLabel.value}已恢复。`
        } catch {
          if (owner === auth.sessionId) error.value = '删除已确认，当前状态暂无法读取，请前往回收站核对。'
        }
      } else if (outcome.kind === 'unconfirmed' && outcome.observed && outcome.observed.deleted_at !== null) {
        completed.value = true
        result.value = '已读回资源，当前位于回收站。本次提交结果未单独确认。'
      } else {
        error.value = workspaceError(outcome.error)
        if (outcome.kind === 'unconfirmed' && !outcome.observed) current.retry()
      }
      confirm.value = undefined
    } else {
      operationId.value = crypto.randomUUID()
      const intent = { operation_id: operationId.value, expected_revision: detail.revision,
        ...(action === 'restore' && detail.name_conflict ? { new_name: newName.value.trim() } : {}) }
      await workspace[action](detail.kind, detail.id, intent)
      if (owner !== auth.sessionId) return
      const state = recovery.state
      if (state.kind === 'rejected') {
        error.value = workspaceError(state.error)
        const problem = state.error
        if (problem instanceof ApiError && typeof problem.detail === 'object'
          && Array.isArray(problem.detail.blockers)) {
          blockers.value = problem.detail.blockers.filter((reason): reason is string =>
            typeof reason === 'string' && Object.hasOwn(reasons, reason))
        }
      }
      confirm.value = undefined
    }
  } catch (failure) { if (owner === auth.sessionId) error.value = workspaceError(failure) }
  finally { saving.value = false }
}
</script>

<template>
  <BaseModal v-model:open="open" :title="`${mode === 'delete' ? '删除' : '回收站'}${kindLabel} · ${item.name}`" :mask-closable="false"
    :width="480"
    :closable="!saving" :keyboard="!saving" :after-close="() => emit('close', item.kind, item.id)">
    <div class="delete-impact">
      <p v-if="result" class="delete-impact__result" role="status">{{ result }}</p>
      <p v-if="error" class="delete-impact__error" role="alert">{{ error }}</p>
      <ul v-if="blockers.length" class="delete-impact__refs">
        <li v-for="reason in blockers" :key="reason">{{ reasons[reason] }}</li>
      </ul>
      <div v-if="unresolved" class="delete-impact__confirm" role="status">
        <p>{{ recovery.operation?.target === 'restore' ? '恢复结果待核对。' : '最终回收结果待核对。' }}</p>
        <div class="controls">
          <button class="btn btn--ghost" type="button" @click="recovery.recheck()">{{ recovery.operation?.target === 'restore' ? '查询恢复收据' : '查询回收收据' }}</button>
          <button v-if="recovery.state.kind === 'replayable'" class="btn btn--primary" type="button" @click="recovery.replay()">{{ recovery.operation?.target === 'restore' ? '重试原恢复操作' : '重试原回收操作' }}</button>
        </div>
      </div>
      <template v-if="!completed && !unresolved">
        <DataLoadNotice v-if="!current.data.value" :error="current.error.value" loading-text="正在读取当前引用与资格"
          @retry="current.retry()" />
        <template v-else>
          <p v-if="mode === 'delete'" class="delete-impact__lead">
            删除后先移入回收站，{{ kindLabel }}的历史和关联都会保留，之后可以恢复，恢复后今天的打卡状态也保持原样。
          </p>
          <p v-else class="delete-impact__lead">恢复后{{ kindLabel }}回到原来的位置，历史记录和今天的打卡状态都保持原样。满 30 天后才可申请最终回收，且须手动确认。</p>
          <p v-if="current.data.value.eligible_at" class="delete-impact__note">最早可申请最终回收：{{ formatBusinessTimestamp(current.data.value.eligible_at) }}</p>
          <p v-if="current.data.value.can_purge" class="delete-impact__note">现在可以申请彻底删除，提交时系统会再检查一次。</p>
          <ul v-if="mode !== 'delete' && current.data.value.blockers.length" class="delete-impact__refs" aria-label="回收限制">
            <li v-for="reason in current.data.value.blockers" :key="reason">{{ reasons[reason] ?? reason }}</li>
          </ul>
          <ul v-if="current.data.value.references.length" class="delete-impact__refs" aria-label="引用详情">
            <li v-for="reference in current.data.value.references" :key="reference.type + reference.field">
              <span>{{ referenceNames[reference.type] ?? reference.type }}</span>
              <strong>{{ reference.count }} 条</strong>
            </li>
          </ul>
          <p v-for="warning in current.data.value.restore_warnings" :key="warning.type + warning.id" class="delete-impact__note">
            有关联内容仍在回收站，恢复后关联可能暂时不完整。
          </p>
          <div v-if="canWriteF3 && mode === 'delete' && !confirm" class="controls">
            <button class="btn btn--danger" type="button" :disabled="!isAllowed('delete', current.data.value) || commandPending || saving"
              @click="prepare('delete')">移入回收站</button>
          </div>
          <div v-else-if="canWriteF3 && !confirm" class="controls">
            <button class="btn btn--primary" type="button" :disabled="!current.data.value.can_restore || commandPending || saving" @click="prepare('restore')">恢复{{ kindLabel }}</button>
            <button class="btn btn--ghost delete-impact__purge" type="button" :disabled="!current.data.value.can_purge || commandPending || saving" @click="prepare('purge')">最终回收</button>
          </div>
          <div v-if="confirm" class="delete-impact__confirm">
            <p>{{ confirm === 'purge' ? '此操作将永久移除，已保存的历史继续保留。'
              : confirm === 'delete' ? `确认将「${item.name}」移入回收站？` : `确认恢复「${item.name}」？` }}</p>
            <template v-if="confirm === 'restore' && current.data.value.name_conflict">
              <p class="delete-impact__note">已有同名{{ kindLabel }}，直接恢复会重复。改个名字再恢复，或取消。</p>
              <label class="delete-impact__rename">恢复后的名称
                <input v-model="newName" type="text" maxlength="40" :disabled="saving" />
              </label>
            </template>
            <div class="controls">
              <button class="btn btn--ghost" type="button" :disabled="saving" @click="confirm = undefined">取消</button>
              <button :class="confirm === 'restore' ? 'btn btn--primary' : 'btn btn--danger'" type="button"
                :disabled="saving || commandPending || (confirm === 'restore' && current.data.value.name_conflict && !newName.trim())" @click="commit">{{ confirm === 'purge' ? '确认最终回收'
                : confirm === 'delete' ? '确认移入回收站' : current.data.value.name_conflict ? '改名恢复' : '确认恢复' }}</button>
            </div>
          </div>
        </template>
      </template>
    </div>
    <template #footer>
      <RouterLink v-if="mode === 'delete' && completed" class="btn btn--ghost" :to="{ name: 'recycle-bin' }">前往回收站</RouterLink>
      <button class="btn btn--ghost" type="button" :disabled="saving" @click="open = false">关闭</button>
    </template>
  </BaseModal>
</template>

<style scoped>
.delete-impact { display: grid; gap: 12px; }
.delete-impact__lead { color: var(--color-text); line-height: 1.65; }
.delete-impact__note { color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.delete-impact__result {
  padding: 10px 14px; border-radius: var(--radius-md);
  background: var(--color-primary-soft); color: var(--color-primary-deep); font-weight: 600;
}
.delete-impact__error {
  padding: 10px 14px; border-radius: var(--radius-md);
  background: var(--color-danger-soft); color: var(--color-danger-deep);
}
.delete-impact__refs {
  display: grid; gap: 6px; margin: 0; padding: 12px 14px; list-style: none;
  background: var(--color-surface-2); border: 1px solid var(--color-line-soft); border-radius: 14px;
}
.delete-impact__refs li { display: flex; justify-content: space-between; gap: 12px; color: var(--color-text-secondary); }
.delete-impact__refs strong { color: var(--color-text); font-variant-numeric: tabular-nums; }
.delete-impact__confirm {
  display: grid; gap: 10px; padding: 12px 14px;
  border: 1px dashed color-mix(in srgb, var(--color-danger) 45%, transparent); border-radius: 14px;
}
.delete-impact__rename { display: grid; gap: 6px; font-size: var(--font-size-sm); color: var(--color-text-secondary); }
.delete-impact__rename input { padding: 8px 12px; border: 1px solid var(--color-line); border-radius: 10px; background: var(--color-surface); color: var(--color-text); }
.controls { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
.delete-impact__purge { color: var(--color-danger-deep); }
p, li { overflow-wrap: anywhere; }
</style>
